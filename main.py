import os, io, threading, hashlib
from kivy.app import App
from kivy.lang import Builder
from kivy.utils import platform
from kivy.clock import Clock
from kivy.properties import StringProperty, ListProperty
from kivy.core.image import Image as CoreImage

import dds, iffscan, port

KV = '''
BoxLayout:
    orientation: 'vertical'
    padding: '10dp'
    spacing: '6dp'
    canvas.before:
        Color:
            rgba: .055, .07, .10, 1
        Rectangle:
            pos: self.pos
            size: self.size
    Label:
        text: 'CYBERFACE PORTER  v0.5'
        font_size: '20sp'
        bold: True
        size_hint_y: None
        height: '34dp'
    BoxLayout:
        size_hint_y: None
        height: '46dp'
        spacing: '6dp'
        Button:
            text: 'Open IFF'
            on_release: app.open_iff()
        Button:
            text: 'Scan'
            on_release: app.do_scan()
        Button:
            text: 'Validate'
            on_release: app.do_validate()
    Label:
        text: app.selected_file
        font_size: '12sp'
        text_size: self.width, None
        halign: 'left'
        size_hint_y: None
        height: '20dp'
    Spinner:
        id: texspin
        text: app.spin_text
        values: app.tex_values
        size_hint_y: None
        height: '42dp'
        on_text: app.spin_text = self.text
    BoxLayout:
        size_hint_y: None
        height: '44dp'
        spacing: '6dp'
        Button:
            text: 'Preview'
            on_release: app.do_preview()
        Button:
            text: 'Extract DDS'
            on_release: app.do_extract()
        Button:
            text: 'Replace'
            on_release: app.do_replace()
    BoxLayout:
        size_hint_y: None
        height: '44dp'
        spacing: '6dp'
        Spinner:
            text: app.profile_name
            values: app.profile_names
            size_hint_x: .6
            on_text: app.profile_name = self.text
        Button:
            text: 'Port'
            on_release: app.do_port()
    BoxLayout:
        size_hint_y: None
        height: '44dp'
        spacing: '6dp'
        Button:
            text: 'Save patched IFF'
            on_release: app.save_patched()
        Button:
            text: 'Save texture ZIP'
            on_release: app.save_zip()
    Image:
        id: prev
        size_hint_y: .32
        allow_stretch: True
    ScrollView:
        Label:
            text: app.report
            font_size: '12sp'
            text_size: self.width - dp(12), None
            halign: 'left'
            valign: 'top'
            size_hint_y: None
            height: self.texture_size[1] + dp(16)
            color: .83, .88, .93, 1
'''


class PorterApp(App):
    selected_file = StringProperty('No file selected')
    report = StringProperty('Tap Open IFF, then Scan.\nOriginals are never modified; results are saved as new files.')
    spin_text = StringProperty('(scan a file first)')
    tex_values = ListProperty([])
    profile_names = ListProperty(list(port.PROFILES))
    profile_name = StringProperty(list(port.PROFILES)[1])

    def __init__(self, **kw):
        super().__init__(**kw)
        self.data = None      # current container bytes
        self.name = ''
        self.res = []
        self.result = None    # last port() output
        self._pending = None  # callback for picker

    def build(self):
        self.root_w = Builder.load_string(KV)
        return self.root_w

    # ---------- helpers ----------
    def say(self, msg):
        Clock.schedule_once(lambda dt: setattr(self, 'report', msg))

    def work(self, fn):
        def run():
            try:
                fn()
            except Exception as e:
                self.say(f'Error: {e}')
        threading.Thread(target=run, daemon=True).start()

    def _tmp(self):
        if platform == 'android':
            from jnius import autoclass
            return str(autoclass('org.kivy.android.PythonActivity').mActivity.getCacheDir().getAbsolutePath())
        return os.path.expanduser('~')

    def selected_res(self):
        t = [r for r in self.res if r.is_texture]
        for r in t:
            if r.label() == self.spin_text:
                return r
        return None

    # ---------- open ----------
    def open_iff(self):
        self.pick_file(self._loaded)

    def _loaded(self, path, name):
        with open(path, 'rb') as f:
            self.data = f.read()
        self.name = name
        self.result = None
        self.selected_file = f'{name}  ({len(self.data):,} bytes)'
        self.do_scan()

    # ---------- v0.2 parse / viewer ----------
    def do_scan(self):
        if self.data is None:
            self.say('Open an IFF file first.')
            return
        def job():
            self.res = iffscan.scan(self.data)
            vals = [r.label() for r in self.res if r.is_texture]
            def ui(dt):
                self.tex_values = vals
                self.spin_text = vals[0] if vals else '(no textures found)'
            Clock.schedule_once(ui)
            sha = hashlib.sha256(self.data).hexdigest()
            self.say(f'SHA-256: {sha}\n\n' + iffscan.summary(self.data, self.res))
        self.say('Scanning...')
        self.work(job)

    # ---------- v0.3 preview / extract ----------
    def do_preview(self):
        r = self.selected_res()
        if not r:
            self.say('Pick a texture from the list first.')
            return
        def job():
            p = iffscan.payload(self.data, r)
            lvl = 0
            while (r.info.width >> lvl) > 256 and lvl + 1 < r.info.mips:
                lvl += 1
            w, h, px = dds.decode_mip(p, r.info, lvl)
            png = dds.write_png(px, w, h)
            def ui(dt):
                self.root_w.ids.prev.texture = CoreImage(io.BytesIO(png), ext='png').texture
            Clock.schedule_once(ui)
            self.say(f'Previewing {r.label()} (mip {lvl}: {w}x{h})')
        self.say('Decoding preview...')
        self.work(job)

    def do_extract(self):
        r = self.selected_res()
        if not r:
            self.say('Pick a texture from the list first.')
            return
        out = os.path.join(self._tmp(), port.texture_name(r))
        with open(out, 'wb') as f:
            f.write(iffscan.payload(self.data, r))
        self.save_file(out, port.texture_name(r), 'application/octet-stream')

    # ---------- v0.4 replace ----------
    def do_replace(self):
        r = self.selected_res()
        if not r:
            self.say('Pick a texture from the list first.')
            return
        self.say('Choose a replacement .dds or .png file.')
        self.pick_file(lambda path, name: self._replace_with(r, path, name))

    def _replace_with(self, r, path, name):
        def job():
            b = open(path, 'rb').read()
            if b[:4] == dds.MAGIC:
                new = b
                ni = dds.parse_header(new)
                if ni is None or ni.fmt == 'UNKNOWN':
                    raise ValueError('replacement DDS is not a supported format')
            else:
                w, h, rgba = dds.read_png(b)
                if (w, h) != (r.info.width, r.info.height):
                    rgba = dds.resize_nearest(rgba, w, h, r.info.width, r.info.height)
                    w, h = r.info.width, r.info.height
                fmt = r.info.fmt if r.info.fmt != 'UNKNOWN' else 'DXT5'
                self.say('Encoding PNG to %s (can take a while)...' % fmt)
                new = dds.encode_dds(rgba, w, h, fmt, r.info.mips)
            self.data = iffscan.replace_payload(self.data, r, new)
            self.result = {'patched': self.data}
            self.res = iffscan.scan(self.data)
            self.say(f'Replaced texture #{r.idx} with {name}. Container size unchanged.\n'
                     'Tap "Save patched IFF" to export. The original file is untouched.')
        self.work(job)

    # ---------- v0.5 port ----------
    def do_port(self):
        if self.data is None:
            self.say('Open an IFF file first.')
            return
        prof = port.PROFILES[self.profile_name]
        def job():
            self.result = port.port(self.data, self.res, prof, progress=self.say)
            self.say(f'Profile: {self.profile_name}\n' + self.result['report'] +
                     '\n\nSave the ZIP (loose DDS files) and/or the patched IFF, then Validate.')
        self.work(job)

    # ---------- v1.0 export / validate ----------
    def save_patched(self):
        blob = (self.result or {}).get('patched')
        if blob is None:
            self.say('No patched IFF available (run Port or Replace first; it is skipped when converted textures do not fit).')
            return
        out = os.path.join(self._tmp(), 'patched_' + (self.name or 'out.iff'))
        with open(out, 'wb') as f:
            f.write(blob)
        self.save_file(out, 'patched_' + (self.name or 'out.iff'), 'application/octet-stream')

    def save_zip(self):
        blob = (self.result or {}).get('zip')
        if blob is None:
            self.say('Run Port first.')
            return
        out = os.path.join(self._tmp(), 'cyberface_textures.zip')
        with open(out, 'wb') as f:
            f.write(blob)
        self.save_file(out, 'cyberface_textures.zip', 'application/zip')

    def do_validate(self):
        if self.data is None:
            self.say('Open an IFF file first.')
            return
        target = (self.result or {}).get('patched') or self.data
        self.work(lambda: self.say(port.validate(target, None)))

    # ---------- file pickers ----------
    _REQ_OPEN, _REQ_SAVE = 4242, 4243

    def pick_file(self, cb):
        if platform == 'android':
            from android import activity
            from jnius import autoclass
            Intent = autoclass('android.content.Intent')
            self._pending = cb
            activity.unbind(on_activity_result=self._on_result)
            activity.bind(on_activity_result=self._on_result)
            i = Intent(Intent.ACTION_OPEN_DOCUMENT)
            i.addCategory(Intent.CATEGORY_OPENABLE)
            i.setType('*/*')
            autoclass('org.kivy.android.PythonActivity').mActivity.startActivityForResult(i, self._REQ_OPEN)
        else:
            from kivy.uix.filechooser import FileChooserListView
            from kivy.uix.popup import Popup
            from kivy.uix.boxlayout import BoxLayout
            from kivy.uix.button import Button
            ch = FileChooserListView(path=os.path.expanduser('~'))
            box = BoxLayout(orientation='vertical')
            box.add_widget(ch)
            btn = Button(text='Use selected file', size_hint_y=None, height='48dp')
            box.add_widget(btn)
            pop = Popup(title='Choose file', content=box, size_hint=(.95, .9))
            def ok(_):
                if ch.selection:
                    pop.dismiss()
                    p = ch.selection[0]
                    self.work(lambda: Clock.schedule_once(lambda dt: cb(p, os.path.basename(p))))
            btn.bind(on_release=ok)
            pop.open()

    def save_file(self, local_path, name, mime):
        if platform == 'android':
            from android import activity
            from jnius import autoclass
            Intent = autoclass('android.content.Intent')
            self._save_src = local_path
            activity.unbind(on_activity_result=self._on_result)
            activity.bind(on_activity_result=self._on_result)
            i = Intent(Intent.ACTION_CREATE_DOCUMENT)
            i.addCategory(Intent.CATEGORY_OPENABLE)
            i.setType(mime)
            i.putExtra(Intent.EXTRA_TITLE, name)
            autoclass('org.kivy.android.PythonActivity').mActivity.startActivityForResult(i, self._REQ_SAVE)
        else:
            dest = os.path.join(os.path.expanduser('~'), name)
            with open(local_path, 'rb') as a, open(dest, 'wb') as b:
                b.write(a.read())
            self.say(f'Saved to {dest}')

    def _on_result(self, req, res, intent):
        if req not in (self._REQ_OPEN, self._REQ_SAVE) or res != -1 or intent is None:
            return
        try:
            from jnius import autoclass
            ctx = autoclass('org.kivy.android.PythonActivity').mActivity
            resolver = ctx.getContentResolver()
            uri = intent.getData()
            if req == self._REQ_SAVE:
                pfd = resolver.openFileDescriptor(uri, 'w')
                fd = pfd.detachFd()
                with open(self._save_src, 'rb') as a, os.fdopen(fd, 'wb') as b:
                    b.write(a.read())
                self.say('Saved.')
                return
            name = 'picked.bin'
            cur = resolver.query(uri, None, None, None, None)
            if cur is not None:
                try:
                    if cur.moveToFirst():
                        i = cur.getColumnIndex('_display_name')
                        if i >= 0:
                            name = cur.getString(i) or name
                finally:
                    cur.close()
            name = os.path.basename(name)
            dest = os.path.join(self._tmp(), name)
            fd = resolver.openFileDescriptor(uri, 'r').detachFd()
            with os.fdopen(fd, 'rb') as a, open(dest, 'wb') as b:
                while True:
                    chunk = a.read(1 << 20)
                    if not chunk:
                        break
                    b.write(chunk)
            cb = self._pending
            if cb:
                self.work(lambda: Clock.schedule_once(lambda dt: cb(dest, name)))
        except Exception as e:
            self.say(f'File error: {e}')


if __name__ == '__main__':
    PorterApp().run()

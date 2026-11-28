from kivy.app import App
from kivy.lang import Builder
from kivy.utils import platform
from kivy.clock import Clock
from kivy.properties import StringProperty
from pathlib import Path
import os, hashlib

KV = '''
BoxLayout:
    orientation: 'vertical'
    padding: '16dp'
    spacing: '12dp'
    canvas.before:
        Color:
            rgba: .055, .07, .10, 1
        Rectangle:
            pos: self.pos
            size: self.size
    Label:
        text: 'CYBERFACE PORTER'
        font_size: '23sp'
        bold: True
        size_hint_y: None
        height: '42dp'
        color: .92, .95, 1, 1
    Label:
        text: 'NBA 2K14  →  NBA 2K20 MOBILE'
        font_size: '14sp'
        size_hint_y: None
        height: '26dp'
        color: .45, .82, 1, 1
    Button:
        text: 'SELECT IFF FILE'
        size_hint_y: None
        height: '52dp'
        on_release: app.choose_file()
    Label:
        text: app.selected_file
        text_size: self.width, None
        halign: 'left'
        valign: 'top'
        size_hint_y: None
        height: '50dp'
        color: .8, .84, .9, 1
    Button:
        text: 'ANALYZE FILE'
        size_hint_y: None
        height: '48dp'
        on_release: app.analyze()
    ScrollView:
        Label:
            text: app.report
            text_size: self.width - dp(20), None
            halign: 'left'
            valign: 'top'
            size_hint_y: None
            height: self.texture_size[1] + dp(24)
            color: .83, .88, .93, 1
    Button:
        text: 'PORT / CONVERT (COMING IN FORMAT SUPPORT UPDATE)'
        size_hint_y: None
        height: '52dp'
        disabled: True
    Label:
        text: 'Prototype: file analysis only. Conversion is not yet implemented.'
        size_hint_y: None
        height: '34dp'
        font_size: '12sp'
        color: .95, .68, .35, 1
'''

class PorterApp(App):
    selected_file = StringProperty('No file selected')
    report = StringProperty('Select an IFF file to begin.\n\nThis prototype does not alter or convert files yet.')
    chosen = None

    def build(self):
        return Builder.load_string(KV)

    # ---------- file selection ----------
    def choose_file(self):
        if platform == 'android':
            self._android_pick()
        else:
            self._desktop_pick()

    def _set_chosen(self, path, label=None):
        self.chosen = path
        self.selected_file = label or path
        self.report = 'File selected. Tap ANALYZE FILE to inspect basic metadata.'

    def _desktop_pick(self):
        from kivy.uix.filechooser import FileChooserListView
        from kivy.uix.popup import Popup
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.button import Button
        chooser = FileChooserListView(path=os.path.expanduser('~'), filters=['*.iff', '*.IFF'])
        box = BoxLayout(orientation='vertical')
        box.add_widget(chooser)
        btn = Button(text='Use selected file', size_hint_y=None, height='48dp')
        box.add_widget(btn)
        pop = Popup(title='Choose cyberface IFF', content=box, size_hint=(.95, .9))

        def accept(_):
            if chooser.selection:
                self._set_chosen(chooser.selection[0])
                pop.dismiss()
        btn.bind(on_release=accept)
        pop.open()

    # Android: use the system document picker (works with scoped storage, no
    # storage permission needed) and copy the picked file into app cache.
    _REQ = 4242

    def _android_pick(self):
        from android import activity
        from jnius import autoclass
        Intent = autoclass('android.content.Intent')
        PythonActivity = autoclass('org.kivy.android.PythonActivity')
        activity.unbind(on_activity_result=self._on_result)
        activity.bind(on_activity_result=self._on_result)
        intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        intent.setType('*/*')
        PythonActivity.mActivity.startActivityForResult(intent, self._REQ)

    def _on_result(self, request_code, result_code, intent):
        if request_code != self._REQ:
            return
        if result_code != -1 or intent is None:  # RESULT_OK == -1
            return
        try:
            from jnius import autoclass
            PythonActivity = autoclass('org.kivy.android.PythonActivity')
            ctx = PythonActivity.mActivity
            resolver = ctx.getContentResolver()
            uri = intent.getData()
            name = 'picked.iff'
            cur = resolver.query(uri, None, None, None, None)
            if cur is not None:
                try:
                    if cur.moveToFirst():
                        idx = cur.getColumnIndex('_display_name')
                        if idx >= 0:
                            name = cur.getString(idx) or name
                finally:
                    cur.close()
            name = os.path.basename(name)
            dest = os.path.join(str(ctx.getCacheDir().getAbsolutePath()), name)
            pfd = resolver.openFileDescriptor(uri, 'r')
            fd = pfd.detachFd()
            with os.fdopen(fd, 'rb') as src, open(dest, 'wb') as out:
                while True:
                    chunk = src.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
            Clock.schedule_once(lambda dt: self._set_chosen(dest, name))
        except Exception as e:
            err = f'Could not open selected file:\n{e}'
            Clock.schedule_once(lambda dt: setattr(self, 'report', err))

    def analyze(self):
        if not self.chosen:
            self.report = 'Choose a file first.'
            return
        try:
            p = Path(self.chosen)
            data = p.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            first = data[:32].hex(' ')
            # Preliminary metadata only; header structure has not been identified.
            self.report = (
                f'File: {p.name}\nSize: {len(data):,} bytes ({len(data)/1024/1024:.2f} MiB)\n'
                f'SHA-256: {sha}\n\nFirst 32 bytes (hex):\n{first}\n\n'
                'Status: Header signature and internal resource layout are not yet decoded. '
                'No conversion has been performed. Keep the original backup.'
            )
        except Exception as e:
            self.report = f'Could not read selected file:\n{e}'

if __name__ == '__main__':
    PorterApp().run()

from kivy.app import App
from kivy.lang import Builder
from kivy.utils import platform
from kivy.clock import Clock
from kivy.properties import StringProperty
from pathlib import Path
import os, struct, hashlib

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

    def choose_file(self):
        # Kivy file chooser fallback; Android users can browse files accessible to the app.
        from kivy.uix.filechooser import FileChooserListView
        from kivy.uix.popup import Popup
        chooser = FileChooserListView(path=os.path.expanduser('~'), filters=['*.iff', '*.IFF'],
                                     size_hint=(1, 1))
        box = __import__('kivy.uix.boxlayout', fromlist=['BoxLayout']).BoxLayout(orientation='vertical')
        box.add_widget(chooser)
        from kivy.uix.button import Button
        btn = Button(text='Use selected file', size_hint_y=None, height='48dp')
        box.add_widget(btn)
        pop = Popup(title='Choose cyberface IFF', content=box, size_hint=(.95, .9))
        def accept(_):
            if chooser.selection:
                self.chosen = chooser.selection[0]
                self.selected_file = self.chosen
                self.report = 'File selected. Tap ANALYZE FILE to inspect basic metadata.'
                pop.dismiss()
        btn.bind(on_release=accept)
        pop.open()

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

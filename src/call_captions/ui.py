"""Manual Start/Stop only. Nothing captures on import, refresh, selection or launch."""
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk, filedialog
from .audio import CaptionBuffer
from .process import Mailbox, Worker
from .session import Session
from .windows import candidates, supported


class App:
    def __init__(self, root):
        self.root = root
        root.title('OpsPilot Captions — local playback prototype')
        root.geometry('920x630')
        self.mailbox = Mailbox()
        self.session = Session(lambda source, model, helper, generation:
                               Worker(source, model, helper, generation, self.mailbox))
        self.captions = CaptionBuffer()
        self.sources = []
        self.status = tk.StringVar(value='Idle — not capturing.')
        self.model = tk.StringVar()
        self.helper = tk.StringVar(value=str(Path.cwd() / 'build/native/Release/call-captions-capture.exe'))
        frame = ttk.Frame(root, padding=18)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='OpsPilot Captions', font=('Segoe UI', 22, 'bold')).pack(anchor='w')
        ttk.Label(frame, text='Playback from one selected process tree • local speech recognition • no microphone').pack(anchor='w', pady=8)
        ttk.Label(frame, text='Candidate app (support is confirmed only when native activation succeeds):').pack(anchor='w')
        row = ttk.Frame(frame)
        row.pack(fill='x', pady=4)
        self.choice = ttk.Combobox(row, state='readonly')
        self.choice.pack(side='left', fill='x', expand=True)
        self.refresh_button = ttk.Button(row, text='Refresh', command=self.refresh)
        self.refresh_button.pack(side='left', padx=8)
        self.inputs = []
        for title, variable, directory in [('Extracted local Vosk model', self.model, True),
                                           ('Built native helper', self.helper, False)]:
            ttk.Label(frame, text=title).pack(anchor='w', pady=(8, 0))
            row = ttk.Frame(frame)
            row.pack(fill='x')
            entry = ttk.Entry(row, textvariable=variable)
            entry.pack(side='left', fill='x', expand=True)
            button = ttk.Button(row, text='Browse', command=lambda v=variable, d=directory: self.browse(v, d))
            button.pack(side='left', padx=8)
            self.inputs.extend([entry, button])
        controls = ttk.Frame(frame)
        controls.pack(anchor='w', pady=14)
        self.start_button = ttk.Button(controls, text='Start captions', command=self.start)
        self.start_button.pack(side='left')
        self.stop_button = ttk.Button(controls, text='Stop / clear', command=self.stop, state='disabled')
        self.stop_button.pack(side='left', padx=8)
        ttk.Label(frame, textvariable=self.status, wraplength=860).pack(anchor='w')
        self.text = tk.Text(frame, wrap='word', font=('Segoe UI', 20), height=9, state='disabled',
                            background='#131a22', foreground='#f1f5f9', padx=18, pady=14)
        self.text.pack(fill='both', expand=True, pady=12)
        ttk.Label(frame, wraplength=860, text='Scope is an application tree, not a speaker or browser tab. Other audio in that tree can appear. '
                  'Use synthetic/public speech only; no call-app compatibility is certified yet. Stop clears captions; nothing is saved.').pack(anchor='w')
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.refresh()
        root.after(100, self.poll)

    def browse(self, variable, directory):
        value = filedialog.askdirectory() if directory else filedialog.askopenfilename(filetypes=[('Executable', '*.exe')])
        if value:
            variable.set(value)

    def refresh(self):
        try:
            self.sources = candidates()
            self.choice['values'] = [f'{s.name} — PID {s.pid}' for s in self.sources]
            self.choice.set('')
            self.status.set('Idle — select a candidate. No capture until Start.')
            self.active_controls(False)
        except OSError as error:
            self.sources = []
            self.status.set(str(error))
            self.start_button['state'] = 'disabled'

    def active_controls(self, active):
        self.start_button['state'] = 'disabled' if active or not supported() else 'normal'
        self.stop_button['state'] = 'normal' if active else 'disabled'
        self.refresh_button['state'] = 'disabled' if active else 'normal'
        self.choice['state'] = 'disabled' if active else 'readonly'
        for widget in self.inputs:
            widget['state'] = 'disabled' if active else 'normal'

    def start(self):
        index = self.choice.current()
        if index < 0 or index >= len(self.sources):
            self.status.set('Select a process first; nothing started.')
            return
        if not self.model.get().strip() or not self.helper.get().strip():
            self.status.set('Choose a local model and built native helper; nothing started.')
            return
        try:
            self.captions.clear()
            self.render()
            self.session.start(self.sources[index], self.model.get(), self.helper.get(), supported())
            self.active_controls(True)
            self.status.set('Starting local worker; capture not yet confirmed.')
        except Exception:
            self.stop('Could not start caption worker; stopped, no fallback.')

    def stop(self, status='Stopped — not capturing. Captions cleared.'):
        try:
            self.session.stop()  # fence first; keep ownership and Start disabled on failure
        except Exception:
            self.active_controls(True)
            self.status.set('Shutdown could not be confirmed. Start is blocked; use Stop again.')
            return False
        self.captions.clear()
        self.mailbox.drain()
        self.render()
        self.active_controls(False)
        self.status.set(status)
        return True

    def render(self):
        self.text['state'] = 'normal'
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', self.captions.text())
        self.text['state'] = 'disabled'
        self.text.see('end')

    def poll(self):
        for generation, kind, text in self.mailbox.drain():
            if not self.session.accepts(generation):
                continue
            if kind in ('error', 'ended'):
                self.stop(text)
            elif kind == 'status':
                self.status.set(text)
            else:
                self.captions.update(text, kind == 'final')
                self.render()
        self.root.after(100, self.poll)

    def close(self):
        if self.stop():
            self.root.destroy()


def main():
    if not supported():
        print('OpsPilot Captions requires Windows x64 build 20348+; no capture fallback.', file=sys.stderr)
        return 2
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

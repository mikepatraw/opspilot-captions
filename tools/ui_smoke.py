"""Synthetic Tk integration; no Windows APIs, Vosk, sound or capture processes."""
import tkinter as tk
from unittest.mock import patch
from call_captions import ui
from call_captions.session import Source

class FakeWorker:
    def __init__(self, *args):
        self.stops = 0
    def start(self):
        pass
    def stop(self):
        self.stops += 1

with patch.object(ui, 'supported', return_value=True), \
     patch.object(ui, 'candidates', return_value=[Source(123, 456, 'public-player.exe')]), \
     patch.object(ui, 'Worker', FakeWorker):
    root = tk.Tk()
    root.withdraw()
    app = ui.App(root)
    root.update()
    assert root.title().startswith('OpsPilot Captions')
    def labels(widget):
        for child in widget.winfo_children():
            if child.winfo_class() == 'TLabel':
                yield child.cget('text')
            yield from labels(child)
    assert 'Candidate app (playback compatibility is unverified):' in list(labels(root))
    assert app.session.process is None
    app.choice.current(0)
    assert app.session.process is None
    app.model.set('synthetic-model')
    app.helper.set('synthetic-helper')
    app.start_button.invoke()
    worker = app.session.process
    assert worker is not None
    generation = app.session.generation
    app.mailbox.put(generation, 'status', 'Process-tree loopback opened; local recognition ready. Playback is unverified.')
    app.poll()
    assert app.status.get() == 'Process-tree loopback opened; local recognition ready. Playback is unverified.'
    assert app.session.process is worker  # no text is not an error or capture broadening
    assert app.text.get('1.0', 'end').strip() == ''
    app.mailbox.put(generation, 'final', 'alpha seven')
    app.poll()
    assert app.text.get('1.0', 'end').strip() == 'alpha seven'
    app.stop_button.invoke()
    assert worker.stops == 1
    assert app.text.get('1.0', 'end').strip() == ''
    app.mailbox.put(generation, 'final', 'late text')
    app.poll()
    assert app.text.get('1.0', 'end').strip() == ''
    app.close()
print('PASS: real Tk widgets, manual Start/Stop, rolling text, clear and late-event fence (synthetic backend)')

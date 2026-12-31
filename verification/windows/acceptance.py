"""One hosted synthetic acceptance; all captured samples/text remain in RAM."""
import array
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
from unittest.mock import patch
from oracle import require_phase, require_preflight, summarize

HERE = Path(__file__).resolve().parent
PIN = 'd0802430b420b14c7cf197946dd0429c059eecfb'
GATES = ('no_prestart_capture', 'A_selected', 'B_selected', 'captions', 'production_stop', 'late_fence', 'production_close', 'zero_orphans')
REPORT = {key: 'NOTRUN' for key in GATES}
REASONS = frozenset('''RENDERER_NOT_READY RENDERER_COMMAND_FAILED NATIVE_READY_DEADLINE
NATIVE_PREMATURE_EXIT PCM_TIME_COVERAGE_FAILED EMPTY_PCM_WINDOW
INSUFFICIENT_OR_BACKLOGGED_PCM_COVERAGE SELECTED_SIGNAL_OR_LEAKAGE_FAILURE
UNSELECTED_ONLY_PCM_LEAKAGE OWNED_HANDLE_UNAVAILABLE PROCESS_SNAPSHOT_FAILED
PROCESS_SNAPSHOT_EMPTY JOB_CLEANUP_FAILED PROCESS_CLEANUP_FAILED READER_CLEANUP_FAILED
PIPE_CLEANUP_FAILED PRODUCTION_WORKER_ENDED PRODUCTION_READY_DEADLINE
REAL_VISIBLE_SOURCE_ENUMERATION_FAILED PRESTART_PROCESS_EFFECT NATIVE_CHILD_IDENTITY_FAILED
UNEXPECTED_WORKER_DESCENDANT CAPTION_WORKER_ENDED RELEVANT_CAPTION_NOT_OBSERVED
PRODUCTION_STOP_NOT_CLOSED STOP_NOT_CLEARED LATE_EVENT_FENCE_FAILED
PRODUCTION_CLOSE_NOT_CLOSED WINDOW_CLOSE_OR_CLEAR_FAILED OWNED_ORPHANS_OR_PLAYER_TERMINATED
RENDERER_NOT_IN_PROCESS'''.split())

def failure_reason(error):
    value = error.args[0] if error.args else None
    return value if isinstance(value, str) and value in REASONS else 'UNCLASSIFIED_TEST_FAILURE'

def emit(gate, **value):
    print(json.dumps(dict(gate=gate, **value), sort_keys=True), flush=True)

def descendants(pid):
    # Metadata only. Toolhelp snapshot: retain only the exact owned root's descendants.
    class Entry(C.Structure):
        _fields_ = [('size', W.DWORD), ('usage', W.DWORD), ('pid', W.DWORD),
                    ('heap', C.c_size_t), ('module', W.DWORD), ('threads', W.DWORD),
                    ('parent', W.DWORD), ('priority', W.LONG), ('flags', W.DWORD),
                    ('name', W.WCHAR * 260)]
    k = C.WinDLL('kernel32', use_last_error=True)
    k.CreateToolhelp32Snapshot.argtypes = [W.DWORD, W.DWORD]
    k.CreateToolhelp32Snapshot.restype = W.HANDLE
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [W.HANDLE, C.POINTER(Entry)]
    k.Process32FirstW.restype = k.Process32NextW.restype = W.BOOL
    k.CloseHandle.argtypes = [W.HANDLE]
    snapshot = k.CreateToolhelp32Snapshot(2, 0)
    if snapshot == W.HANDLE(-1).value: raise ValueError('PROCESS_SNAPSHOT_FAILED')
    pairs = []
    try:
        entry = Entry(); entry.size = C.sizeof(entry)
        more = k.Process32FirstW(snapshot, C.byref(entry))
        if not more: raise ValueError('PROCESS_SNAPSHOT_EMPTY')
        while more:
            pairs.append((entry.pid, entry.parent))
            more = k.Process32NextW(snapshot, C.byref(entry))
    finally: k.CloseHandle(snapshot)
    owned = {pid}
    for _ in range(len(pairs)):
        new = {p for p, parent in pairs if parent in owned}
        if new <= owned: break
        owned |= new
    return owned - {pid}

class Handles:
    def __init__(self, pids):
        self.k = k = C.WinDLL('kernel32', use_last_error=True)
        k.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]; k.OpenProcess.restype = W.HANDLE
        k.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]; k.WaitForSingleObject.restype = W.DWORD
        k.CloseHandle.argtypes = [W.HANDLE]
        self.items = []
        for pid in pids:
            handle = k.OpenProcess(0x100000, False, pid)
            if not handle:
                self.release()
                raise ValueError('OWNED_HANDLE_UNAVAILABLE')
            self.items.append(handle)
    def closed(self):
        return all(self.k.WaitForSingleObject(h, 3000) == 0 for h in self.items)
    def release(self):
        for h in self.items: self.k.CloseHandle(h)
        self.items.clear()

def retire(child, job=None, thread=None):
    """Best-effort cleanup of this exact owned handle, never a new acceptance trial."""
    errors = []
    if job is not None:
        try: job.stop()
        except Exception:
            errors.append('JOB_CLEANUP_FAILED')
            # Close our kill-on-close job on failure, not another Stop acceptance.
            if job.handle:
                job.k.CloseHandle(job.handle); job.handle = None
    try:
        if child.poll() is None: child.terminate()
        child.wait(timeout=3)
    except Exception: errors.append('PROCESS_CLEANUP_FAILED')
    for pipe in (child.stdin, child.stdout):
        if pipe is child.stdout and thread is not None:
            try:
                thread.join(timeout=2)
                if thread.is_alive(): errors.append('READER_CLEANUP_FAILED'); continue
            except RuntimeError: pass  # Thread constructed but not started.
        if pipe is not None:
            try: pipe.close()
            except Exception: errors.append('PIPE_CLEANUP_FAILED')
    if errors: raise ValueError(errors[0])

class Player:
    def __init__(self, fixture, label):
        from call_captions.job import Job
        self.child = subprocess.Popen([fixture, 'render', label], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.job = None; self.thread = None
        self.replies = queue.Queue()
        def read():
            for line in self.child.stdout: self.replies.put(line.strip())
        try:
            self.job = Job(int(self.child._handle))
            self.thread = threading.Thread(target=read, daemon=True); self.thread.start()
            if self.replies.get(timeout=10) != 'ready': raise ValueError('RENDERER_NOT_READY')
        except Exception:
            retire(self.child, self.job, self.thread)
            raise
    def command(self, value):
        self.child.stdin.write(value+'\n'); self.child.stdin.flush()
        if self.replies.get(timeout=15) != 'ok': raise ValueError('RENDERER_COMMAND_FAILED')
    def stop(self):
        retire(self.child, self.job, self.thread)

class Probe:
    def __init__(self, helper, source):
        from call_captions.windows import identity
        from call_captions.job import Job
        parent = identity(os.getpid())
        self.child = subprocess.Popen([helper, str(source.pid), str(source.created),
            str(parent.pid), str(parent.created)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.job = None; self.thread = None
        self.frames = queue.Queue(maxsize=200)
        self.ready = threading.Event(); self.error = None
        def read():
            try:
                if self.child.stdout.read(8) != b'CCPCM01\n': raise ValueError('NATIVE_HEADER_FAILED')
                self.ready.set()
                while True:
                    raw = self.child.stdout.read(17640)
                    if not raw: break
                    if len(raw) != 17640: raise ValueError('PCM_FRAME_TRUNCATED')
                    pcm = array.array('h'); pcm.frombytes(raw)
                    # No PCM retained beyond this single 100ms frame.
                    result = summarize([(pcm[i]+pcm[i+1])/65536 for i in range(0,len(pcm),2)])
                    self.frames.put_nowait((time.monotonic(), result))
                self.error = 'NATIVE_EOF'
            except Exception: self.error = 'NATIVE_STREAM_FAILED'
        try:
            self.job = Job(int(self.child._handle))
            self.thread = threading.Thread(target=read, daemon=True); self.thread.start()
            if not self.ready.wait(12): raise ValueError('NATIVE_READY_DEADLINE')
        except Exception:
            retire(self.child, self.job, self.thread)
            raise
    def phase(self, selected, audible):
        time.sleep(0.5)
        start = time.monotonic(); end = start+3
        data = []; times = []
        while time.monotonic() < end+0.15:
            try: stamp, metric = self.frames.get(timeout=0.15)
            except queue.Empty: continue
            if start <= stamp < end: data.append(metric); times.append(stamp)
        if self.error or self.child.poll() is not None: raise ValueError('NATIVE_PREMATURE_EXIT')
        if not times or times[0]-start > 0.25 or end-times[-1] > 0.25 or any(
            b-a > 0.25 for a,b in zip(times,times[1:])):
            raise ValueError('PCM_TIME_COVERAGE_FAILED')
        return require_phase(data, selected, audible)
    def stop(self):
        retire(self.child, self.job, self.thread)

def signal_test(helper, players):
    from call_captions.windows import identity
    for index, frequency in ((0,997),(1,1511)):
        selected = players[index]; other = players[1-index]
        REPORT['A_selected' if index == 0 else 'B_selected'] = 'FAIL'
        probe = Probe(helper, identity(selected.child.pid))
        try:
            selected.command('on'); other.command('off')
            emit('signal', source=index, phase='selected_only', **probe.phase(frequency, True))
            selected.command('off'); other.command('on')
            emit('signal', source=index, phase='unselected_only', **probe.phase(frequency, False))
            selected.command('on')
            emit('signal', source=index, phase='both', **probe.phase(frequency, True))
            REPORT['A_selected' if index == 0 else 'B_selected'] = 'PASS'
        finally:
            probe.stop(); selected.command('off'); other.command('off')

def ui_test(helper, model, players):
    import tkinter as tk
    from call_captions import ui
    from call_captions.process import Worker
    from call_captions.windows import identity
    root = tk.Tk()
    created = []
    class MeasuredWorker(Worker):
        # Observe only: preserve every real production startup/read/Stop method.
        def __init__(self, *args):
            super().__init__(*args); created.append(self)
    app = None
    handles = []
    def pump(seconds):
        end = time.monotonic()+seconds
        while time.monotonic() < end:
            root.update(); time.sleep(0.02)
    def wait_ready():
        end = time.monotonic()+35
        while time.monotonic() < end:
            pump(0.1)
            if 'loopback opened' in app.status.get(): return
            if app.session.process is None: raise ValueError('PRODUCTION_WORKER_ENDED')
        raise ValueError('PRODUCTION_READY_DEADLINE')
    try:
        with patch.object(ui, 'Worker', MeasuredWorker):
            app = ui.App(root); pump(0.25)
            app.refresh()
            ids = [x.pid for x in app.sources]
            for p in players:
                if p.child.pid not in ids: raise ValueError('REAL_VISIBLE_SOURCE_ENUMERATION_FAILED')
            app.choice.current(ids.index(players[0].child.pid))
            app.model.set(model); app.helper.set(helper); pump(0.25)
            expected = {p.child.pid for p in players}
            REPORT['no_prestart_capture'] = 'FAIL'
            if created or app.session.process is not None or descendants(os.getpid()) != expected:
                raise ValueError('PRESTART_PROCESS_EFFECT')
            REPORT['no_prestart_capture'] = 'PASS'
            # Distinct Start admissions: active Stop for A, then active Close for B.
            for index in (0,1):
                app.choice.current(ids.index(players[index].child.pid))
                app.start_button.invoke(); wait_ready()
                worker = app.session.process
                pids = descendants(worker.child.pid)
                if len(pids) != 1: raise ValueError('NATIVE_CHILD_IDENTITY_FAILED')
                helper_pid = next(iter(pids))
                if identity(helper_pid).name.lower() != Path(helper).name.lower():
                    raise ValueError('UNEXPECTED_WORKER_DESCENDANT')
                bound = Handles([worker.child.pid, helper_pid]); handles.append(bound)
                # Synchronous synthetic speech stays inside selected renderer process.
                REPORT['captions'] = 'FAIL'
                players[index].command('say')
                end = time.monotonic()+12; relevant = False
                while time.monotonic() < end:
                    pump(0.1)
                    text = app.text.get('1.0','end').strip().lower()
                    if ('alpha' if index == 0 else 'bravo') in text and ('seven' if index == 0 else 'nine') in text:
                        relevant = True; break
                    if app.session.process is None: raise ValueError('CAPTION_WORKER_ENDED')
                emit('caption_content', source=index, relevant=relevant)
                if not relevant: raise ValueError('RELEVANT_CAPTION_NOT_OBSERVED')
                generation = app.session.generation
                if index == 0:
                    REPORT['production_stop'] = 'FAIL'
                    app.stop_button.invoke(); pump(0.25)
                    if app.session.process is not None or not bound.closed() or worker.reader.is_alive() or worker.job.handle is not None:
                        raise ValueError('PRODUCTION_STOP_NOT_CLOSED')
                    if app.text.get('1.0','end').strip() or app.captions.text(): raise ValueError('STOP_NOT_CLEARED')
                    REPORT['production_stop'] = 'PASS'
                    status = app.status.get()
                    REPORT['late_fence'] = 'FAIL'
                    for kind in ('partial','final','status','error','ended'):
                        app.mailbox.put(generation, kind, 'synthetic late event')
                    pump(0.25)
                    if app.text.get('1.0','end').strip() or app.status.get() != status:
                        raise ValueError('LATE_EVENT_FENCE_FAILED')
                    REPORT['late_fence'] = 'PASS'
                else:
                    # Invoke registered WM_DELETE_WINDOW command, not a mock close.
                    REPORT['production_close'] = 'FAIL'
                    root.tk.call(root.protocol('WM_DELETE_WINDOW'))
                    if app.session.process is not None or not bound.closed() or worker.reader.is_alive() or worker.job.handle is not None:
                        raise ValueError('PRODUCTION_CLOSE_NOT_CLOSED')
                    if root.tk.call('info', 'commands', '.') or app.captions.text():
                        raise ValueError('WINDOW_CLOSE_OR_CLEAR_FAILED')
                    REPORT['production_close'] = 'PASS'
                REPORT['zero_orphans'] = 'FAIL'
                if descendants(os.getpid()) != expected or any(p.child.poll() is not None for p in players):
                    raise ValueError('OWNED_ORPHANS_OR_PLAYER_TERMINATED')
            REPORT['captions'] = 'PASS'; REPORT['zero_orphans'] = 'PASS'
    finally:
        try:
            if app and app.session.process is not None:
                worker = app.session.process
                retire(worker.child, worker.job, worker.reader)
        finally:
            try:
                for bound in handles: bound.release()
            finally:
                try: root.destroy()
                except tk.TclError: pass

def main():
    # Workflow verifies this before dependency/model acquisition; repeat data guard only.
    helper, fixture, model, preflight_file = sys.argv[1:]
    require_preflight(json.loads(Path(preflight_file).read_text()), 0)
    if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('RUNNER_OS') != 'Windows':
        raise ValueError('HOSTED_WINDOWS_ONLY')
    emit('input', application=PIN, helper_sha256=hashlib.sha256(Path(helper).read_bytes()).hexdigest(),
         model='vosk-model-small-en-us-0.15', synthetic_signals_hz=[997,1511], speech_engine='Windows in-process SAPI default voice')
    players = []
    stage = 'renderers'
    code = 1
    try:
        for label in ('A','B'): players.append(Player(fixture,label))
        if descendants(players[0].child.pid) or descendants(players[1].child.pid):
            raise ValueError('RENDERER_NOT_IN_PROCESS')
        stage = 'signal'; signal_test(helper, players)
        stage = 'production_ui'; ui_test(helper,model,players)
        code = 0
    except Exception as error:
        # Never serialize raw exception, PCM, widget contents, or transcript.
        emit('failure', stage=stage, error_class=type(error).__name__, reason=failure_reason(error))
    finally:
        cleanup_ok = True
        for player in reversed(players):
            try: player.stop()
            except Exception: cleanup_ok = False
        if descendants(os.getpid()): cleanup_ok = False
        emit('cleanup', owned_zero=cleanup_ok)
        if not cleanup_ok: code = 1
        emit('acceptance', source_pin=PIN, status='PASS' if code == 0 else 'FAIL', gates=REPORT)
    return code

if __name__ == '__main__': raise SystemExit(main())

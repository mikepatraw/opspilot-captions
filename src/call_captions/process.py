"""UI-owned subprocess lifetime and bounded, non-persistent caption mailbox."""
from collections import deque
import json
import os
import subprocess
import sys
import threading


class Mailbox:
    def __init__(self):
        self.items = deque(maxlen=32)
        self.lock = threading.Lock()

    def put(self, generation, kind, text):
        with self.lock:
            self.items.append((generation, kind, str(text)[:1000]))

    def drain(self):
        with self.lock:
            values = list(self.items)
            self.items.clear()
            return values


class Worker:
    def __init__(self, source, model, helper, generation, mailbox):
        self.generation = generation
        self.mailbox = mailbox
        self.stopped = threading.Event()
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONUNBUFFERED='1')
        self.job = None
        self.child = subprocess.Popen(
            [sys.executable, '-m', 'call_captions.worker', '--pid', str(source.pid),
             '--created', str(source.created), '--model', model, '--helper', helper],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=env, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            if sys.platform == 'win32':
                from .job import Job
                # CPython Windows Popen retains the original process HANDLE, avoiding PID races.
                self.job = Job(int(self.child._handle))
            self.reader = threading.Thread(target=self._read, daemon=True)
            self.reader.start()
        except Exception:
            if self.job is not None:
                self.job.stop()
            if self.child.poll() is None:
                self.child.terminate()
            self.child.wait(timeout=2)
            if self.child.stdin and not self.child.stdin.closed:
                self.child.stdin.close()
            if self.child.stdout:
                self.child.stdout.close()
            raise

    def start(self):
        if self.child.stdin is None or self.child.stdin.closed:
            raise RuntimeError('Worker startup already admitted or unavailable.')
        self.child.stdin.write(b'START\n')
        self.child.stdin.flush()
        self.child.stdin.close()

    def _read(self):
        try:
            while not self.stopped.is_set():
                raw = self.child.stdout.readline(8193)
                if not raw:
                    break
                if len(raw) > 8192 or not raw.endswith(b'\n'):
                    raise ValueError('Invalid worker message.')
                item = json.loads(raw)
                kind = item.get('kind')
                if kind not in ('status', 'partial', 'final', 'error'):
                    raise ValueError('Invalid worker event.')
                self.mailbox.put(self.generation, kind, item.get('text', ''))
        except Exception:
            self.mailbox.put(self.generation, 'error', 'Caption worker protocol failed; stopped.')
        finally:
            self.mailbox.put(self.generation, 'ended', 'Caption worker ended; stopped.')

    def stop(self):
        # Stop is destructive only to OUR worker. Its pipe closes; native helper monitors its owner.
        self.stopped.set()
        if self.job is not None:
            self.job.stop()  # waits for zero active processes, including native capture
        if self.child.poll() is None:
            self.child.terminate()
        try:
            self.child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.child.kill()
            self.child.wait(timeout=2)
        self.reader.join(timeout=1)
        if not self.reader.is_alive() and self.child.stdout:
            self.child.stdout.close()

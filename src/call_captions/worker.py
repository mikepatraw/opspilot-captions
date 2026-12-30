"""In-memory PCM -> explicit local Vosk model. No network or output files."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import os
from .audio import mono_pcm16
from .windows import identity, supported


def emit(kind, text=''):
    print(json.dumps({'kind': kind, 'text': text[:1000]}, ensure_ascii=True), flush=True)


def local_path(value, directory=False):
    if str(value).startswith(('\\\\', '//')):
        raise ValueError('Network paths are not supported.')
    path = Path(value).absolute()
    if str(path).startswith(('\\\\', '//')):
        raise ValueError('Network paths are not supported.')
    if sys.platform == 'win32':
        import ctypes
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        k.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
        k.GetDriveTypeW.restype = ctypes.c_uint32
        if k.GetDriveTypeW(path.anchor) not in (2, 3):  # removable or fixed local disk
            raise ValueError('A local disk path is required.')
        k.GetFileAttributesW.argtypes = [ctypes.c_wchar_p]
        k.GetFileAttributesW.restype = ctypes.c_uint32
        # Reject reparse ancestors BEFORE traversing into a junction/network redirect.
        for part in [*reversed(path.parents), path]:
            attributes = k.GetFileAttributesW(str(part))
            if attributes == 0xFFFFFFFF:
                raise FileNotFoundError('Local input is unavailable.')
            if attributes & 0x400:
                raise ValueError('Reparse paths are not supported for model/helper inputs.')
    path = path.resolve(strict=True)
    if directory and not path.is_dir():
        raise ValueError('Choose an extracted local Vosk model directory.')
    if not directory and not path.is_file():
        raise ValueError('Native helper is missing.')
    return path


def deny_network(event, _args):
    if event in ('socket.connect', 'socket.getaddrinfo', 'socket.bind', 'socket.sendto'):
        raise PermissionError('Network disabled in caption worker.')


def transcribe(stream, recognizer, publish):
    """Fixed PCM framing, bounded reads; injection seam for inert protocol tests."""
    if stream.read(8) != b'CCPCM01\n':
        raise ValueError('Native capture did not activate.')
    publish('status', 'Process-tree loopback opened; local recognition ready. Playback is unverified.')
    pending = b''
    while True:
        chunk = stream.read(17640)  # at most 100 ms of stereo PCM, may be short on a pipe
        if not chunk:
            if pending:
                raise ValueError('Truncated PCM frame.')
            return
        chunk = pending + chunk
        usable = len(chunk) - len(chunk) % 4
        pending = chunk[usable:]
        if not usable:
            continue
        if recognizer.AcceptWaveform(mono_pcm16(chunk[:usable])):
            result = json.loads(recognizer.Result())
            publish('final', str(result.get('text', '')))
        else:
            result = json.loads(recognizer.PartialResult())
            publish('partial', str(result.get('partial', '')))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pid', type=int, required=True)
    parser.add_argument('--created', type=int, required=True)
    parser.add_argument('--model', required=True)
    parser.add_argument('--helper', required=True)
    args = parser.parse_args()
    child = None
    stage = 'platform'
    try:
        if not supported():
            raise ValueError('Windows process loopback unavailable.')
        # UI assigns our Windows job BEFORE granting this one-shot startup gate.
        if sys.stdin.buffer.readline(16) != b'START\n':
            raise ValueError('Explicit Start admission missing.')
        stage = 'local-inputs'
        model_path = local_path(args.model, directory=True)
        helper = local_path(args.helper)
        if helper.suffix.lower() != '.exe':
            raise ValueError('Expected native capture executable.')
        stage = 'source-identity'
        selected = identity(args.pid)
        if selected.created != args.created or args.pid == os.getpid():
            raise ValueError('Source exited or PID was reused.')
        # Never pass a model name or language: those forms can auto-download.
        sys.addaudithook(deny_network)
        from vosk import Model, KaldiRecognizer, SetLogLevel
        SetLogLevel(-1)
        stage = 'model-load'
        emit('status', 'Loading local model; audio capture has not started.')
        model = Model(str(model_path))
        recognizer = KaldiRecognizer(model, 44100)
        # Revalidate after a potentially slow model load, immediately before native activation.
        stage = 'source-identity'
        if identity(args.pid) != selected:
            raise ValueError('Source changed.')
        parent = identity(os.getpid())
        stage = 'native-capture'
        child = subprocess.Popen([str(helper), str(args.pid), str(args.created),
                                  str(parent.pid), str(parent.created)],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        transcribe(child.stdout, recognizer, emit)
        code = child.wait(timeout=2)
        emit('error', f'Native capture ended (exit {code}); stopped, no fallback.')
        return 1
    except Exception:
        # Do not log model contents, raw exceptions, PCM, transcripts or private paths.
        emit('error', f'{stage} failed; stopped, no microphone/system-audio fallback.')
        return 1
    finally:
        if child is not None:
            if child.poll() is None:
                child.terminate()
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            if child.stdout:
                child.stdout.close()


if __name__ == '__main__':
    raise SystemExit(main())

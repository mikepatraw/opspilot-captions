import array
import ctypes
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from call_captions.worker import transcribe, local_path, deny_network
from call_captions.process import Mailbox
from call_captions.job import Limits, ExtendedLimits, Accounting

class Recognizer:
    def __init__(self):
        self.received = []
    def AcceptWaveform(self, data):
        self.received.append(data)
        return True
    def Result(self):
        return json.dumps({'text': 'synthetic selected stream'})

class ProtocolTests(unittest.TestCase):
    def test_selected_stream_only_is_delivered_to_recognizer_simulation(self):
        # No OS capture here: feed only A to the actual PCM pipeline, keep B separate.
        selected = array.array('h', [1000, 1000] * 100).tobytes()
        unselected = array.array('h', [-2000, -2000] * 100).tobytes()
        recognizer = Recognizer()
        events = []
        transcribe(io.BytesIO(b'CCPCM01\n' + selected), recognizer,
                   lambda *event: events.append(event))
        self.assertEqual(recognizer.received, [array.array('h', [1000] * 100).tobytes()])
        self.assertNotIn(unselected, recognizer.received)
        self.assertEqual(events[-1], ('final', 'synthetic selected stream'))

    def test_open_loopback_status_does_not_claim_verified_playback(self):
        # A header with no PCM is valid: no playback is not an activation error.
        recognizer = Recognizer()
        events = []
        transcribe(io.BytesIO(b'CCPCM01\n'), recognizer, lambda *event: events.append(event))
        self.assertEqual(events, [('status', 'Process-tree loopback opened; local recognition ready. Playback is unverified.')])
        self.assertEqual(recognizer.received, [])

    def test_failed_activation_never_delivers_audio(self):
        recognizer = Recognizer()
        with self.assertRaises(ValueError):
            transcribe(io.BytesIO(b'bad data'), recognizer, lambda *args: None)
        self.assertEqual(recognizer.received, [])

    def test_partial_frames_are_reassembled_and_truncation_rejected(self):
        class ShortRead(io.BytesIO):
            def read(self, size=-1):
                return super().read(size if self.tell() == 0 else min(size, 3))
        recognizer = Recognizer()
        transcribe(ShortRead(b'CCPCM01\n' + b'\x00' * 12), recognizer, lambda *args: None)
        self.assertEqual(b''.join(recognizer.received), b'\x00' * 6)
        with self.assertRaises(ValueError):
            transcribe(io.BytesIO(b'CCPCM01\n' + b'\x00' * 3), Recognizer(), lambda *args: None)

    def test_mailbox_is_bounded_and_draining_clears(self):
        mailbox = Mailbox()
        for i in range(1000):
            mailbox.put(1, 'partial', str(i))
        values = mailbox.drain()
        self.assertEqual(len(values), 32)
        self.assertEqual(values[-1], (1, 'partial', '999'))
        self.assertEqual(mailbox.drain(), [])

    def test_unc_paths_rejected_before_path_resolution(self):
        with patch.object(Path, 'resolve', side_effect=AssertionError('must not resolve')):
            with self.assertRaises(ValueError):
                local_path('\\\\server\\model', directory=True)

    def test_model_path_must_already_exist(self):
        with self.assertRaises(FileNotFoundError):
            local_path('this-model-is-not-present-64b1a6bb', directory=True)

    def test_network_guard_rejects_connect_and_dns(self):
        for event in ('socket.connect', 'socket.getaddrinfo', 'socket.sendto', 'socket.bind'):
            with self.assertRaises(PermissionError):
                deny_network(event, ())
        deny_network('open', ())

    @unittest.skipIf(sys.platform == 'win32', 'Linux platform rejection test')
    def test_real_worker_and_ui_fail_closed_on_linux(self):
        command = [sys.executable, '-m', 'call_captions.worker', '--pid', '123',
                   '--created', '456', '--model', 'absent', '--helper', 'absent']
        child = subprocess.run(command, input=b'START\n', capture_output=True, timeout=5)
        self.assertEqual(child.returncode, 1)
        result = json.loads(child.stdout)
        self.assertEqual(result['kind'], 'error')
        self.assertIn('platform failed', result['text'])
        ui = subprocess.run([sys.executable, '-m', 'call_captions.ui'], capture_output=True, timeout=5)
        self.assertEqual(ui.returncode, 2)
        self.assertIn(b'no capture fallback', ui.stderr)

    def test_x64_job_structure_layout(self):
        if ctypes.sizeof(ctypes.c_void_p) != 8:
            self.skipTest('x64 layout')
        self.assertEqual(ctypes.sizeof(Limits), 64)
        self.assertEqual(ctypes.sizeof(ExtendedLimits), 144)
        self.assertEqual(ctypes.sizeof(Accounting), 48)

    def test_native_static_contract_is_include_only(self):
        # Static source assertion only, NOT Windows source-isolation proof.
        native = Path('native/capture.cpp').read_text()
        self.assertIn('PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE', native)
        self.assertIn('VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK', native)
        for forbidden in ('EXCLUDE_TARGET_PROCESS_TREE', 'GetDefaultAudioEndpoint',
                          'IMMDeviceEnumerator', 'eCapture'):
            self.assertNotIn(forbidden, native)

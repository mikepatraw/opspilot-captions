import array
import unittest
from call_captions.audio import mono_pcm16, CaptionBuffer

class AudioTests(unittest.TestCase):
    def test_downmix_stereo_without_cross_frame_leak(self):
        samples = array.array('h', [1000, -1000, 3000, 1000, -32768, -32768])
        result = array.array('h')
        result.frombytes(mono_pcm16(samples.tobytes()))
        self.assertEqual(list(result), [0, 2000, -32768])
        with self.assertRaises(ValueError):
            mono_pcm16(b'\x00')

    def test_rolling_captions_are_bounded_and_partial_replaces(self):
        view = CaptionBuffer(limit=2)
        view.update('one', True)
        view.update('two', True)
        view.update('three', True)
        view.update('par', False)
        view.update('partial', False)
        self.assertEqual(view.text(), 'two\nthree\npartial')
        view.clear()
        self.assertEqual(view.text(), '')

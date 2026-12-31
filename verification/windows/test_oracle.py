"""Inert tests: no Windows import, endpoint, render, capture, model or subprocess."""
import math
import unittest
from oracle import summarize, require_phase, PreflightBlocked, require_preflight

class OracleTests(unittest.TestCase):
    def test_selected(self):
        x = [0.18 * math.sin(2 * math.pi * 997 * i / 44100) for i in range(4410)]
        m = summarize(x)
        require_phase([m] * 30, selected=997, audible=True)
        with self.assertRaises(ValueError):
            require_phase([m] * 30, selected=1511, audible=True)
        with self.assertRaises(ValueError):
            require_phase([m] * 30, selected=997, audible=False)

    def test_mixed_leakage_rejected(self):
        m = summarize([0.18 * (math.sin(2*math.pi*997*i/44100) +
                    math.sin(2*math.pi*1511*i/44100)) for i in range(4410)])
        with self.assertRaises(ValueError):
            require_phase([m] * 30, selected=997, audible=True)

    def test_silence_requires_coverage(self):
        m = summarize([0.0] * 4410)
        require_phase([m] * 30, selected=997, audible=False)
        for frames in ([], [m]):
            with self.assertRaises(ValueError):
                require_phase(frames, selected=997, audible=False)
        with self.assertRaises(ValueError):
            require_phase([m] * 30, selected=997, audible=True)

    def test_fail_closed(self):
        good = dict(status='PASS', session_id=1, session_known=True, wts_active=True,
                    visible_station=True, input_desktop=True, active_render_count=1,
                    enumeration_hr='0x00000000', default_render_hr='0x00000000',
                    capture_starts=0, renderer_starts=0)
        require_preflight(good, 0)
        for key in ('session_known', 'wts_active', 'visible_station', 'input_desktop'):
            with self.assertRaises(PreflightBlocked): require_preflight(dict(good, **{key:False}), 0)
        for value in (dict(good, session_id=0), dict(good, active_render_count=0),
                      dict(good, status='BLOCKED'), dict(good, default_render_hr='0x80070490')):
            with self.assertRaises(PreflightBlocked): require_preflight(value, 0)
        with self.assertRaises(PreflightBlocked): require_preflight(good, 78)

if __name__ == '__main__': unittest.main()

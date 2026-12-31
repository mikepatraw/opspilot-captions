"""Pure aggregate-only signal/preflight oracle; no device access or persistence."""
import math

class PreflightBlocked(Exception):
    pass

def require_preflight(value, code):
    if (code != 0 or value.get('status') != 'PASS' or
        not isinstance(value.get('session_id'), int) or value['session_id'] <= 0 or
        any(value.get(k) is not True for k in
            ('session_known', 'wts_active', 'visible_station', 'input_desktop')) or
        value.get('active_render_count', 0) <= 0 or
        value.get('enumeration_hr') != '0x00000000' or
        value.get('default_render_hr') != '0x00000000' or
        value.get('capture_starts') != 0 or value.get('renderer_starts') != 0):
        raise PreflightBlocked('HOSTED_AUDIO_SESSION_UNAVAILABLE')

def summarize(samples):
    n = len(samples)
    if not n: raise ValueError('EMPTY_PCM_WINDOW')
    result = {'samples': n, 'rms': math.sqrt(sum(x*x for x in samples)/n)}
    for hz in (997, 1511):
        coefficient = 2 * math.cos(2 * math.pi * hz / 44100)
        q1 = q2 = 0.0
        for x in samples:
            q0 = x + coefficient*q1 - q2
            q2, q1 = q1, q0
        result[str(hz)] = 2 * math.sqrt(max(0, q1*q1 + q2*q2 - coefficient*q1*q2))/n
    return result

def require_phase(frames, selected, audible):
    # Three seconds measured, with 0.5s transition exclusion either side.
    count = sum(x['samples'] for x in frames)
    if not 44100*2.7 <= count <= 44100*3.3:
        raise ValueError('INSUFFICIENT_OR_BACKLOGGED_PCM_COVERAGE')
    other = 1511 if selected == 997 else 997
    rms = max(x['rms'] for x in frames)
    wanted = sum(x[str(selected)] for x in frames)/len(frames)
    leakage = max(x[str(other)] for x in frames)
    if audible:
        if wanted < 0.01 or leakage > max(0.0005, wanted*0.01):
            raise ValueError('SELECTED_SIGNAL_OR_LEAKAGE_FAILURE')
    elif rms > 0.0005:
        raise ValueError('UNSELECTED_ONLY_PCM_LEAKAGE')
    return {'samples':count, 'max_rms':round(rms, 7), 'selected_amplitude':round(wanted, 7),
            'unselected_max_amplitude':round(leakage, 7)}

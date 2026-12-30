"""Bounded in-memory audio conversion and rolling captions; no persistence."""
import array
from collections import deque
import sys


def mono_pcm16(data):
    if len(data) % 4:
        raise ValueError('Incomplete stereo PCM frame.')
    stereo = array.array('h')
    stereo.frombytes(data)
    if sys.byteorder != 'little':
        stereo.byteswap()
    mono = array.array('h', ((stereo[i] + stereo[i + 1]) // 2
                            for i in range(0, len(stereo), 2)))
    if sys.byteorder != 'little':
        mono.byteswap()
    return mono.tobytes()


class CaptionBuffer:
    def __init__(self, limit=8):
        self.lines = deque(maxlen=limit)
        self.partial = ''

    def update(self, text, final):
        text = str(text).strip()[:1000]
        if final:
            if text:
                self.lines.append(text)
            self.partial = ''
        else:
            self.partial = text

    def text(self):
        return '\n'.join([*self.lines, *([self.partial] if self.partial else [])])

    def clear(self):
        self.lines.clear()
        self.partial = ''

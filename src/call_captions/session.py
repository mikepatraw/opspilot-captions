"""Explicit session ownership, independent of Tk and Windows."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Source:
    pid: int
    created: int
    name: str

class Session:
    def __init__(self, spawn):
        self.spawn = spawn
        self.process = None
        self.generation = 0

    def start(self, source, model, helper, supported):
        if self.process is not None:
            raise RuntimeError('Stop the current session first.')
        if (not supported or not isinstance(source, Source) or
                not 0 < source.pid <= 0xFFFFFFFF or source.created <= 0):
            raise ValueError('Process-scoped capture is unavailable for this source.')
        self.generation += 1
        self.process = self.spawn(source, model, helper, self.generation)
        self.process.start()  # publish ownership BEFORE granting native admission
        return self.generation

    def accepts(self, generation):
        return self.process is not None and generation == self.generation

    def stop(self):
        self.generation += 1  # fence first, retain ownership if shutdown fails
        if self.process is not None:
            self.process.stop()
            self.process = None

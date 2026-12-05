# PC-Attrappe für MicroPython machine
class Pin:
    OUT = 1
    IN = 0
    log = {}
    def __init__(self, id, mode=0, value=None):
        self.id = id
        if value is not None:
            Pin.log[id] = value
    def value(self, v=None):
        if v is None:
            return Pin.log.get(self.id, 0)
        Pin.log[self.id] = v

class WDT:
    def __init__(self, timeout=0): pass
    def feed(self): pass

def reset(): raise SystemExit("reset")

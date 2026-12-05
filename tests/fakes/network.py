STA_IF = 0
def hostname(n=None): return "relais"
class WLAN:
    PM_NONE = 0x111022
    def __init__(self, i): pass
    def active(self, v=None): return True
    def config(self, **k): pass
    def isconnected(self): return True
    def connect(self, s, p): pass
    def disconnect(self): pass
    def scan(self): return [(b"Heim", b"", 1, -50, 3, 0), (b"Heim", b"", 6, -70, 3, 0), (b"Gast", b"", 11, -80, 0, 0), (b"", b"", 1, -40, 3, 0)]
    def status(self, k=None): return -55
    def ifconfig(self, c=None): return ("127.0.0.1", "255.0.0.0", "", "")

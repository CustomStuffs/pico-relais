# PC-Attrappe für MicroPython bluetooth (nur was ble.py braucht)
import uuid as _u
class UUID:
    def __init__(self, s): self.u = _u.UUID(s)
    def __bytes__(self): return self.u.bytes[::-1]
class BLE:
    inst = None
    def __init__(self):
        BLE.inst = self; self.rx = b""; self.sent = []; self.adv = 0
    def active(self, v=None): return True
    def config(self, *a, **k):
        if a == ("mac",): return (0, b"\x28\xcd\xc1\x00\xab\x12")
    def irq(self, h): self.h = h
    def gatts_register_services(self, s): return ((1, 2),)
    def gatts_set_buffer(self, h, n, append=False): pass
    def gap_advertise(self, i, adv_data=None, resp_data=None, connectable=True): self.adv += 1
    def gatts_read(self, h): return self.rx
    def gatts_notify(self, c, h, d):
        assert len(d) <= 244; self.sent.append((c, bytes(d)))

# Relais an GPIOs: schalten, Timer, Zustand im Flash speichern
from machine import Pin
import store

STATE_FILE = "state.json"
# Pico 2 W: alle frei nutzbaren GPIOs (23-25 und 29 belegt das WLAN-Modul)
DEFAULT_PINS = list(range(23)) + [26, 27, 28]


def default_defs():
    return [{"pin": p, "name": "Relais %d" % (i + 1)} for i, p in enumerate(DEFAULT_PINS)]


class Relays:
    def __init__(self, cfg):
        if not cfg.get("relays"):
            cfg["relays"] = default_defs()
        self.cfg = cfg
        self.defs = {}
        self.order = []
        self.on = {}
        self.off_at = {}
        self.pins = {}
        self.dirty = False
        saved = store.load(STATE_FILE, {})
        for d in cfg["relays"]:
            p = int(d["pin"])
            if p in self.defs:
                continue
            self.defs[p] = d
            self.order.append(p)
            st = saved.get(str(p), [0, 0])
            self.on[p] = bool(st[0])
            self.off_at[p] = int(st[1]) if self.on[p] else 0
            # Pegel direkt beim Anlegen setzen -> kein Kurz-Klacken beim Start
            self.pins[p] = Pin(p, Pin.OUT, value=self._level(p, self.on[p]))

    def _level(self, p, on):
        active_low = self.defs[p].get("active_low", self.cfg.get("active_low", True))
        return (0 if on else 1) if active_low else (1 if on else 0)

    def exists(self, p):
        return p in self.defs

    def set_active_low(self, v):
        """Ansteuerung für alle Relais umstellen; logischer Zustand bleibt, Pegel werden neu gesetzt."""
        self.cfg["active_low"] = bool(v)
        for p in self.order:
            self.defs[p].pop("active_low", None)
            self.pins[p].value(self._level(p, self.on[p]))

    def set(self, p, on, minutes=None, now=0):
        if p not in self.defs:
            return False
        on = bool(on)
        self.pins[p].value(self._level(p, on))
        self.on[p] = on
        if on:
            if minutes is None:
                minutes = self.defs[p].get("auto_off", 0)
            self.off_at[p] = now + int(minutes) * 60 if minutes else 0
        else:
            self.off_at[p] = 0
        self.dirty = True
        return True

    def toggle(self, p, now=0):
        return self.set(p, not self.on.get(p, False), now=now)

    def all_off(self):
        for p in self.order:
            if self.on[p]:
                self.set(p, False)

    def tick(self, now):
        for p in self.order:
            t = self.off_at[p]
            if t and now >= t:
                self.set(p, False)

    def save_if_dirty(self):
        if self.dirty:
            self.dirty = False
            store.save(STATE_FILE, {str(p): [int(self.on[p]), self.off_at[p]] for p in self.order})

    def remaining(self, p, now):
        t = self.off_at[p]
        return max(0, t - now) if t else 0

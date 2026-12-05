# Zeitpläne: feste Uhrzeit oder Sonnenauf-/-untergang +/- Versatz, pro Wochentag
import clock
import store
import sun

RULES_FILE = "schedules.json"
MAX_RULES = 64
TRIGGERS = ("time", "sunrise", "sunset")
ACTIONS = ("on", "off", "toggle")


def _parse_hhmm(s):
    h, m = str(s).split(":")
    h, m = int(h), int(m)
    if not (0 <= h < 24 and 0 <= m < 60):
        raise ValueError("Ungültige Uhrzeit")
    return h * 60 + m


def clean_rule(r, relays):
    """Prüft eine Regel aus dem Web und gibt eine bereinigte Kopie zurück."""
    trig = r.get("trigger", "time")
    act = r.get("action", "on")
    if trig not in TRIGGERS or act not in ACTIONS:
        raise ValueError("Auslöser/Aktion")
    ids = []
    for x in r.get("relays", []):
        x = int(x)
        if relays.exists(x) and x not in ids:
            ids.append(x)
    if not ids:
        raise ValueError("Kein Relais gewählt")
    days = sorted(set(int(d) for d in r.get("days", []) if 0 <= int(d) <= 6))
    if not days:
        raise ValueError("Kein Wochentag gewählt")
    out = {
        "name": str(r.get("name", ""))[:40],
        "enabled": bool(r.get("enabled", True)),
        "trigger": trig,
        "action": act,
        "relays": ids,
        "days": days,
        "duration": max(0, min(1440, int(r.get("duration", 0) or 0))),
    }
    if trig == "time":
        m = _parse_hhmm(r.get("time", ""))
        out["time"] = "%02d:%02d" % (m // 60, m % 60)
    else:
        out["offset"] = max(-720, min(720, int(r.get("offset", 0) or 0)))
    return out


class Scheduler:
    def __init__(self, cfg, relays):
        self.cfg = cfg
        self.relays = relays
        self.rules = store.load(RULES_FILE, [])
        self.last = None
        self._sun_key = None
        self._sun = (None, None)

    def set_rules(self, rules):
        self.rules = [clean_rule(r, self.relays) for r in rules[:MAX_RULES]]
        store.save(RULES_FILE, self.rules)

    def sun_utc(self, y, m, d):
        key = (y, m, d, self.cfg.get("lat"), self.cfg.get("lon"))
        if key != self._sun_key:
            self._sun_key = key
            self._sun = sun.times_utc(y, m, d, self.cfg.get("lat", 47.37), self.cfg.get("lon", 8.54))
        return self._sun

    def sun_local(self, lt):
        rise, set_ = self.sun_utc(lt[0], lt[1], lt[2])
        off = lt[7]
        return (None if rise is None else (rise + off) % 1440,
                None if set_ is None else (set_ + off) % 1440)

    def rule_minute(self, r, lt):
        if r["trigger"] == "time":
            return _parse_hhmm(r["time"])
        rise, set_ = self.sun_local(lt)
        base = rise if r["trigger"] == "sunrise" else set_
        if base is None:
            return None
        return (base + r.get("offset", 0)) % 1440

    def tick(self):
        if not clock.synced:
            return
        cur = clock.now() // 60
        # nach Zeitsprung (NTP) oder langer Pause nicht alles nachholen
        if self.last is None or cur < self.last or cur - self.last > 10:
            self.last = cur - 1
        while self.last < cur:
            self.last += 1
            self._run_minute(self.last * 60)

    def _run_minute(self, epoch):
        lt = clock.local(self.cfg, epoch)
        minute = lt[3] * 60 + lt[4]
        for r in self.rules:
            if not r.get("enabled", True) or lt[6] not in r["days"]:
                continue
            if self.rule_minute(r, lt) != minute:
                continue
            print("Zeitplan:", r.get("name") or r["trigger"], r["action"], r["relays"])
            for p in r["relays"]:
                if r["action"] == "toggle":
                    self.relays.toggle(p, now=epoch)
                else:
                    on = r["action"] == "on"
                    self.relays.set(p, on, minutes=(r.get("duration") or None) if on else None, now=epoch)

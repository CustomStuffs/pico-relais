# PC-Tests für Uhr, Sonne, Zeitpläne und Relais-Wiederherstellung
import calendar, os, sys, tempfile
sys.path[:0] = [os.path.dirname(__file__) + "/fakes", os.path.dirname(__file__) + "/../firmware"]
os.chdir(tempfile.mkdtemp())
import clock, sun
from machine import Pin
from relays import Relays
from scheduler import Scheduler

def utc(*a): return calendar.timegm(a + (0,) * (6 - len(a)))
cfg = {"utc_offset_min": 60, "eu_dst": True}

# Sommerzeit 2026: 29.3. 01:00 UTC bis 25.10. 01:00 UTC
assert clock.offset_min(cfg, utc(2026, 3, 29, 0, 59)) == 60
assert clock.offset_min(cfg, utc(2026, 3, 29, 1, 0)) == 120
assert clock.offset_min(cfg, utc(2026, 10, 25, 0, 59)) == 120
assert clock.offset_min(cfg, utc(2026, 10, 25, 1, 0)) == 60
assert clock.weekday(2026, 12, 5) == 5  # Samstag
for y in range(2024, 2040):  # gegen Python-Kalender prüfen
    for m in (3, 10):
        d = max(w[6] for w in calendar.monthcalendar(y, m))
        assert clock._last_sunday(y, m) == d, (y, m)

# Sonne Zürich, Sommersonnenwende ~05:30 / 21:26 MESZ
r, s = sun.times_utc(2026, 6, 21, 47.37, 8.54)
print("Zürich 21.6.:", clock.hhmm(r + 120), clock.hhmm(s + 120))
assert abs(r + 120 - (5 * 60 + 30)) <= 3 and abs(s + 120 - (21 * 60 + 26)) <= 3

# Zeitplan + Relais
cfg2 = dict(cfg, relays=[{"pin": 0}, {"pin": 1, "active_low": False}])
rel = Relays(cfg2)
assert Pin.log == {0: 1, 1: 0}  # beide aus, Pegel korrekt
sch = Scheduler(cfg2, rel)
sch.set_rules([
    {"trigger": "time", "time": "06:30", "action": "on", "duration": 5, "relays": [0], "days": [0, 1, 2, 3, 4]},
    {"trigger": "sunset", "offset": 10, "action": "on", "relays": [1], "days": list(range(7))},
])
clock.synced = True
t0 = utc(2026, 12, 7, 5, 28)  # Montag 06:28 MEZ
clock.now = lambda: T
for T in range(t0, t0 + 3 * 60, 30):
    sch.tick(); rel.tick(T)
assert rel.on[0] and Pin.log[0] == 0, "06:30 nicht ausgelöst"
T = t0 + 2 * 60 + 5 * 60; rel.tick(T)
assert not rel.on[0], "Dauer 5 min nicht abgelaufen"
# Samstag: Werktagsregel darf nicht laufen
sch.last = None
for T in range(utc(2026, 12, 5, 5, 29), utc(2026, 12, 5, 5, 32), 20):
    sch.tick()
assert not rel.on[0]
# Sonnenuntergang + 10 min (Montag 7.12.)
r, s = sun.times_utc(2026, 12, 7, 47.37, 8.54)
sch.last = None
T = utc(2026, 12, 7) + (s + 9) * 60; sch.tick(); assert not rel.on[1]
T += 60; sch.tick(); assert rel.on[1] and Pin.log[1] == 1
# Lücke von 3 Minuten wird nachgeholt
rel.set(1, False); sch.last = None
T = utc(2026, 12, 7) + (s + 8) * 60; sch.tick()
T += 4 * 60; sch.tick(); assert rel.on[1], "verpasste Minute nicht nachgeholt"

# Neustart: Zustand wiederherstellen
rel.save_if_dirty(); Pin.log.clear()
rel2 = Relays(dict(cfg2))
assert rel2.on[1] and not rel2.on[0] and Pin.log == {0: 1, 1: 1}
# Ansteuerung umstellen: logischer Zustand bleibt, Pegel kippen
rel2.set_active_low(False)
assert rel2.on[1] and Pin.log == {0: 0, 1: 1} and rel2.cfg["active_low"] is False
print("alle Tests ok")

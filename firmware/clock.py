# Uhrzeit: NTP-Sync und Schweizer Ortszeit (MEZ/MESZ nach EU-Regel)
import time

synced = False


def sync(host=None):
    """Stellt die RTC per NTP auf UTC. Gibt True bei Erfolg zurück."""
    global synced
    try:
        import ntptime
        if host:
            ntptime.host = host
        ntptime.settime()
        synced = True
    except Exception as e:
        print("NTP fehlgeschlagen:", e)
    return synced


def now():
    return int(time.time())


def weekday(y, m, d):
    """0 = Montag ... 6 = Sonntag"""
    t = (0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4)
    if m < 3:
        y -= 1
    w = (y + y // 4 - y // 100 + y // 400 + t[m - 1] + d) % 7  # 0 = Sonntag
    return (w + 6) % 7


def _last_sunday(y, m):
    return 31 - ((weekday(y, m, 31) + 1) % 7)


def eu_dst(y, m, d, h):
    """Sommerzeit aktiv? Datum/Stunde in UTC. Wechsel jeweils 01:00 UTC."""
    if m < 3 or m > 10:
        return False
    if 3 < m < 10:
        return True
    ls = _last_sunday(y, m)
    if m == 3:
        return d > ls or (d == ls and h >= 1)
    return d < ls or (d == ls and h < 1)


def offset_min(cfg, epoch=None):
    """Offset Ortszeit - UTC in Minuten."""
    if epoch is None:
        epoch = now()
    off = cfg.get("utc_offset_min", 60)
    if cfg.get("eu_dst", True):
        t = time.gmtime(epoch)
        if eu_dst(t[0], t[1], t[2], t[3]):
            off += 60
    return off


def local(cfg, epoch=None):
    """(jahr, monat, tag, std, min, sek, wochentag 0=Mo, offset_min)"""
    if epoch is None:
        epoch = now()
    off = offset_min(cfg, epoch)
    t = time.gmtime(epoch + off * 60)
    return (t[0], t[1], t[2], t[3], t[4], t[5], t[6], off)


def hhmm(minutes):
    if minutes is None:
        return None
    minutes %= 1440
    return "%02d:%02d" % (minutes // 60, minutes % 60)

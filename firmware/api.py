# Gemeinsame API für HTTP (WLAN) und Bluetooth: Auth, Relais, Zeitpläne, Einstellungen, WLAN
import binascii
import hashlib
import os

import clock

PW_ROUNDS = 2000


def hexs(b):
    return binascii.hexlify(b).decode()


def sha_hex(s):
    return hexs(hashlib.sha256(s.encode()).digest())


def pw_hash(pw, salt):
    # Gleiches Verfahren rechnet die Web-App mit WebCrypto nach (Challenge-Login)
    h = hashlib.sha256(salt + pw.encode()).digest()
    for _ in range(PW_ROUNDS):
        h = hashlib.sha256(h + salt).digest()
    return hexs(h)


def same(a, b):
    if len(a) != len(b):
        return False
    r = 0
    for x, y in zip(a, b):
        r |= ord(x) ^ ord(y)
    return r == 0


class ApiError(Exception):
    def __init__(self, code, msg):
        self.code = code
        self.msg = msg


class Api:
    def __init__(self, cfg, relays, sched, save_cfg, wifi):
        self.cfg = cfg
        self.relays = relays
        self.sched = sched
        self.save_cfg = save_cfg
        self.wifi = wifi
        self.fails = 0
        self.lock_until = 0
        if cfg.get("admin_password"):  # Klartext aus Datei übernehmen und hashen
            self.set_password(cfg.pop("admin_password"))

    # ---------- Auth ----------
    def setup_needed(self):
        return not self.cfg.get("auth")

    def set_password(self, pw):
        if len(pw) < 6:
            raise ApiError(400, "Passwort: mindestens 6 Zeichen")
        salt = os.urandom(16)
        self.cfg["auth"] = {"salt": hexs(salt), "hash": pw_hash(pw, salt)}
        self.save_cfg()

    def _throttle(self):
        now = clock.now()
        if now < self.lock_until:
            raise ApiError(429, "Zu viele Versuche, bitte %d s warten" % (self.lock_until - now))

    def _fail(self):
        self.fails += 1
        if self.fails >= 5:
            self.lock_until = clock.now() + min(600, 30 * (self.fails - 4))
        raise ApiError(403, "Falsches Passwort")

    def _login_plain(self, pw):
        a = self.cfg["auth"]
        if not same(pw_hash(pw, binascii.unhexlify(a["salt"])), a["hash"]):
            self._fail()

    def _login_proof(self, proof, nonce):
        # proof = sha256(hex(hash) + nonce): Passwort geht nie im Klartext über Bluetooth
        if not nonce or not same(str(proof), sha_hex(self.cfg["auth"]["hash"] + nonce)):
            self._fail()

    # ---------- Einstieg ----------
    def handle(self, method, path, data, sess):
        """sess: dict pro Verbindung, {"auth": bool, "nonce": str}. Gibt (code, obj) zurück."""
        try:
            return 200, self._route(method, path, data or {}, sess)
        except ApiError as e:
            return e.code, {"error": e.msg}
        except (ValueError, TypeError, KeyError) as e:
            return 400, {"error": str(e) or "ungültige Eingabe"}

    def _route(self, m, p, d, sess):
        if p == "/api/info":
            return {"setup": self.setup_needed(), "auth": bool(sess.get("auth")),
                    "name": self.cfg.get("hostname", "relais")}
        if p == "/api/setup" and m == "POST":
            if not self.setup_needed():
                raise ApiError(403, "Passwort ist schon gesetzt")
            self.set_password(str(d.get("password", "")))
            sess["auth"] = True
            return {"ok": True}
        if self.setup_needed():
            raise ApiError(428, "Zuerst Passwort festlegen")
        if p == "/api/challenge":
            sess["nonce"] = hexs(os.urandom(16))
            return {"salt": self.cfg["auth"]["salt"], "rounds": PW_ROUNDS, "nonce": sess["nonce"]}
        if p == "/api/login" and m == "POST":
            self._throttle()
            if "proof" in d:
                nonce = sess.pop("nonce", None)
                self._login_proof(d["proof"], nonce)
            else:
                self._login_plain(str(d.get("password", "")))
            self.fails = 0
            sess["auth"] = True
            return {"ok": True}
        if not sess.get("auth"):
            raise ApiError(401, "nicht angemeldet")
        return self._private(m, p, d)

    # ---------- geschützte Funktionen ----------
    def state(self):
        now = clock.now()
        out = {"synced": clock.synced, "relays": [], "wifi": self.wifi.status() if self.wifi else None}
        if clock.synced:
            lt = clock.local(self.cfg, now)
            rise, set_ = self.sched.sun_local(lt)
            out["time"] = "%02d:%02d" % (lt[3], lt[4])
            out["sun"] = {"rise": clock.hhmm(rise), "set": clock.hhmm(set_)}
        for p in self.relays.order:
            d = self.relays.defs[p]
            out["relays"].append({"id": p, "name": d.get("name", "GP%d" % p), "hidden": bool(d.get("hidden")),
                                  "on": self.relays.on[p], "remaining": self.relays.remaining(p, now)})
        return out

    def _private(self, m, p, d):
        now = clock.now()
        if p == "/api/state":
            return self.state()

        if p == "/api/relay" and m == "POST":
            pin = int(d["id"])
            if not self.relays.exists(pin):
                raise ApiError(404, "Relais unbekannt")
            on = d.get("on", "toggle")
            if on == "toggle":
                on = not self.relays.on[pin]
            minutes = d.get("minutes")
            if minutes is not None:
                minutes = max(0, min(1440, int(minutes)))
            self.relays.set(pin, on, minutes=minutes, now=now)
            return self.state()

        if p == "/api/all-off" and m == "POST":
            self.relays.all_off()
            return self.state()

        if p == "/api/schedules":
            if m == "POST":
                rules = d.get("rules")
                if not isinstance(rules, list):
                    raise ValueError("rules fehlt")
                self.sched.set_rules(rules)
            return {"rules": self.sched.rules}

        if p == "/api/config":
            if m == "POST":
                self._update_config(d)
            return {
                "relays": [{"id": q, "name": self.relays.defs[q].get("name", ""),
                            "hidden": bool(self.relays.defs[q].get("hidden")),
                            "auto_off": int(self.relays.defs[q].get("auto_off", 0))} for q in self.relays.order],
                "lat": self.cfg.get("lat", 47.37),
                "lon": self.cfg.get("lon", 8.54),
                "active_low": bool(self.cfg.get("active_low", True)),
            }

        if p == "/api/password" and m == "POST":
            self._throttle()
            self._login_plain(str(d.get("old", "")))
            self.set_password(str(d.get("new", "")))
            return {"ok": True}

        if p == "/api/wifi":
            if not self.wifi:
                raise ApiError(501, "kein WLAN-Modul")
            if m == "POST":
                ssid = str(d.get("ssid", "")).strip()
                if len(ssid) > 32:
                    raise ValueError("SSID zu lang")
                self.wifi.configure(ssid, str(d.get("password", "")))
            return self.wifi.status()

        if p == "/api/wifi-scan":
            if not self.wifi:
                raise ApiError(501, "kein WLAN-Modul")
            return {"networks": self.wifi.scan()}
        raise ApiError(404, "nicht gefunden")

    def _update_config(self, data):
        for r in data.get("relays", []):
            p = int(r["id"])
            if not self.relays.exists(p):
                continue
            d = self.relays.defs[p]
            if "name" in r:
                d["name"] = str(r["name"])[:30] or "GP%d" % p
            if "hidden" in r:
                d["hidden"] = bool(r["hidden"])
            if "auto_off" in r:
                d["auto_off"] = max(0, min(1440, int(r["auto_off"] or 0)))
        if "active_low" in data:
            self.relays.set_active_low(data["active_low"])
        if "lat" in data:
            lat = float(data["lat"])
            if not -90 <= lat <= 90:
                raise ValueError("Breitengrad ungültig")
            self.cfg["lat"] = lat
        if "lon" in data:
            lon = float(data["lon"])
            if not -180 <= lon <= 180:
                raise ValueError("Längengrad ungültig")
            self.cfg["lon"] = lon
        self.save_cfg()

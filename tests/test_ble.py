# Test der Bluetooth-Schicht mit simulierter Gegenstelle (wie die Web-App)
import asyncio, hashlib, json, os, sys, tempfile
sys.path[:0] = [os.path.dirname(__file__) + "/fakes", os.path.dirname(__file__) + "/../firmware"]
os.chdir(tempfile.mkdtemp())

class TSF:  # Ersatz für asyncio.ThreadSafeFlag
    def __init__(self): self.e = asyncio.Event()
    def set(self): self.e.set()
    async def wait(self): await self.e.wait(); self.e.clear()
asyncio.ThreadSafeFlag = TSF

import bluetooth, clock, store
from relays import Relays
from scheduler import Scheduler
from wifi import Wifi
from api import Api, pw_hash
from ble import Ble

cfg = {}
save = lambda: store.save("config.json", cfg)
rel = Relays(cfg); sch = Scheduler(cfg, rel)
api = Api(cfg, rel, sch, save, Wifi(cfg, save))

async def main():
    b = Ble(api); hw = bluetooth.BLE.inst
    assert b.name == "Relais-AB12", b.name
    asyncio.create_task(b.run())
    def connect(c, mtu):
        hw.h(1, (c, 0, b"")); hw.h(21, (c, mtu))
    async def req(c, m, p, d=None, chunk=20):
        raw = json.dumps({"i": 7, "m": m, "p": p, "d": d}).encode() + b"\n"
        hw.sent.clear()
        for o in range(0, len(raw), chunk):
            hw.rx = raw[o:o + chunk]; hw.h(3, (c, 1))
        for _ in range(200):
            await asyncio.sleep(0.005)
            data = b"".join(x[1] for x in hw.sent if x[0] == c)
            if data.endswith(b"\n"):
                r = json.loads(data); assert r["i"] == 7; return r["s"], r["d"]
        raise AssertionError("keine Antwort")

    connect(1, 23)
    assert (await req(1, "GET", "/api/info"))[1]["setup"] is True
    assert (await req(1, "GET", "/api/state"))[0] == 428
    assert (await req(1, "POST", "/api/setup", {"password": "kurz"}))[0] == 400
    assert (await req(1, "POST", "/api/setup", {"password": "geheim123"}))[0] == 200
    s, st = await req(1, "GET", "/api/state")
    assert s == 200 and len(st["relays"]) == 26
    print("MTU 23: State", len(json.dumps(st)), "Bytes in", len(hw.sent), "Paketen")

    # zweites Gerät: Challenge-Login wie die Web-App
    connect(2, 247)
    assert (await req(2, "GET", "/api/state"))[0] == 401
    _, ch = await req(2, "GET", "/api/challenge")
    h = pw_hash("geheim123", bytes.fromhex(ch["salt"]))
    proof = hashlib.sha256((h + ch["nonce"]).encode()).hexdigest()
    assert (await req(2, "POST", "/api/login", {"proof": "0" * 64}))[0] == 403  # Nonce danach verbraucht
    assert (await req(2, "POST", "/api/login", {"proof": proof}))[0] == 403, "Nonce wiederverwendbar!"
    _, ch = await req(2, "GET", "/api/challenge")
    proof = hashlib.sha256((h + ch["nonce"]).encode()).hexdigest()
    assert (await req(2, "POST", "/api/login", {"proof": proof}, chunk=180))[0] == 200
    s, st = await req(2, "POST", "/api/relay", {"id": 3, "on": True})
    assert s == 200 and [r for r in st["relays"] if r["on"]][0]["id"] == 3
    s, w = await req(2, "GET", "/api/wifi-scan")
    assert [n["ssid"] for n in w["networks"]] == ["Heim", "Gast"], w
    s, w = await req(2, "POST", "/api/wifi", {"ssid": "Heim", "password": "wlanpw"})
    assert s == 200 and cfg["wifi_ssid"] == "Heim" and "password" not in json.dumps(w)
    assert json.load(open("config.json"))["wifi_password"] == "wlanpw"
    # Trennen -> Sitzung weg
    hw.h(2, (2, 0, b"")); connect(2, 247)
    assert (await req(2, "GET", "/api/state"))[0] == 401
    print("BLE-Tests ok")

asyncio.run(main())

# Pico-Relais: bis zu 26 Relais per Bluetooth-Web-App oder WLAN-Webseite schalten und planen
import asyncio
import gc
import os

import machine

import clock
import store
from relays import Relays
from scheduler import Scheduler

CFG_FILE = "config.json"

cfg = store.load(CFG_FILE, {})

# Relais sofort in den gespeicherten Zustand bringen, noch vor Funk/WLAN
relays = Relays(cfg)
sched = Scheduler(cfg, relays)

try:
    led = machine.Pin("LED", machine.Pin.OUT)
except Exception:
    led = None


def save_cfg():
    store.save(CFG_FILE, cfg)


async def main():
    # Datei "nowdt" (legt tools/deploy.sh an) verhindert den Watchdog beim Hochladen
    try:
        os.stat("nowdt")
        use_wdt = False
    except OSError:
        use_wdt = cfg.get("watchdog", True)
    wdt = machine.WDT(timeout=8000) if use_wdt else None

    from api import Api
    from web import Web
    from wifi import Wifi

    wifi = Wifi(cfg, save_cfg, led)
    api = Api(cfg, relays, sched, save_cfg, wifi)
    asyncio.create_task(wifi.run())
    await Web(api).start(cfg.get("port", 80))
    try:
        from ble import Ble
        asyncio.create_task(Ble(api, cfg.get("ble_name")).run())
    except Exception as e:
        print("Bluetooth nicht verfügbar:", e)

    while True:
        try:
            if clock.synced:
                relays.tick(clock.now())
            sched.tick()
            relays.save_if_dirty()
        except Exception as e:
            print("Fehler in Hauptschleife:", e)
        if wdt:
            wdt.feed()
        gc.collect()
        await asyncio.sleep(1)


asyncio.run(main())

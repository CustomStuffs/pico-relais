# WLAN: verbinden, automatisch neu verbinden, Netzwerke suchen, NTP stellen
import asyncio
import time

import network

import clock


class Wifi:
    def __init__(self, cfg, save_cfg, led=None):
        self.cfg = cfg
        self.save_cfg = save_cfg
        self.led = led
        self.state = "aus"
        self.reconnect = False
        try:
            import rp2
            rp2.country(cfg.get("country", "CH"))
        except Exception:
            pass
        try:
            network.hostname(cfg.get("hostname", "relais"))
        except Exception:
            pass
        self.wlan = network.WLAN(network.STA_IF)
        self.wlan.active(True)
        pm = getattr(network.WLAN, "PM_NONE", None)
        if pm is not None:
            try:
                self.wlan.config(pm=pm)  # Stromsparen aus -> schnellere Antworten
            except Exception:
                pass

    def _led(self, v):
        if self.led:
            self.led.value(v)

    def status(self):
        ok = self.wlan.isconnected()
        out = {"ssid": self.cfg.get("wifi_ssid", ""), "connected": ok, "state": self.state,
               "hostname": self.cfg.get("hostname", "relais")}
        if ok:
            out["ip"] = self.wlan.ifconfig()[0]
            try:
                out["rssi"] = self.wlan.status("rssi")
            except Exception:
                pass
        return out

    def scan(self):
        nets = {}
        for n in self.wlan.scan():
            try:
                ssid = n[0].decode()
            except Exception:
                continue
            if ssid and (ssid not in nets or nets[ssid]["rssi"] < n[3]):
                nets[ssid] = {"ssid": ssid, "rssi": n[3], "secure": n[4] != 0}
        return sorted(nets.values(), key=lambda x: -x["rssi"])[:20]

    def configure(self, ssid, password):
        self.cfg["wifi_ssid"] = ssid
        self.cfg["wifi_password"] = password
        self.save_cfg()
        self.reconnect = True
        self.state = "verbinde" if ssid else "aus"

    async def run(self):
        last_ntp = None
        while True:
            ssid = self.cfg.get("wifi_ssid")
            if self.reconnect:
                self.reconnect = False
                try:
                    self.wlan.disconnect()
                except Exception:
                    pass
            if not ssid:
                self.state = "aus"
                self._led(0)
                await asyncio.sleep(1)
                continue
            if not self.wlan.isconnected():
                self.state = "verbinde"
                print("Verbinde mit WLAN", ssid)
                try:
                    if self.cfg.get("static_ip"):
                        self.wlan.ifconfig(tuple(self.cfg["static_ip"]))
                    self.wlan.connect(ssid, self.cfg.get("wifi_password", ""))
                except Exception as e:
                    print("WLAN-Fehler:", e)
                for i in range(40):
                    if self.wlan.isconnected() or self.reconnect:
                        break
                    self._led(i % 2)
                    await asyncio.sleep(0.5)
                if self.reconnect:
                    continue
                if not self.wlan.isconnected():
                    self.state = "fehler"
                    print("WLAN-Verbindung fehlgeschlagen")
                    self._led(0)
                    try:
                        self.wlan.disconnect()
                    except Exception:
                        pass
                    for _ in range(20):  # 10 s warten, Abbruch bei neuen Zugangsdaten
                        if self.reconnect:
                            break
                        await asyncio.sleep(0.5)
                    continue
                self.state = "verbunden"
                print("WLAN verbunden, IP:", self.wlan.ifconfig()[0])
                self._led(1)
            self.state = "verbunden"
            # NTP: bis zum ersten Erfolg alle 30 s, danach alle 6 h
            now = time.time()
            if last_ntp is None or now < last_ntp or now - last_ntp >= (6 * 3600 if clock.synced else 30):
                if clock.sync(self.cfg.get("ntp_host")):
                    print("Zeit gestellt: %04d-%02d-%02d %02d:%02d" % clock.local(self.cfg)[:5])
                last_ntp = time.time()
            for _ in range(10):
                if self.reconnect:
                    break
                await asyncio.sleep(0.5)

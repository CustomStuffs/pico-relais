# Bluetooth LE: GATT-Dienst für die Web-App (Web Bluetooth)
# Protokoll: JSON-Zeilen (mit "\n" abgeschlossen), in Stücken übertragen.
#   App -> Pico (RX, write):  {"i": 1, "m": "GET"|"POST", "p": "/api/state", "d": {...}}
#   Pico -> App (TX, notify): {"i": 1, "s": 200, "d": {...}}
import asyncio
import json
import struct

import bluetooth
from micropython import const

_IRQ_CENTRAL_CONNECT = const(1)
_IRQ_CENTRAL_DISCONNECT = const(2)
_IRQ_GATTS_WRITE = const(3)
_IRQ_MTU_EXCHANGED = const(21)

_F_READ = const(0x0002)
_F_WRITE_NR = const(0x0004)
_F_WRITE = const(0x0008)
_F_NOTIFY = const(0x0010)

SVC_UUID = bluetooth.UUID("8c1d0001-5a4e-4b8e-9d6b-7f2a3c4e5d60")
RX_UUID = bluetooth.UUID("8c1d0002-5a4e-4b8e-9d6b-7f2a3c4e5d60")
TX_UUID = bluetooth.UUID("8c1d0003-5a4e-4b8e-9d6b-7f2a3c4e5d60")

MAX_LINE = 8192
MAX_CONNS = 3


def _ad(t, v):
    return struct.pack("BB", len(v) + 1, t) + v


class Ble:
    def __init__(self, api, name=None):
        self.api = api
        self.ble = bluetooth.BLE()
        self.ble.active(True)
        mac = self.ble.config("mac")[1]
        self.name = name or "Relais-%02X%02X" % (mac[-2], mac[-1])
        try:
            self.ble.config(gap_name=self.name, mtu=247)
        except Exception:
            pass
        self.ble.irq(self._irq)
        ((self.h_rx, self.h_tx),) = self.ble.gatts_register_services((
            (SVC_UUID, ((RX_UUID, _F_WRITE | _F_WRITE_NR), (TX_UUID, _F_NOTIFY | _F_READ))),
        ))
        self.ble.gatts_set_buffer(self.h_rx, 512)
        self.conns = {}   # conn_handle -> {"mtu", "buf", "sess"}
        self.queue = []   # (conn_handle, bytes)
        self.flag = asyncio.ThreadSafeFlag()
        self._advertise()
        print("Bluetooth bereit als", self.name)

    def _advertise(self):
        adv = _ad(0x01, b"\x06") + _ad(0x09, self.name.encode())
        resp = _ad(0x07, bytes(SVC_UUID))
        try:
            self.ble.gap_advertise(250000, adv_data=adv, resp_data=resp, connectable=True)
        except OSError as e:
            print("BLE-Advertising:", e)

    def _irq(self, event, data):
        if event == _IRQ_CENTRAL_CONNECT:
            conn = data[0]
            self.conns[conn] = {"mtu": 23, "buf": b"", "sess": {"auth": False}}
            if len(self.conns) < MAX_CONNS:
                self._advertise()  # weitere Geräte dürfen sich verbinden
        elif event == _IRQ_CENTRAL_DISCONNECT:
            self.conns.pop(data[0], None)
            self._advertise()
        elif event == _IRQ_MTU_EXCHANGED:
            c = self.conns.get(data[0])
            if c:
                c["mtu"] = data[1]
        elif event == _IRQ_GATTS_WRITE:
            conn, h = data[0], data[1]
            c = self.conns.get(conn)
            if c is None or h != self.h_rx:
                return
            buf = c["buf"] + self.ble.gatts_read(self.h_rx)
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if line:
                    self.queue.append((conn, line))
            c["buf"] = buf if len(buf) <= MAX_LINE else b""
            self.flag.set()

    async def run(self):
        while True:
            await self.flag.wait()
            while self.queue:
                conn, line = self.queue.pop(0)
                c = self.conns.get(conn)
                if c is None:
                    continue
                rid = None
                try:
                    msg = json.loads(line.decode())
                    rid = msg.get("i")
                    code, obj = self.api.handle(msg.get("m", "GET"), msg.get("p", ""), msg.get("d"), c["sess"])
                except Exception as e:
                    code, obj = 400, {"error": "ungültige Anfrage: %s" % e}
                await self._send(conn, json.dumps({"i": rid, "s": code, "d": obj}).encode() + b"\n")

    async def _send(self, conn, data):
        c = self.conns.get(conn)
        if c is None:
            return
        size = max(20, c["mtu"] - 3)
        for i in range(0, len(data), size):
            chunk = data[i:i + size]
            for _ in range(50):
                if conn not in self.conns:
                    return
                try:
                    self.ble.gatts_notify(conn, self.h_tx, chunk)
                    break
                except OSError:
                    await asyncio.sleep(0.02)  # Sendepuffer voll, kurz warten
            await asyncio.sleep(0)

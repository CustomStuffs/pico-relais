# HTTP-Server im WLAN: liefert die Web-App aus und reicht /api/* an api.Api weiter
import asyncio
import gc
import json
import os

import clock
import store
from api import hexs, sha_hex

SESS_FILE = "sessions.json"
SESSION_SECS = 30 * 24 * 3600
MAX_SESSIONS = 10
MAX_BODY = 16384
WWW = "www/"
STATUS = {200: "OK", 400: "Bad Request", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found",
          413: "Payload Too Large", 415: "Unsupported Media Type", 428: "Precondition Required",
          429: "Too Many Requests", 501: "Not Implemented"}


class Web:
    def __init__(self, api):
        self.api = api
        self.sessions = store.load(SESS_FILE, {})

    # ---------- Sessions ----------
    def _cookie(self, headers):
        for part in headers.get("cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "sid" and v:
                return v
        return None

    def _valid(self, tok):
        exp = self.sessions.get(sha_hex(tok)) if tok else None
        return bool(exp and exp > clock.now())

    def _new_session(self):
        tok = hexs(os.urandom(24))
        now = clock.now()
        s = {k: v for k, v in self.sessions.items() if v > now}
        while len(s) >= MAX_SESSIONS:
            del s[min(s, key=lambda k: s[k])]
        s[sha_hex(tok)] = now + SESSION_SECS
        self.sessions = s
        store.save(SESS_FILE, s)
        return tok

    # ---------- Server ----------
    async def start(self, port):
        await asyncio.start_server(self._handle, "0.0.0.0", port, backlog=4)
        print("Webserver auf Port", port)

    async def _handle(self, reader, writer):
        try:
            await asyncio.wait_for(self._serve(reader, writer), 15)
        except Exception as e:
            print("HTTP-Fehler:", e)
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass
        gc.collect()

    async def _serve(self, reader, writer):
        line = await reader.readline()
        try:
            method, path, _ = line.decode().split(" ", 2)
        except ValueError:
            return
        headers = {}
        while True:
            h = await reader.readline()
            if not h or h == b"\r\n":
                break
            k, _, v = h.decode().partition(":")
            headers[k.strip().lower()] = v.strip()
        path = path.split("?", 1)[0]
        n = int(headers.get("content-length", 0) or 0)
        if n > MAX_BODY:
            return await self._send(writer, 413, {"error": "zu gross"})
        body = b""
        while len(body) < n:
            chunk = await reader.read(n - len(body))
            if not chunk:
                break
            body += chunk

        if method == "GET" and path in ("/", "/index.html"):
            return await self._file(writer, WWW + "index.html", "text/html; charset=utf-8")
        if not path.startswith("/api/"):
            return await self._send(writer, 404, {"error": "nicht gefunden"})

        data = {}
        if method == "POST":
            # nur JSON -> fremde Webseiten können keine Formulare an den Pico schicken
            if "application/json" not in headers.get("content-type", ""):
                return await self._send(writer, 415, {"error": "JSON erwartet"})
            try:
                data = json.loads(body.decode() or "{}")
            except ValueError:
                return await self._send(writer, 400, {"error": "ungültiges JSON"})

        tok = self._cookie(headers)
        sess = {"auth": self._valid(tok)}
        if path == "/api/logout":
            if tok:
                self.sessions.pop(sha_hex(tok), None)
                store.save(SESS_FILE, self.sessions)
            return await self._send(writer, 200, {"ok": True},
                                    "Set-Cookie: sid=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict\r\n")
        was = sess["auth"]
        code, obj = self.api.handle(method, path, data, sess)
        extra = ""
        if sess["auth"] and not was:  # gerade angemeldet / eingerichtet
            extra = "Set-Cookie: sid=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Strict\r\n" % (
                self._new_session(), SESSION_SECS)
        if code == 403 and path == "/api/login":
            await asyncio.sleep(1)  # bremst Durchprobieren
        await self._send(writer, code, obj, extra)

    async def _send(self, writer, code, obj, extra=""):
        body = json.dumps(obj).encode()
        writer.write(("HTTP/1.1 %d %s\r\nContent-Type: application/json\r\nContent-Length: %d\r\n"
                      "Cache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n"
                      "Connection: close\r\n%s\r\n" % (code, STATUS.get(code, ""), len(body), extra)).encode())
        writer.write(body)
        await writer.drain()

    async def _file(self, writer, fn, ctype):
        try:
            size = os.stat(fn)[6]
        except OSError:
            return await self._send(writer, 404, {"error": "Datei fehlt: " + fn})
        writer.write(("HTTP/1.1 200 OK\r\nContent-Type: %s\r\nContent-Length: %d\r\n"
                      "Cache-Control: no-cache\r\nX-Frame-Options: DENY\r\n"
                      "Connection: close\r\n\r\n" % (ctype, size)).encode())
        buf = bytearray(1024)
        with open(fn, "rb") as f:
            while True:
                n = f.readinto(buf)
                if not n:
                    break
                writer.write(buf[:n])
                await writer.drain()

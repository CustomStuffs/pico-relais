#!/bin/sh
# Kopiert die Firmware per USB auf den Pico (braucht mpremote: "uv tool install mpremote").
# Einstellungen (config.json, Zeitpläne, Relaiszustand) auf dem Pico bleiben erhalten.
# Eine lokale config.json wird nur hochgeladen, wenn auf dem Pico noch keine existiert (optional).
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FW="$ROOT/firmware"
CFG="$ROOT/config.json"
# Watchdog für den Upload abschalten: Flag-Datei anlegen und neu starten
mpremote exec "open('nowdt','w').close(); import machine; machine.reset()" >/dev/null 2>&1 || true
sleep 3
mpremote mkdir :www 2>/dev/null || true
mpremote cp "$FW"/store.py "$FW"/clock.py "$FW"/sun.py "$FW"/relays.py "$FW"/scheduler.py \
  "$FW"/api.py "$FW"/web.py "$FW"/wifi.py "$FW"/ble.py : + cp "$FW/www/index.html" :www/index.html
if [ -f "$CFG" ] && ! mpremote exec "import os; os.stat('config.json')" >/dev/null 2>&1; then
  mpremote cp "$CFG" :config.json
fi
mpremote cp "$FW/main.py" :main.py   # zuletzt, damit nichts Halbes startet
mpremote rm :nowdt + reset
echo "Fertig. Ausgabe ansehen mit: mpremote"

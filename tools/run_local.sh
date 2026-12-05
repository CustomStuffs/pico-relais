#!/bin/sh
# Startet die Firmware auf dem PC (mit Attrappen) unter http://localhost:8080
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN="${1:-$ROOT/.run}"
mkdir -p "$RUN/www"
cp "$ROOT"/firmware/*.py "$RUN/"
cp "$ROOT"/firmware/www/* "$RUN/www/"
[ -f "$RUN/config.json" ] || python3 - "$ROOT" "$RUN" <<'PY'
import json, sys
c = json.load(open(sys.argv[1] + "/firmware/config.example.json"))
c.update(port=8080, watchdog=False, admin_password="test123")
json.dump(c, open(sys.argv[2] + "/config.json", "w"), indent=1)
PY
cd "$RUN"
PYTHONPATH="$ROOT/tests/fakes:$RUN" exec python3 -u main.py

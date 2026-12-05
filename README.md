# Pico-Relais

Raspberry Pi **Pico 2 W** mit **MicroPython**, der bis zu **26 Relais** direkt an den GPIOs schaltet.
Bedienung über eine **Web-App per Bluetooth** (Handy in der Nähe, auch ohne WLAN) oder über die
Webseite, die der Pico im **WLAN** selbst ausliefert. Beide Wege sind dieselbe App mit Login:

- Relais per Antippen ein-/ausschalten, „Alles aus“
- Timer: „an für 5 min / 1 h / …“, pro Relais optional automatisch aus nach X Minuten
- Zeitpläne: Uhrzeit **oder Sonnenauf-/-untergang ± Minuten**, pro Wochentag, mehrere Relais pro Regel
- Zustand bleibt nach Stromausfall erhalten (letzter Zustand wird wiederhergestellt)
- Ersteinrichtung komplett in der App: Passwort festlegen, WLAN suchen und verbinden
- Schweizer Zeit mit automatischer Sommer-/Winterzeit (NTP)
- Watchdog startet den Pico neu, falls er hängt. WLAN verbindet sich selbst neu.

## ⚠ Sicherheit (230 V)

Die Niederspannungsseite (Pico, Relais-Ansteuerung, 5-V-Netzteil) kann man selbst bauen.
**Die 230-V-Seite** (Verdrahtung in Verteilung/Unterverteilung, Absicherung, Lichtstromkreise) muss
in der Schweiz nach NIV eine **Elektrofachperson** ausführen oder abnehmen. Alles mit 230 V gehört in ein
geschlossenes Gehäuse bzw. auf eine Hutschiene, mit sauberer Trennung zur Kleinspannung.

LED-Lampen und Netzteile haben hohe **Einschaltströme**. Billige 10-A-Relais können damit verkleben.
Für LED-Lasten Relais mit hohem Einschaltstrom verwenden (z. B. „Inrush“- oder 16-A-Hutschienenrelais/Stromstossschalter-Ersatz)
oder die Relaismodule nur als Steuerkontakt für Installationsrelais (Koppelrelais) nutzen.

## Hardware

| Teil | Hinweis |
|---|---|
| Raspberry Pi Pico 2 W | |
| 2× 16-Kanal-Relaismodul 5 V (oder passende Anzahl 8er/4er) | Typ mit Optokoppler und **JD-VCC-Jumper** |
| 5-V-Netzteil, **mind. 3 A** | 26 Relaisspulen ≈ 26 × 75 mA ≈ 2 A, **nicht** über den USB des Pico versorgen |
| Hutschienen-Gehäuse | |

### Pin-Belegung (Standard)

| Relais | GPIO | Relais | GPIO | Relais | GPIO |
|---|---|---|---|---|---|
| 1 | GP0 | 10 | GP9 | 19 | GP18 |
| 2 | GP1 | 11 | GP10 | 20 | GP19 |
| 3 | GP2 | 12 | GP11 | 21 | GP20 |
| 4 | GP3 | 13 | GP12 | 22 | GP21 |
| 5 | GP4 | 14 | GP13 | 23 | GP22 |
| 6 | GP5 | 15 | GP14 | 24 | GP26 |
| 7 | GP6 | 16 | GP15 | 25 | GP27 |
| 8 | GP7 | 17 | GP16 | 26 | GP28 |
| 9 | GP8 | 18 | GP17 | | |

GP23, GP24, GP25 und GP29 belegt beim Pico W das WLAN-Modul. Mehr als 26 Relais gehen direkt nicht.
Dafür bräuchte es später I2C-Expander (MCP23017).

### Verdrahtung Relaismodul (active-low, mit JD-VCC)

```
Pico 3V3 (Pin 36) ──► Modul VCC      (versorgt nur die Optokoppler-LEDs, 3,3 V passend zu den GPIO-Pegeln)
Pico GPx          ──► Modul INx
Pico GND          ──► Modul GND
Jumper JD-VCC–VCC  ENTFERNEN
5-V-Netzteil +    ──► Modul JD-VCC   (Relaisspulen)
5-V-Netzteil −    ──► Modul GND (JD-Seite)
Pico versorgen:  5-V-Netzteil + ──► Pico VSYS (Pin 39) über Schottky-Diode, − ──► GND
```

So hängen die 3,3-V-GPIOs nie an 5 V, und die Spulenströme fliessen nicht über den Pico.
Module **ohne** JD-VCC-Jumper funktionieren mit 3,3 V oft nicht zuverlässig, weil die Relais nicht sauber abfallen.
Alternative: nackte Relais mit ULN2803-Treiber. Diese sind active-high, dafür in der Konfiguration `"active_low": false` setzen.

Beim Einschalten sind die GPIOs kurz Eingänge. Bei active-low-Modulen bleiben die Relais dabei aus.
Danach setzt die Firmware sofort den gespeicherten Zustand.

## Einrichten

1. **MicroPython flashen:** BOOTSEL gedrückt halten, Pico einstecken, die aktuelle `.uf2` für
   *Raspberry Pi Pico 2 W* von micropython.org auf das Laufwerk `RP2350` ziehen.
2. **Hochladen:** `uv tool install mpremote`, dann `tools/deploy.sh`
3. **Web-App öffnen** (Chrome auf Android, oder Brave mit `brave://flags/#brave-web-bluetooth-api`),
   „Verbinden“ drücken, **Relais-XXXX** wählen.
4. **Passwort festlegen** (Ersteinrichtung), dann unter *Einstellungen → WLAN* das Netz suchen und verbinden.
5. Danach ist die Seite im WLAN auch unter `http://<IP>` bzw. `http://relais.local` erreichbar (IP zeigt die App).

Eine `config.json` braucht es nicht. Der Pico legt sie selbst an. Für eine Einrichtung ohne App kann man vor
dem Upload `config.json` aus `firmware/config.example.json` erstellen, sie wird dann einmalig mitkopiert.
`deploy.sh` überschreibt Einstellungen auf dem Pico nie.

### Bluetooth-Sicherheit

- Die Anmeldung per Bluetooth läuft mit Challenge-Response: Das Passwort selbst wird nicht übertragen.
  Die App kann sich einen Schlüssel merken („Auf diesem Gerät merken“).
- Unverschlüsselt per Bluetooth gehen nur das Passwort bei der **Ersteinrichtung** und das **WLAN-Passwort**
  beim Einrichten. Das sollte man also nicht neben fremden Leuten machen.
- Solange kein Passwort gesetzt ist, kann sich jeder in Funkreichweite verbinden und es festlegen:
  Ersteinrichtung gleich nach dem Einschalten erledigen.

### Konfiguration

| Schlüssel | Bedeutung |
|---|---|
| `wifi_ssid`, `wifi_password` | WLAN (2,4 GHz) |
| `hostname` | Name im Netz, Standard `relais` |
| `admin_password` | optional, erstes Passwort ohne App, wird beim Start gehasht |
| `ble_name` | optional, Bluetooth-Name (Standard `Relais-XXXX`) |
| `lat`, `lon` | Standort für Sonnenzeiten (auch in der Weboberfläche änderbar) |
| `utc_offset_min`, `eu_dst` | Zeitzone, Standard MEZ mit Sommerzeit |
| `active_low` | `true` für übliche Relaismodule, `false` für ULN2803. Pro Relais überschreibbar |
| `relays` | Liste `{"pin": 5, "name": "Küche", "active_low": true}` |
| `static_ip` | optional, feste IP |
| `watchdog` | Standard `true` |

## Entwickeln ohne Pico

```
tools/run_local.sh          # Firmware auf dem PC, http://localhost:8080, Passwort test123
python3 tests/test_logic.py # Tests: Sommerzeit, Sonnenzeiten, Zeitpläne, Wiederherstellung
python3 tests/test_ble.py   # Bluetooth-Protokoll, Ersteinrichtung, Challenge-Login, WLAN
```

## Sicherheit im Netz

Die Seite läuft über HTTP (ohne Verschlüsselung) und ist für das **Heimnetz** gedacht, nicht für das Internet.
Für den Zugriff von unterwegs ein VPN verwenden (z. B. WireGuard auf dem Router oder Tailscale), **keine Portweiterleitung**.
Nach 5 falschen Passwörtern wird der Login zunehmend länger gesperrt. Sitzungen sind 30 Tage gültig.

# HA-EOS

**Akkudoktor-EOS für Home Assistant, mit Einrichtungsassistent.**

[EOS](https://github.com/Akkudoktor-EOS/EOS) plant, wann ein Batteriespeicher laden, entladen
oder ruhen und wann ein E-Auto laden soll, passend zu PV-Prognose, Verbrauch und Strompreis.
Die Einrichtung ist bisher etwas für Geduldige. HA-EOS ist ein Add-on, das EOS mitbringt und
dich Schritt für Schritt durchführt: Sensoren aus einer Liste wählen statt Entity-IDs abtippen, freiwillige Schritte
überspringen, am Ende ein echter Probelauf.

> **Stand: 0.2.0, früh.** Der Assistent ist gegen EOS 0.4.0rc6 und eine nachgebaute
> Home-Assistant-Schnittstelle getestet, das Image baut und startet in der CI. Auf einem echten
> Home Assistant lief bisher 0.1.0; der E-Auto-Schritt ist dort noch nicht erprobt.
> Rückmeldungen als Issue sind willkommen.

*English: Home Assistant add-on that bundles Akkudoktor-EOS with a setup wizard (entity pickers,
skippable optional steps, a real optimisation run at the end). UI in German and English.*

## Installieren

[![Repository zu Home Assistant hinzufügen](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FRiza-Aslan%2FHA-EOS)

1. Auf den Knopf klicken, oder von Hand: **Einstellungen → Add-ons → Add-on Store → ⋮ →
   Repositories** und `https://github.com/Riza-Aslan/HA-EOS` eintragen.
2. **HA-EOS** im Store auswählen und installieren. Das Image wird auf deinem Gerät gebaut,
   das dauert ein paar Minuten.
3. Starten, „In der Seitenleiste anzeigen“ einschalten, **HA-EOS** öffnen.

Du brauchst Home Assistant OS oder Supervised (Add-ons gibt es nur dort), amd64 oder aarch64.

## Was der Assistent macht

| Schritt | Pflicht? | Inhalt |
|---|---|---|
| Standort | ja | aus Home Assistant vorbelegt |
| Deine Anlage | ja | PV? Speicher? E-Auto? Danach kommen nur passende Fragen |
| PV-Anlage | wenn vorhanden | Flächen mit Leistung, Neigung, Ausrichtung |
| Batteriespeicher | wenn vorhanden | Eckdaten und Ladestand-Sensor |
| E-Auto | wenn vorhanden | Eckdaten, Ziel-Ladestand, „Fertig bis“, Sensoren für Ladestand und „angesteckt“ |
| Strompreis | ja | Börsenpreis mit Aufschlägen oder Festpreis, Einspeisevergütung |
| Verbrauch | freiwillig | Jahresverbrauch, Verbrauchszähler |
| Zähler | freiwillig | Netzbezug, Einspeisung, PV-Erzeugung |

Danach gibt es je Gerät einen Sensor wie `sensor.ha_eos_battery1_mode` mit dem Modus, den EOS
vorsieht. **Das Add-on schaltet nichts selbst**; die Ansteuerung deines Wechselrichters baust du
als Automation auf diesen Sensor. Einzelheiten in der [Dokumentation](ha_eos/DOCS.md).

Nach der Einrichtung startet das Add-on mit EOSdash, der vollständigen Oberfläche von EOS.
„Einrichtung bearbeiten“ führt jederzeit zurück in den Assistenten. Wärmepumpe und
Haushaltsgeräte haben noch keinen eigenen Schritt und werden in EOSdash eingestellt.

## Aufbau

- `ha_eos/` ist das Add-on. Das Dockerfile nimmt das offizielle Image `akkudoktor/eos`,
  unverändert und auf eine Version festgelegt, und legt die Assistenten-App davor.
- `ha_eos/app/ha_eos/` ist die App: FastAPI-Server, Assistent, Brücke zwischen Home Assistant
  und EOS, Oberfläche ohne Framework und ohne Build-Schritt.
- `tests/` enthält die Tests und `fake_ha.py`, einen kleinen Home-Assistant-Nachbau.

Lokal testen:

```sh
pip install -r requirements-dev.txt
python -m pytest -q tests
```

Auf eine neue EOS-Version heben: Version im `Dockerfile` ändern, den Assistenten gegen einen
laufenden EOS-Server dieser Version durchspielen, dann `version` in `ha_eos/config.yaml` erhöhen.

## Dank und Lizenzen

- [Akkudoktor-EOS](https://github.com/Akkudoktor-EOS/EOS) (Apache-2.0) ist das eigentliche
  Werkzeug. HA-EOS ist ein unabhängiges Projekt und gehört nicht zum EOS-Team.
- [dr-apple/eos-ha](https://github.com/dr-apple/eos-ha) (MIT) war die Vorlage für den
  EOS-Client und die Zuordnung der Einstellungen; `parse.py` ist von dort übernommen.

HA-EOS selbst steht unter der [MIT-Lizenz](LICENSE). Hinweise zu übernommenem Code stehen in
[NOTICE.md](NOTICE.md).

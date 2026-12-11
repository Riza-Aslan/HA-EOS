# Changelog

## 0.2.0

- Neu: Schritt **E-Auto** (Akkugröße, Ladeleistung, Ziel-Ladestand, „Fertig bis“, Sensor für den
  Ladestand, freiwillig ein Sensor „angesteckt“). EOS plant die Ladefenster; ist das Auto nicht
  angesteckt, bleibt es aus dem Plan.
- Neu: Nach abgeschlossener Einrichtung ist **EOSdash die Startseite** des Add-ons. Über
  „Einrichtung bearbeiten“ geht es jederzeit zurück in den Assistenten, alle Antworten sind
  vorbelegt.
- Geändert: HA-EOS stößt jeden Planungslauf selbst an, immer mit frischen Werten aus Home
  Assistant. EOS rechnet nicht mehr nach eigener Uhr und füllt das Protokoll vor Abschluss der
  Einrichtung nicht mehr mit fehlgeschlagenen Läufen.
- Noch ohne eigenen Schritt: Wärmepumpe und Haushaltsgeräte (in EOSdash einstellbar).

## 0.1.0

- Erste Fassung: Einrichtungsassistent in sieben Schritten, Sensor-Auswahl aus Home Assistant,
  echter Probelauf am Ende, Sensor `sensor.ha_eos_<gerät>_mode` je Gerät.
- Enthält Akkudoktor-EOS 0.4.0rc6.

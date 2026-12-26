# Changelog

## 0.3.0

- Neu: **Integration für Home Assistant**, im Add-on enthalten. Auf der Seite „Integration“ in
  drei Klicks eingerichtet, ohne HACS und ohne Token. Ein Gerät „HA-EOS“ mit dem Plan je Gerät,
  der Aktion für den Speicher, Kennzahlen des Plans, einer Störungsmeldung, dem Knopf „Neu
  planen“ sowie Ziel-Ladestand und „Fertig bis“ fürs Auto.
- Neu: Schritt **Steuerung**. HA-EOS schaltet den Speicher auf Wunsch nach dem Plan, über evcc
  oder über Skripte, Szenen und Schalter in Home Assistant. Drei Stufen: Nur anzeigen,
  Probelauf, Aktiv. Ohne frischen Plan gilt Normalbetrieb.
- Neu: Ein Ladestand, der schlagartig auf 0 % fällt, wird zwei Runden lang zurückgehalten.
- Geändert: Die Modi heißen im Assistenten genauer („Aus PV laden, nicht entladen“ statt
  „Eigenverbrauch ohne Einspeisung“).
- Behoben: Eine Einstellung, die während eines laufenden Planungslaufs gespeichert wurde, konnte
  von diesem Lauf überschrieben werden.
- Neu eingebunden: der Konfigurationsordner von Home Assistant. Das Add-on schreibt dort nur
  nach `custom_components/ha_eos`, und nur auf deinen Klick.
- Enthält weiterhin Akkudoktor-EOS 0.4.0rc6.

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

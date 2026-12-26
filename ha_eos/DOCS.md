# HA-EOS

HA-EOS bringt [Akkudoktor-EOS](https://github.com/Akkudoktor-EOS/EOS) in dein Home Assistant
und führt dich mit einem Assistenten durch die Einrichtung. EOS plant, wann dein Speicher
laden, entladen oder ruhen und wann dein E-Auto laden soll, passend zu PV-Prognose, Verbrauch
und Strompreis.

Die Planung macht EOS, ein Projekt von Dr. Andreas Schmitz (Akkudoktor) und dem EOS-Team.
HA-EOS ist ein unabhängiges Community-Projekt drumherum: Assistent, Integration, Steuerung.

## Einrichten

Nach dem Start öffnest du **HA-EOS** in der Seitenleiste (oder über „Benutzeroberfläche öffnen“).
Der Assistent fragt der Reihe nach:

| Schritt | Pflicht? | Worum es geht |
|---|---|---|
| Standort | ja | Breite und Länge, aus Home Assistant vorbelegt |
| Deine Anlage | ja | PV, Speicher, E-Auto vorhanden? Danach fragt der Assistent nur noch Passendes |
| PV-Anlage | wenn vorhanden | Je Dachseite Leistung, Neigung, Ausrichtung |
| Batteriespeicher | wenn vorhanden | Kapazität, Leistung, Grenzen und der Sensor für den Ladestand |
| E-Auto | wenn vorhanden | Akkugröße, Ladeleistung, Ziel-Ladestand, „Fertig bis“, Sensoren für Ladestand und „angesteckt“ |
| Strompreis | ja | Börsenpreis mit Aufschlägen oder fester Preis, Einspeisevergütung |
| Verbrauch | freiwillig | Jahresverbrauch und Verbrauchszähler, damit die Prognose zu dir passt |
| Zähler | freiwillig | Netzbezug, Einspeisung, PV-Erzeugung, für die Aufzeichnung |
| Steuerung | freiwillig | Ob HA-EOS den Speicher schalten darf, und worüber (siehe unten) |
| Integration | freiwillig | Richtige Entitäten in Home Assistant (siehe unten) |

Freiwillige Schritte kannst du überspringen und später nachholen. Bei jedem Feld steht, was
gemeint ist; unter „Mehr dazu“ steht, wo du den Wert findest.

**Sensoren** tippst du nirgends ein. Du wählst sie aus einer Liste, die schon nach passenden
Sensoren gefiltert ist. Vorschläge aus deinem Energie-Dashboard stehen oben. Nach der Auswahl
prüft HA-EOS Einheit und aktuellen Wert und sagt dir, ob der Sensor passt.

Am Ende steht **Prüfen und starten**: HA-EOS schickt die aktuellen Werte an EOS und lässt einen
echten Plan rechnen. Du siehst sofort, ob alles zusammenpasst.

## Nach der Einrichtung: EOSdash und spätere Änderungen

Sobald der erste Plan steht, öffnet das Add-on direkt **EOSdash**, die Oberfläche von EOS mit
Plan, Prognosen und allen Einstellungen. Oben rechts bringt dich **Einrichtung bearbeiten**
jederzeit zurück in den Assistenten. Alle Antworten sind vorbelegt; du öffnest den Schritt,
änderst den Wert und speicherst. Auch „Deine Anlage“ lässt sich nachträglich ändern, etwa wenn
ein E-Auto dazukommt: Der passende Schritt erscheint dann von selbst.

## Große Verbraucher

- **E-Auto:** eigener Schritt im Assistenten. EOS legt die Ladefenster so, dass der
  Ziel-Ladestand zur Uhrzeit „Fertig bis“ erreicht ist. Die Uhrzeit gilt täglich. Mit dem
  Sensor „angesteckt“ bleibt das Auto aus dem Plan, solange es nicht an der Wallbox hängt; ohne
  ihn plant EOS so, als wäre es immer da. Ohne Ladestand-Sensor rechnet EOS mit leerem Akku.
- **Haushaltsgeräte** (Spülmaschine, Waschmaschine): kann EOS planen, im Assistenten gibt es
  dafür noch keinen Schritt. Einstellbar in EOSdash unter *Config*.
- **Wärmepumpe:** EOS plant sie nur mit vermessenen Gebäudewerten (Wärmeverlust, Speichermasse
  und weitere) und Messwerten für Raum- und Außentemperatur. Ohne diese Werte nimmt EOS sie an,
  lässt sie aber aus dem Plan und meldet `thermal_not_planned`. Deshalb gibt es dafür noch
  keinen Schritt; wer die Werte hat, trägt sie in EOSdash ein.

## Die Integration: Entitäten in Home Assistant

Im Assistenten gibt es die Seite **Integration**. Drei Schritte, alle per Klick:

1. **Integration installieren.** Das Add-on kopiert sie nach `custom_components/ha_eos`.
2. **Home Assistant neu starten.** Home Assistant lädt neue Integrationen nur beim Start.
3. **Bestätigen.** Unter *Einstellungen → Geräte & Dienste* steht HA-EOS bei „Entdeckt“; auf
   „Hinzufügen“ klicken.

Du trägst nirgends eine Adresse oder einen Token ein, und du brauchst kein HACS. Bei einem
Add-on-Update bringt das Add-on die passende Fassung der Integration mit; Home Assistant meldet
dann unter *Reparaturen*, dass ein Neustart die neue Fassung aktiviert.

Du bekommst ein Gerät **HA-EOS** mit diesen Entitäten:

| Entität | Bedeutung |
|---|---|
| Speicher Modus (`sensor.ha_eos_battery1_mode`) | Was EOS gerade vom Speicher will. Attribute `next_mode`, `next_change`, `since`, `factor` |
| Auto Modus (`sensor.ha_eos_ev1_mode`) | Dasselbe fürs Auto. `grid_support_import` heißt „laden“, `factor` ist der Anteil der Ladeleistung (0.4 = 40 %) |
| Speicher Aktion (`sensor.ha_eos_battery_action`) | Der Plan als Aktion: `normal`, `hold`, `charge`, `discharge`. Attribute nennen EOS-Modus, Grund, Stufe und ob geschaltet wurde |
| Geplanter PV-Ertrag, Verbrauch, Netzbezug, Einspeisung | Summen über den Planungszeitraum in kWh |
| Geplante Kosten, Geplante Erlöse | In deiner Währung |
| Letzter Plan (`sensor.ha_eos_last_plan`) | Wann EOS zuletzt geplant hat. Das Attribut `forecast` enthält die Stundenwerte (wird nicht in die Datenbank geschrieben) |
| Planung (`binary_sensor.ha_eos_problem`) | Meldet ein Problem, wenn EOS nicht läuft, der letzte Lauf scheiterte, der Plan zu alt ist oder der Speicher sich nicht schalten ließ. Attribut `cause` |
| Neu planen (`button.ha_eos_replan`) | Stößt sofort einen Lauf an |
| Speicher Steuerung (`select.ha_eos_control_stage`) | Nur anzeigen, Probelauf, Aktiv |
| Auto Ziel-Ladestand, Auto fertig bis | Ändern die Werte aus dem Schritt „E-Auto“, auch per Automation |

Die Modi von EOS:

| Zustand | Bedeutung |
|---|---|
| `self_consumption` | Eigenverbrauch: aus Überschuss laden, für den Verbrauch entladen |
| `non_export` | Aus PV laden, nicht entladen |
| `idle` | Ruhen, weder laden noch entladen |
| `forced_charge` | Laden aus dem Netz |
| `grid_support_export` | Entladen ins Netz |

**Ohne Integration** schreibt das Add-on je Gerät nur einen einfachen Zustand wie
`sensor.ha_eos_battery1_mode`. Der hat keine eindeutige ID, lässt sich nicht umbenennen und
fehlt nach einem Neustart von Home Assistant bis zum nächsten Lauf. Mit der Integration
übernimmt eine richtige Entität denselben Namen; bestehende Automationen laufen weiter.

**Von Hand** (wenn HA-EOS nicht als Add-on läuft): den Ordner
`ha_eos/custom_components/ha_eos` aus dem Repository nach `custom_components/` kopieren, neu
starten, die Integration „HA-EOS“ hinzufügen und Adresse und Token eintragen. Beides zeigt die
Seite „Integration“.

**Entfernen:** erst den Eintrag unter *Geräte & Dienste* löschen, dann auf der Seite
„Integration“ auf „Integration entfernen“ klicken.

## Steuerung: aus dem Plan werden Taten

EOS plant nur. Ob HA-EOS deinen Speicher auch schaltet, legst du im Schritt **Steuerung** fest.
Ohne diesen Schritt bleibt es bei der Anzeige.

HA-EOS bricht den Plan auf vier Aktionen herunter:

| Aktion | EOS-Modus | Was der Speicher tun soll |
|---|---|---|
| Normalbetrieb (`normal`) | `self_consumption` | Wie ohne EOS |
| Entladen sperren (`hold`) | `non_export`, `idle` | Nicht entladen; Laden aus PV bleibt erlaubt |
| Aus dem Netz laden (`charge`) | `forced_charge` | Mit Netzstrom laden |
| Ins Netz entladen (`discharge`) | `grid_support_export` | Einspeisen |

Kann dein Speicher eine Aktion nicht, nimmt HA-EOS die nächstmildere: statt Netzladen nur
Entladen sperren, sonst Normalbetrieb.

### Weg 1: über evcc

Für alle, die [evcc](https://evcc.io) nutzen. HA-EOS sucht evcc beim Öffnen des Schritts selbst;
sonst trägst du die Adresse ein, unter der du evcc im Browser öffnest (z. B.
`http://192.168.1.10:7070`). Beim Speichern liest HA-EOS aus evcc, ob es deinen Speicher steuern
kann und welche Aktionen er beherrscht.

- In der Stufe „Aktiv“ sagt HA-EOS evcc alle 30 Sekunden, was dran ist. evcc steuert den
  Wechselrichter.
- Im Normalbetrieb gibt HA-EOS den Speicher ganz an evcc zurück. Dann gelten wieder die Regeln
  von evcc, etwa „Speicher beim Schnellladen nicht entladen“.
- Hört evcc 60 Sekunden nichts von HA-EOS, übernimmt es von selbst wieder.
- Verlangt evcc an dieser Stelle eine Anmeldung, meldet HA-EOS das; anmelden kann es sich nicht.

Die Integration brauchst du für diesen Weg nicht.

### Weg 2: über Home Assistant

Für alle anderen. Du wählst je Aktion aus, was Home Assistant auslösen soll: ein Skript, eine
Szene, einen Knopf oder einen Schalter. Was darin passiert, bestimmst du, zum Beispiel einen
Modus am Wechselrichter umstellen. „Normalbetrieb“ und „Entladen sperren“ sind Pflicht,
„Aus dem Netz laden“ ist freiwillig.

- Ausgelöst wird, wenn die Aktion wechselt, nicht bei jedem Lauf.
- Skripte und Szenen werden gestartet, Knöpfe gedrückt. Schalter werden eingeschaltet, die
  Schalter der anderen Aktionen vorher ausgeschaltet.
- Das Auslösen übernimmt die Integration. Ohne sie passiert auf diesem Weg nichts; der Assistent
  weist dich darauf hin.
- Antwortet das Add-on 10 Minuten lang nicht, löst die Integration den Normalbetrieb aus.

### Die drei Stufen

| Stufe | Was passiert |
|---|---|
| Nur anzeigen | HA-EOS zeigt die Aktion, mehr nicht |
| Probelauf | Es wird nichts geschaltet. Der Schritt „Steuerung“ listet auf, was HA-EOS wann getan hätte |
| Aktiv | HA-EOS schaltet |

Fang mit dem Probelauf an und sieh ihn dir ein paar Tage an. Umschalten kannst du im Assistenten
oder mit der Entität „Speicher Steuerung“.

### Was dich schützt

- Ist der letzte Plan älter als 20 Minuten, gilt Normalbetrieb.
- Ein Ladestand, der schlagartig von einem echten Wert auf 0 % fällt, wird zwei Runden lang
  nicht an EOS gegeben. Bleibt er bei 0 %, wird er geglaubt.
- Beim Beenden gibt das Add-on den Speicher an evcc zurück.

### evcc und das E-Auto

Lädt evcc dein Auto, dann lass das E-Auto im Assistenten weg. Zwei Planer an einer Wallbox
vertragen sich nicht. EOS plant dann den Speicher, evcc das Auto. Nutzt du den Optimierer von
evcc, lass nur einen von beiden an den Speicher.

## EOSdash und der Assistent nebeneinander

Was du in EOSdash änderst, gilt. Der Assistent überschreibt nur die Werte, die er selbst
abfragt, und nur, wenn du einen Schritt erneut speicherst. Eine Ausnahme: Den Zeitpunkt
„Fertig bis“ des E-Autos schiebt HA-EOS täglich weiter, und die Planung nach eigener Uhr
(`ems.mode`) hält HA-EOS in EOS ausgeschaltet, weil es jeden Lauf selbst anstößt, alle fünf
Minuten und immer mit den aktuellen Werten aus Home Assistant.

Während der Einrichtung öffnet **Expertenansicht** oben rechts EOSdash in einem neuen Tab.

EOSdash lädt Schriften und Skripte aus dem Internet. Ohne Internetzugang im Browser bleibt es
leer; der Assistent selbst braucht das nicht.

## Gut zu wissen

- **Internet:** EOS holt PV-Prognose und Strompreise von außen (Akkudoktor, Energy-Charts).
- **Erster Tag:** Die Verbrauchsprognose wird mit jedem Tag besser, den der Zähler mitläuft.
- **Sicherung:** Einstellungen und Messwerte liegen in `/data` und sind in der normalen
  Add-on-Sicherung enthalten.
- **EOS-API:** Port 8503 ist standardmäßig geschlossen. Die API hat keine Anmeldung. Gib den
  Port nur frei, wenn du weißt, wer in deinem Netz darauf zugreifen kann.
- **Rechte des Add-ons:** Es liest und schreibt Zustände in Home Assistant und startet Home
  Assistant neu, wenn du auf der Seite „Integration“ darauf klickst. Für die Integration ist der
  Konfigurationsordner eingebunden; das Add-on schreibt dort nur nach
  `custom_components/ha_eos`, und nur auf deinen Klick.
- **EOS-Version:** Das Add-on enthält genau eine EOS-Version (siehe Changelog). EOS ist noch ein
  Release-Kandidat; eine neue Version kommt hier erst an, wenn der Assistent damit geprüft ist.

## Wenn etwas nicht klappt

- **„EOS antwortet noch nicht“:** Der erste Start dauert ein bis zwei Minuten.
- **Plan schlägt fehl:** Die Meldung im Assistenten nennt den Grund. Häufig ist die PV-Prognose
  nicht erreichbar; ein zweiter Versuch ein paar Minuten später hilft dann.
- **Sensor fehlt in der Liste:** „Alle Entitäten zeigen, nicht nur passende“ hebt den Filter auf.
- **HA-EOS taucht nicht unter „Entdeckt“ auf:** Home Assistant nach dem Installieren der
  Integration neu gestartet? Sonst das Add-on einmal neu starten, es meldet sich dann erneut an.
- **„Speicher Steuerung“ ist nicht verfügbar:** Der Schritt „Steuerung“ ist noch nicht
  ausgefüllt.
- **evcc nimmt den Auftrag nicht an:** Die Meldung im Schritt „Steuerung“ und das Attribut
  `error` von „Speicher Aktion“ nennen den Grund.
- Sonst: Protokoll des Add-ons ansehen und ein
  [Issue](https://github.com/Riza-Aslan/HA-EOS/issues) aufmachen.

## Danke und Unterstützung

Ohne [Akkudoktor-EOS](https://github.com/Akkudoktor-EOS/EOS) gäbe es hier nichts zu
installieren. Wenn dir die Planung Geld spart, unterstütze zuerst das EOS-Team:
[EOS-Crowdfunding](https://tools.akkudoktor.net/eos/). Fragen zu EOS selbst sind im
[Akkudoktor-Forum](https://akkudoktor.net/c/akkudoktor-eos/fragen-und-hilfe/85) richtig.

Wer darüber hinaus die Arbeit an HA-EOS unterstützen möchte:
[GitHub Sponsors](https://github.com/sponsors/Riza-Aslan) oder
[PayPal](https://www.paypal.com/paypalme/rizaaslan).

# HA-EOS

HA-EOS bringt [Akkudoktor-EOS](https://github.com/Akkudoktor-EOS/EOS) in dein Home Assistant
und führt dich mit einem Assistenten durch die Einrichtung. EOS plant, wann dein Speicher
laden, entladen oder ruhen und wann dein E-Auto laden soll, passend zu PV-Prognose, Verbrauch
und Strompreis.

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

## Was du danach in Home Assistant hast

Je Gerät einen Sensor, zum Beispiel `sensor.ha_eos_battery1_mode`, mit dem Modus, den EOS
gerade vorsieht:

| Zustand | Bedeutung |
|---|---|
| `idle` | Ruhen |
| `self_consumption` | Eigenverbrauch |
| `non_export` | Eigenverbrauch, ohne aus dem Speicher einzuspeisen |
| `forced_charge` | Laden aus dem Netz |
| `forced_discharge` | Entladen ins Netz |
| `peak_shaving` | Lastspitzen kappen |

Beim E-Auto (`sensor.ha_eos_ev1_mode`) heißt `grid_support_import` „laden“; das Attribut
`factor` nennt den Anteil der Ladeleistung (0.4 = 40 %).

Die Attribute `next_mode` und `next_change` sagen, was als Nächstes kommt.

**HA-EOS schaltet nichts.** Was Wechselrichter oder Wallbox bei welchem Modus tun sollen, legst
du mit einer Automation fest, die auf diesen Sensor reagiert. Das ist Absicht: Jeder Wechselrichter
wird anders angesteuert, und du behältst die Kontrolle.

Die Sensoren legt das Add-on über die Schnittstelle von Home Assistant an. Sie haben deshalb
keine eindeutige ID und lassen sich in der Oberfläche nicht umbenennen. Nach einem Neustart von
Home Assistant erscheinen sie mit dem nächsten Abgleich wieder (spätestens nach fünf Minuten).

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
- **EOS-Version:** Das Add-on enthält genau eine EOS-Version (siehe Changelog). EOS ist noch ein
  Release-Kandidat; eine neue Version kommt hier erst an, wenn der Assistent damit geprüft ist.

## Wenn etwas nicht klappt

- **„EOS antwortet noch nicht“:** Der erste Start dauert ein bis zwei Minuten.
- **Plan schlägt fehl:** Die Meldung im Assistenten nennt den Grund. Häufig ist die PV-Prognose
  nicht erreichbar; ein zweiter Versuch ein paar Minuten später hilft dann.
- **Sensor fehlt in der Liste:** „Alle Entitäten zeigen, nicht nur passende“ hebt den Filter auf.
- Sonst: Protokoll des Add-ons ansehen und ein
  [Issue](https://github.com/Riza-Aslan/HA-EOS/issues) aufmachen.

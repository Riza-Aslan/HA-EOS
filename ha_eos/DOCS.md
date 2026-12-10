# HA-EOS

HA-EOS bringt [Akkudoktor-EOS](https://github.com/Akkudoktor-EOS/EOS) in dein Home Assistant
und führt dich mit einem Assistenten durch die Einrichtung. EOS plant, wann dein Speicher
laden, entladen oder ruhen soll, passend zu PV-Prognose, Verbrauch und Strompreis.

## Einrichten

Nach dem Start öffnest du **HA-EOS** in der Seitenleiste (oder über „Benutzeroberfläche öffnen“).
Der Assistent fragt der Reihe nach:

| Schritt | Pflicht? | Worum es geht |
|---|---|---|
| Standort | ja | Breite und Länge, aus Home Assistant vorbelegt |
| Deine Anlage | ja | PV vorhanden? Speicher vorhanden? Danach fragt der Assistent nur noch Passendes |
| PV-Anlage | wenn vorhanden | Je Dachseite Leistung, Neigung, Ausrichtung |
| Batteriespeicher | wenn vorhanden | Kapazität, Leistung, Grenzen und der Sensor für den Ladestand |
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

Die Attribute `next_mode` und `next_change` sagen, was als Nächstes kommt.

**HA-EOS schaltet nichts.** Was dein Wechselrichter bei welchem Modus tun soll, legst du mit
einer Automation fest, die auf diesen Sensor reagiert. Das ist Absicht: Jeder Wechselrichter
wird anders angesteuert, und du behältst die Kontrolle.

Die Sensoren legt das Add-on über die Schnittstelle von Home Assistant an. Sie haben deshalb
keine eindeutige ID und lassen sich in der Oberfläche nicht umbenennen. Nach einem Neustart von
Home Assistant erscheinen sie mit dem nächsten Abgleich wieder (spätestens nach fünf Minuten).

## Expertenansicht

Oben rechts im Assistenten führt **Expertenansicht** zu EOSdash, der vollständigen Oberfläche
von EOS mit allen Einstellungen, Prognosen und dem Plan. Was du dort änderst, gilt. Der
Assistent überschreibt nur die Werte, die er selbst abfragt, und nur, wenn du einen Schritt
erneut speicherst.

EOSdash lädt Schriften und Skripte aus dem Internet. Ohne Internetzugang im Browser bleibt die
Expertenansicht leer; der Assistent selbst braucht das nicht.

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

<p align="center">
  <img src=".github/assets/icon.png" width="120" alt="HA-EOS">
</p>

<h1 align="center">HA-EOS</h1>

<p align="center">
  <strong>Akkudoktor-EOS für Home Assistant: einrichten per Assistent, Plan als Entitäten, Speicher steuern.</strong>
</p>

<p align="center">
  <a href="https://github.com/Riza-Aslan/HA-EOS/actions/workflows/ci.yml"><img src="https://github.com/Riza-Aslan/HA-EOS/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="ha_eos/CHANGELOG.md"><img src="https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FRiza-Aslan%2FHA-EOS%2Fmain%2Fha_eos%2Fconfig.yaml&query=%24.version&label=Version&color=0f766e" alt="Version"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Riza-Aslan/HA-EOS?color=0f766e" alt="MIT"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-Add--on%20%2B%20Integration-41BDF5?logo=homeassistant&logoColor=white" alt="Home Assistant">
  <a href="https://github.com/sponsors/Riza-Aslan"><img src="https://img.shields.io/github/sponsors/Riza-Aslan?color=ea4aaa" alt="GitHub Sponsors"></a>
</p>

<p align="center">🇩🇪 Deutsch · <a href="README.en.md">🇬🇧 English</a></p>

[Akkudoktor-EOS](https://github.com/Akkudoktor-EOS/EOS) plant, wann ein Batteriespeicher laden,
entladen oder ruhen und wann ein E-Auto laden soll, passend zu PV-Prognose, Verbrauch und
Strompreis. HA-EOS packt EOS unverändert in ein Add-on und baut drei Dinge darum:

- **Einrichtungsassistent.** Sensoren wählst du aus einer Liste, die schon passend gefiltert ist.
  Jedes Feld ist erklärt, Freiwilliges lässt sich überspringen, am Ende läuft ein echter Plan.
- **Integration.** Ein Gerät „HA-EOS“ mit richtigen Entitäten: der Plan je Gerät, Kennzahlen,
  ein Knopf zum Neuplanen, Ladeziel fürs Auto. Sie steckt im Add-on, ohne HACS und ohne Token.
- **Steuerung.** Aus dem Plan werden auf Wunsch Taten: über [evcc](https://evcc.io) oder über
  Skripte, Szenen und Schalter in Home Assistant. Mit Probelauf und Rückfall auf Normalbetrieb.

> [!NOTE]
> HA-EOS ist ein unabhängiges Community-Projekt und gehört nicht zum Akkudoktor-EOS-Team.
> Die ganze Planung macht EOS. [Mehr dazu und wie du EOS unterstützen kannst.](#danke)

<p align="center">
  <img src=".github/assets/setup-control.png" width="49%" alt="Schritt Steuerung im Assistenten">
  <img src=".github/assets/setup-integration.png" width="49%" alt="Integration einrichten">
</p>

## Inhalt

- [Installieren](#installieren)
- [Einrichten](#einrichten)
- [Die Integration](#die-integration)
- [Steuerung](#steuerung)
- [Zusammenspiel mit evcc](#zusammenspiel-mit-evcc)
- [Beispiele](#beispiele)
- [Stand und Grenzen](#stand-und-grenzen)
- [Danke](#danke)
- [Unterstützen](#unterstützen)

## Installieren

[![Repository zu Home Assistant hinzufügen](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FRiza-Aslan%2FHA-EOS)

1. Auf den Knopf klicken, oder von Hand: **Einstellungen → Add-ons → Add-on Store → ⋮ →
   Repositories** und `https://github.com/Riza-Aslan/HA-EOS` eintragen.
2. **HA-EOS** im Store auswählen und installieren. Das Image wird auf deinem Gerät gebaut,
   das dauert ein paar Minuten.
3. Starten, „In der Seitenleiste anzeigen“ einschalten, **HA-EOS** öffnen.

Du brauchst Home Assistant OS oder Supervised (Add-ons gibt es nur dort), amd64 oder aarch64.

## Einrichten

Der Assistent fragt nur, was zu deiner Anlage passt:

| Schritt | Pflicht? | Worum es geht |
|---|---|---|
| Standort | ja | Aus Home Assistant vorbelegt |
| Deine Anlage | ja | PV, Speicher, E-Auto vorhanden? |
| PV-Anlage | wenn vorhanden | Je Dachseite Leistung, Neigung, Ausrichtung |
| Batteriespeicher | wenn vorhanden | Kapazität, Leistung, Grenzen, Sensor für den Ladestand |
| E-Auto | wenn vorhanden | Akkugröße, Ladeleistung, Ziel-Ladestand, „Fertig bis“ |
| Strompreis | ja | Börsenpreis mit Aufschlägen oder fester Preis |
| Verbrauch | freiwillig | Jahresverbrauch und Zähler für eine passende Prognose |
| Zähler | freiwillig | Netzbezug, Einspeisung, PV-Erzeugung |
| Steuerung | freiwillig | Soll HA-EOS den Speicher schalten, und worüber? |
| Prüfen und starten | ja | Ein echter Planungslauf mit deinen aktuellen Werten |
| Integration | freiwillig | Entitäten in Home Assistant, in drei Klicks |

Danach ist **EOSdash**, die Oberfläche von EOS, die Startseite des Add-ons. „Einrichtung
bearbeiten“ bringt dich jederzeit zurück, alle Antworten sind vorbelegt.

Die ausführliche Anleitung steht in der [Dokumentation](ha_eos/DOCS.md); im Add-on findest du
sie unter dem Reiter „Dokumentation“.

## Die Integration

Im Assistenten auf **Integration** gehen und drei Schritte durchklicken: installieren, Home
Assistant neu starten, unter *Geräte & Dienste* bestätigen. Das Add-on legt die Integration
selbst nach `custom_components/ha_eos`, hält sie bei jedem Add-on-Update aktuell und meldet sich
bei Home Assistant an. Du trägst nirgends eine Adresse oder einen Token ein.

| Entität | Was sie zeigt oder tut |
|---|---|
| `sensor.ha_eos_battery1_mode` | Was EOS gerade vom Speicher will, mit `next_mode` und `next_change` |
| `sensor.ha_eos_ev1_mode` | Dasselbe fürs Auto; `factor` ist der Anteil der Ladeleistung |
| `sensor.ha_eos_battery_action` | Der Plan, heruntergebrochen auf eine Aktion: `normal`, `hold`, `charge`, `discharge` |
| `sensor.ha_eos_plan_pv`, `_plan_load`, `_plan_grid_import`, `_plan_grid_export` | Summen über den Planungszeitraum in kWh |
| `sensor.ha_eos_plan_costs`, `_plan_revenue` | Geplante Kosten und Erlöse |
| `sensor.ha_eos_last_plan` | Zeitpunkt des letzten Plans; Attribut `forecast` mit den Stundenwerten für Diagramme |
| `binary_sensor.ha_eos_problem` | An, wenn EOS nicht mehr plant; Attribut `cause` nennt den Grund |
| `button.ha_eos_replan` | Sofort neu planen |
| `select.ha_eos_control_stage` | Steuerung: Nur anzeigen, Probelauf, Aktiv |
| `number.ha_eos_ev_target_soc`, `time.ha_eos_ev_ready_by` | Ladeziel und „Fertig bis“ fürs Auto |

Die Entity-IDs sind in jeder Sprache gleich, die Namen sind übersetzt (Deutsch und Englisch).

## Steuerung

EOS plant nur. Im Schritt **Steuerung** entscheidest du, ob daraus Taten werden. HA-EOS bricht
den Plan auf vier Aktionen herunter:

| Aktion | Wann | EOS-Modus |
|---|---|---|
| Normalbetrieb | Speicher lädt aus Überschuss und entlädt für den Verbrauch | `self_consumption` |
| Entladen sperren | Speicher soll voll bleiben, Laden aus PV bleibt erlaubt | `non_export`, `idle` |
| Aus dem Netz laden | Strom ist gerade günstig genug | `forced_charge` |
| Ins Netz entladen | Einspeisen lohnt sich | `grid_support_export` |

Kann dein Speicher eine Aktion nicht, nimmt HA-EOS die nächstmildere (statt Netzladen nur
Entladen sperren, sonst Normalbetrieb).

**Zwei Wege:**

- **Über evcc.** Adresse eintragen, fertig. HA-EOS sagt evcc alle 30 Sekunden, was dran ist;
  evcc steuert den Wechselrichter. Im Normalbetrieb gibt HA-EOS den Speicher ganz an evcc zurück.
- **Über Home Assistant.** Je Aktion ein Skript, eine Szene, einen Knopf oder einen Schalter
  auswählen. Die Integration löst sie aus, sobald die Aktion wechselt.

**Drei Stufen:** *Nur anzeigen*, *Probelauf* (HA-EOS schreibt mit, was es getan hätte, und
schaltet nichts) und *Aktiv*. Fang mit dem Probelauf an und sieh dir ein paar Tage lang an, ob
dir der Plan gefällt.

**Was passiert, wenn etwas ausfällt:**

- Ist der letzte Plan älter als 20 Minuten, gilt Normalbetrieb.
- Fällt das Add-on aus, vergisst evcc den Auftrag nach 60 Sekunden von selbst.
- Beim Weg über Home Assistant löst die Integration nach 10 Minuten ohne Add-on den
  Normalbetrieb aus.
- Ein Ladestand, der schlagartig auf 0 % fällt, wird zwei Runden lang zurückgehalten. Meist ist
  das ein Sensor, der kurz seine Quelle verloren hat.

## Zusammenspiel mit evcc

Die Arbeitsteilung, die sich bewährt: **EOS plant den Hausspeicher, evcc führt aus und kümmert
sich weiter ums Auto.** Zwei Planer an einer Wallbox vertragen sich nicht; lass das E-Auto im
Assistenten dann weg.

- evcc muss deinen Speicher steuern können („aktive Batteriesteuerung“, hängt vom Wechselrichter
  ab). HA-EOS prüft das beim Speichern und sagt dir, was evcc unterstützt.
- evcc hat inzwischen einen eigenen, noch experimentellen Optimierer. Lass nur einen von beiden
  an den Speicher.
- Wer evcc tiefer einbinden will, sollte sich auch [EOS Connect](https://github.com/ohAnd/EOS_connect)
  ansehen. Das Projekt verbindet EOS mit evcc und vielen Wechselrichtern direkt.

## Beispiele

Benachrichtigen, wenn EOS aus dem Netz laden will:

```yaml
automation:
  - alias: "EOS lädt den Speicher aus dem Netz"
    triggers:
      - trigger: state
        entity_id: sensor.ha_eos_battery_action
        to: charge
    actions:
      - action: notify.notify
        data:
          message: "Strom ist günstig, der Speicher lädt aus dem Netz."
```

Die Stundenwerte des Plans als Diagramm (mit [ApexCharts Card](https://github.com/RomRider/apexcharts-card)):

```yaml
type: custom:apexcharts-card
graph_span: 24h
span:
  start: hour
series:
  - entity: sensor.ha_eos_last_plan
    name: PV
    data_generator: |
      return entity.attributes.forecast.map(r => [new Date(r.time).getTime(), r.pv_wh]);
  - entity: sensor.ha_eos_last_plan
    name: Verbrauch
    data_generator: |
      return entity.attributes.forecast.map(r => [new Date(r.time).getTime(), r.load_wh]);
```

## Stand und Grenzen

Ehrlich, damit du weißt, worauf du dich einlässt:

- **Früh.** EOS selbst ist ein Release-Kandidat (0.4.0rc6), HA-EOS steht bei 0.3.0.
- **Geprüft:** Add-on und Integration laufen automatisiert gegen nachgebaute Schnittstellen von
  EOS, Home Assistant und evcc, das Image baut und startet in der CI. Assistent und Planung
  liefen auf einem echten Home Assistant.
- **Noch nicht an echter Hardware geprüft:** das Schalten über evcc und die Integration auf
  einem echten Home Assistant. Deshalb gibt es den Probelauf. Rückmeldungen sind willkommen.
- **Ohne eigenen Schritt:** Haushaltsgeräte und Wärmepumpe. Beides lässt sich in EOSdash
  einstellen; die Wärmepumpe plant EOS nur mit vermessenen Gebäudewerten.
- **Rechte:** Für die Integration bindet das Add-on den Konfigurationsordner von Home Assistant
  ein. Es schreibt dort nur nach `custom_components/ha_eos`, und nur auf deinen Klick.

Fehler und Wünsche bitte als [Issue](https://github.com/Riza-Aslan/HA-EOS/issues).

## Danke

HA-EOS ist eine Hülle. Was darin rechnet, haben andere gebaut:

- **[Akkudoktor-EOS](https://github.com/Akkudoktor-EOS/EOS)** von Dr. Andreas Schmitz
  ([Akkudoktor](https://www.youtube.com/@Akkudoktor)) und dem EOS-Team. Vorhersagen, Optimierung,
  EOSdash: alles, was HA-EOS kann, kann es, weil es EOS gibt. Das Add-on nutzt das offizielle
  Image unverändert. Doku: [eos.akkudoktor.net](https://eos.akkudoktor.net), Hilfe und Austausch
  im [Akkudoktor-Forum](https://akkudoktor.net/c/akkudoktor-eos/fragen-und-hilfe/85). EOS bringt
  auch ein eigenes Home-Assistant-Add-on mit; wer näher an der Entwicklung sein will, ist dort
  richtig.
- **[dr-apple/eos-ha](https://github.com/dr-apple/eos-ha)**: Von dort stammt der Code, der die
  Pläne von EOS liest (MIT, siehe [NOTICE](NOTICE.md)).
- **[evcc](https://evcc.io)** für die offene Schnittstelle zur Batteriesteuerung und
  **[EOS Connect](https://github.com/ohAnd/EOS_connect)** als Vorbild für das Zusammenspiel.

Fehler in der Planung selbst gehören zu EOS, Fehler im Assistenten, in der Integration oder der
Steuerung hierher. Im Zweifel hier melden, ich sortiere das.

## Unterstützen

**Zuerst EOS.** Wenn dir die Planung Geld spart, dann wegen der Arbeit des EOS-Teams:
[EOS-Crowdfunding](https://tools.akkudoktor.net/eos/).

Wenn dir darüber hinaus HA-EOS die Einrichtung erleichtert hat, freue ich mich über einen Kaffee:

[![GitHub Sponsors](https://img.shields.io/badge/Sponsor-Riza--Aslan-ea4aaa?logo=github-sponsors&logoColor=white)](https://github.com/sponsors/Riza-Aslan)
[![PayPal](https://img.shields.io/badge/PayPal-Donate-00457C?logo=paypal&logoColor=white)](https://www.paypal.com/paypalme/rizaaslan)

Genauso wertvoll: ein Stern, ein Issue mit einer genauen Fehlerbeschreibung oder ein Pull Request.

## Entwickeln

```bash
pip install -r requirements-dev.txt && python -m pytest tests                    # Add-on
pip install -r requirements-integration.txt
python -m pytest -c tests_integration/pytest.ini tests_integration               # Integration
```

Der Aufbau: `ha_eos/app` ist der Assistent (FastAPI, ohne Build-Schritt im Frontend),
`ha_eos/custom_components/ha_eos` die Integration, `tests/fake_*.py` sind die nachgebauten
Gegenstellen.

## Lizenz

[MIT](LICENSE). Akkudoktor-EOS steht unter Apache 2.0, siehe [NOTICE](NOTICE.md).

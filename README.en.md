<p align="center">
  <img src=".github/assets/icon.png" width="120" alt="HA-EOS">
</p>

<h1 align="center">HA-EOS</h1>

<p align="center">
  <strong>Akkudoktor-EOS for Home Assistant: set up with a wizard, the plan as entities, battery control.</strong>
</p>

<p align="center">
  <a href="https://github.com/Riza-Aslan/HA-EOS/actions/workflows/ci.yml"><img src="https://github.com/Riza-Aslan/HA-EOS/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="ha_eos/CHANGELOG.md"><img src="https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FRiza-Aslan%2FHA-EOS%2Fmain%2Fha_eos%2Fconfig.yaml&query=%24.version&label=Version&color=0f766e" alt="Version"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Riza-Aslan/HA-EOS?color=0f766e" alt="MIT"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-Add--on%20%2B%20Integration-41BDF5?logo=homeassistant&logoColor=white" alt="Home Assistant">
  <a href="https://github.com/sponsors/Riza-Aslan"><img src="https://img.shields.io/github/sponsors/Riza-Aslan?color=ea4aaa" alt="GitHub Sponsors"></a>
</p>

<p align="center"><a href="README.md">🇩🇪 Deutsch</a> · 🇬🇧 English</p>

[Akkudoktor-EOS](https://github.com/Akkudoktor-EOS/EOS) plans when a home battery should charge,
discharge or rest and when an electric car should charge, based on PV forecast, consumption and
electricity price. HA-EOS wraps EOS, unchanged, in an add-on and builds three things around it:

- **Setup wizard.** You pick sensors from a list that is already filtered. Every field is
  explained, optional steps can be skipped, and a real plan runs at the end.
- **Integration.** A device "HA-EOS" with proper entities: the plan per device, key figures, a
  button to plan now, the car's charge target. It ships inside the add-on, no HACS, no token.
- **Control.** If you want, the plan turns into action: through [evcc](https://evcc.io) or through
  scripts, scenes and switches in Home Assistant. With a dry run and a fallback to normal operation.

> [!NOTE]
> HA-EOS is an independent community project and not part of the Akkudoktor-EOS team.
> All the planning is done by EOS. [More on that, and how to support EOS.](#thanks)

<p align="center">
  <img src=".github/assets/setup-control.png" width="49%" alt="The control step of the wizard">
  <img src=".github/assets/setup-integration.png" width="49%" alt="Setting up the integration">
</p>

The interface follows your browser language (German or English); the screenshots are German.

## Install

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FRiza-Aslan%2FHA-EOS)

1. Click the button, or by hand: **Settings → Add-ons → Add-on Store → ⋮ → Repositories** and
   enter `https://github.com/Riza-Aslan/HA-EOS`.
2. Pick **HA-EOS** in the store and install it. The image is built on your device, which takes
   a few minutes.
3. Start it, switch on "Show in sidebar", open **HA-EOS**.

You need Home Assistant OS or Supervised (add-ons exist only there), amd64 or aarch64.

## Set up

The wizard only asks what fits your system: location, what you have (PV, battery, car), the
details of each, electricity price, and optionally consumption, meters and control. It ends with
a real planning run on your current values. After that **EOSdash**, the interface of EOS, is the
add-on's start page; "Edit setup" brings you back at any time.

The full guide is in the [documentation](ha_eos/DOCS.md) (German).

## The integration

Open **Integration** in the wizard and click through three steps: install, restart Home
Assistant, confirm under *Devices & services*. The add-on places the integration in
`custom_components/ha_eos` itself, keeps it current with every add-on update and announces itself
to Home Assistant. You never enter an address or a token.

| Entity | What it shows or does |
|---|---|
| `sensor.ha_eos_battery1_mode` | What EOS wants from the battery right now, with `next_mode` and `next_change` |
| `sensor.ha_eos_ev1_mode` | The same for the car; `factor` is the share of the charge power |
| `sensor.ha_eos_battery_action` | The plan reduced to one action: `normal`, `hold`, `charge`, `discharge` |
| `sensor.ha_eos_plan_pv`, `_plan_load`, `_plan_grid_import`, `_plan_grid_export` | Sums over the planning horizon in kWh |
| `sensor.ha_eos_plan_costs`, `_plan_revenue` | Planned costs and revenue |
| `sensor.ha_eos_last_plan` | Time of the last plan; attribute `forecast` holds the hourly values for charts |
| `binary_sensor.ha_eos_problem` | On when EOS stops planning; attribute `cause` says why |
| `button.ha_eos_replan` | Plan right now |
| `select.ha_eos_control_stage` | Control: show only, dry run, active |
| `number.ha_eos_ev_target_soc`, `time.ha_eos_ev_ready_by` | The car's charge target and "ready by" |

Entity IDs are the same in every language; names are translated (German and English).

## Control

EOS only plans. In the **Control** step you decide whether the plan turns into action. HA-EOS
reduces the plan to four actions:

| Action | When | EOS mode |
|---|---|---|
| Normal operation | Battery charges from surplus and discharges for consumption | `self_consumption` |
| Hold discharge | Battery should stay full, charging from PV stays allowed | `non_export`, `idle` |
| Charge from the grid | Electricity is cheap enough right now | `forced_charge` |
| Discharge to the grid | Feeding in pays off | `grid_support_export` |

If your battery cannot do an action, HA-EOS takes the next milder one.

- **Through evcc.** Enter the address, done. HA-EOS tells evcc every 30 seconds what is due; evcc
  drives the inverter. In normal operation HA-EOS hands the battery back to evcc entirely.
- **Through Home Assistant.** Pick a script, scene, button or switch per action. The integration
  triggers it when the action changes.

**Three stages:** *show only*, *dry run* (HA-EOS records what it would have done and switches
nothing) and *active*. Start with the dry run.

**When something fails:** a plan older than 20 minutes means normal operation. If the add-on
stops, evcc drops the request by itself after 60 seconds; on the Home Assistant route the
integration triggers normal operation after 10 minutes without the add-on. A state of charge that
suddenly drops to 0 % is held back for two rounds.

## Working with evcc

The split that works: **EOS plans the home battery, evcc carries it out and keeps handling the
car.** Two planners on one wallbox do not get along; leave the car out of the wizard in that case.
evcc has to be able to control your battery ("active battery control", depends on the inverter),
and only one of EOS and evcc's own experimental optimizer should be in charge of it. For a deeper
evcc integration also have a look at [EOS Connect](https://github.com/ohAnd/EOS_connect).

## Status and limits

- **Early.** EOS itself is a release candidate (0.4.0rc6), HA-EOS is at 0.3.0.
- **Tested:** add-on and integration run automatically against stand-ins for EOS, Home Assistant
  and evcc; the image builds and starts in CI. Wizard and planning ran on a real Home Assistant.
- **Not yet tested on real hardware:** switching through evcc, and the integration on a real Home
  Assistant. That is what the dry run is for. Feedback is welcome.
- **No step of their own:** household appliances and heat pump (both configurable in EOSdash).
- **Permissions:** for the integration the add-on maps the Home Assistant configuration folder.
  It writes to `custom_components/ha_eos` only, and only on your click.

Please report bugs and wishes as an [issue](https://github.com/Riza-Aslan/HA-EOS/issues).

## Thanks

HA-EOS is a wrapper. What does the work inside was built by others:

- **[Akkudoktor-EOS](https://github.com/Akkudoktor-EOS/EOS)** by Dr. Andreas Schmitz
  ([Akkudoktor](https://www.youtube.com/@Akkudoktor)) and the EOS team. Forecasts, optimization,
  EOSdash: everything HA-EOS can do, it can do because EOS exists. The add-on uses the official
  image unchanged. Docs: [eos.akkudoktor.net](https://eos.akkudoktor.net), help in the
  [Akkudoktor forum](https://akkudoktor.net/c/akkudoktor-eos/fragen-und-hilfe/85). EOS also ships
  its own Home Assistant add-on, the right place if you want to be closer to its development.
- **[dr-apple/eos-ha](https://github.com/dr-apple/eos-ha)**: the code that reads EOS plans comes
  from there (MIT, see [NOTICE](NOTICE.md)).
- **[evcc](https://evcc.io)** for its open battery control interface and
  **[EOS Connect](https://github.com/ohAnd/EOS_connect)** as a model for working together.

## Support

**EOS first.** If the planning saves you money, it is thanks to the EOS team's work:
[EOS crowdfunding](https://tools.akkudoktor.net/eos/).

If HA-EOS made the setup easier for you on top of that, I am happy about a coffee:

[![GitHub Sponsors](https://img.shields.io/badge/Sponsor-Riza--Aslan-ea4aaa?logo=github-sponsors&logoColor=white)](https://github.com/sponsors/Riza-Aslan)
[![PayPal](https://img.shields.io/badge/PayPal-Donate-00457C?logo=paypal&logoColor=white)](https://www.paypal.com/paypalme/rizaaslan)

Just as valuable: a star, an issue with a precise description, or a pull request.

## License

[MIT](LICENSE). Akkudoktor-EOS is licensed under Apache 2.0, see [NOTICE](NOTICE.md).

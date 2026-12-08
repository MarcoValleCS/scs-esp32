# SCS-ESP32 — BTicino/Legrand SCS lights on an ESP32, without a gateway

[Italiano](README.md) · **English**

[![Software license: MIT](https://img.shields.io/badge/software-MIT-blue.svg)](LICENSE)
[![Hardware license: CERN-OHL-P-2.0](https://img.shields.io/badge/hardware-CERN--OHL--P--2.0-blue.svg)](hardware/LICENSE)
[![Documentation: CC BY 4.0](https://img.shields.io/badge/docs-CC%20BY%204.0-lightgrey.svg)](docs/LICENSE.md)
[![Firmware 0.17.5](https://img.shields.io/badge/firmware-0.17.5-success.svg)](CHANGELOG.md)
[![PlatformIO](https://img.shields.io/badge/PlatformIO-ESP32-orange.svg)](firmware/platformio.ini)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-MQTT-41BDF5.svg)](docs/04-home-assistant.md)
[![PCB SCS-FE1 v3](https://img.shields.io/badge/PCB-SCS--FE1%20v3-red.svg)](hardware/pcb/)
[![CI](https://github.com/MarcoValleCS/scs-esp32/actions/workflows/ci.yml/badge.svg)](https://github.com/MarcoValleCS/scs-esp32/actions/workflows/ci.yml)

Control the lights of a **BTicino / Legrand SCS** installation (LivingLight, LivingNow, Axolute,
MyHOME) by connecting an **ESP32 directly to the two-wire bus** through a small interface board
(**SCS-FE1 v3**), without buying a gateway (MH202, F454, MyHOMEServer). Lights show up in **Home
Assistant** (MQTT) and in **Alexa** (local Hue bridge emulation).

> ⚠️ Hobby project, not affiliated with or endorsed by BTicino/Legrand. The SCS protocol is not
> officially documented: everything comes from public reverse engineering. The bus is ~27 VDC, but
> **230 V** is also present in the cabinets. Read the warnings in [`NOTICE.md`](NOTICE.md) before
> connecting anything.

> The complete documentation is in Italian. This page is a summary; the detailed guides are linked
> in the table below.

## What it does

- **Turns on, off and dims** SCS lights and dimmers from Home Assistant, Alexa, HTTP, USB serial and
  (on boards with Bluetooth) from an Android phone.
- **Reads states from the bus** in real time, including wall button presses, thermostats and the
  doorbell.
- **Learns devices by itself**: press a wall button and the device appears in Home Assistant and
  Alexa; rename it with `name 2.5 Kitchen`.
- **Wall buttons as Home Assistant triggers** (on/off/dim/up/down/stop, double press).
- **Alexa without cloud and without Home Assistant**: the board advertises itself as a Philips Hue
  bridge on the local network.
- **Bus sniffer** (`mon on`, `frames`) and raw frame injection (`raw`) for scenes, groups and load
  control.
- **Self-checks the bus link** (receive and transmit) and reports it in Home Assistant.

## Status: what has actually been tested

Tested on a **real 2003 installation** (E46ADCN, F421 + 3 F412 actuators, ~30 wall buttons, 26
addresses). Details, measurements and dates:
[`docs/13-prove-effettuate.md`](docs/13-prove-effettuate.md).

| ESP32 board | Firmware profile | With PCB v3 | Status |
|---|---|---|---|
| **KinCony KC868-A6 v1.4SP** | 2 (default) | RX + TX, Home Assistant, Alexa | ✅ tested since 25/11/2026 |
| **Seeed XIAO ESP32S3** | 3 (automatic) | RX + TX, Home Assistant, Alexa | ✅ tested since 5/12/2026 |
| KinCony KC868-A4 | 1 | — | ⚪ pinout only, not tested |
| ESP32 DevKit | 0 | — | ⚪ not tested |

| Part | Status |
|---|---|
| **PCB SCS-FE1 v3** | ✅ works (made by JLCPCB); threshold `thr 74` on the test installation |
| PCB SCS-FE1 v2, v1 breadboard front-end | ❌ do not use (`docs/09`) |
| 1-module DIN enclosure (PCB v3 + XIAO) | ⚪ designed, not printed yet |
| Bluetooth to phone | ⚪ compiles, not tested |
| F412 load-control commands | ⚪ usually no A/PL address (`docs/02` §7) |

## How it works

```
 SCS BUS (2 wires, ~27 VDC, not polarised, 9600 bit/s)
    │
 [SCS-FE1 v3]  bridge rectifier → comparator with software threshold + pulse stretching (RX)
    │          MOSFET that loads the bus with 100 Ω for 34 µs per "0" bit (TX)
    │  5 wires: THR (PWM), 3V3, RX, TX, GND
 [ESP32]  ←→  WiFi  ←→  MQTT / Home Assistant · Hue bridge / Alexa · HTTP · serial
```

1. Data travels on the bus at **9600 bit/s, 8N1**. A "0" bit is a **~34 µs pulse** where the bus
   drops by a few volts (only ~2 V on the test installation). Frames are `A8 … A3` with XOR checksum.
2. The PCB compares the bus against a firmware-controlled threshold (`thr auto`), stretches each
   pulse to ~100 µs so the ESP32 UART can read it, and transmits by loading the bus with 100 Ω.
3. The firmware speaks the protocol: commands `A8 <A/PL> 00 12 <state> CK A3`, states `B8`, ack
   `A5`, repeats, waiting for an idle bus.

## Hardware

**PCB SCS-FE1 v3** — 56 × 32 mm, 36 SMD components + 3 connectors, orderable fully assembled from
JLCPCB.

| | |
|---|---|
| Schematic | [`hardware/pcb/schema_scs-fe1_v3.pdf`](hardware/pcb/schema_scs-fe1_v3.pdf) · [SVG](hardware/pcb/schema_scs-fe1_v3.svg) · [PNG](hardware/pcb/schema_scs-fe1_v3.png) |
| How to order it | [`hardware/pcb/README_JLCPCB.md`](hardware/pcb/README_JLCPCB.md) (Gerber in `SCS-FE1_jlcpcb_gerbers.zip`, BOM and CPL) |
| Circuit description and tuning | [`docs/01-hardware.md`](docs/01-hardware.md) §0 |
| Bill of materials | [`hardware/BOM.md`](hardware/BOM.md) |
| Printable DIN enclosure (1 module, PCB + XIAO) | [`hardware/enclosure/`](hardware/enclosure/README.md) |

![SCS-FE1 v3 schematic](hardware/pcb/schema_scs-fe1_v3.png)

| Assembled SCS-FE1 v3 (JLCPCB) | XIAO ESP32S3 with external antenna |
|---|---|
| ![Assembled SCS-FE1 v3](hardware/pcb/foto_scs-fe1_v3.jpg) | ![XIAO ESP32S3 with antenna](docs/img/xiao_esp32s3_antenna.jpg) |

**AMP504** — recessed multiroom node replacing the BTicino filodiffusion amplifier: XIAO ESP32-S3,
PCM5102A DAC and TPA3118D2 amplifier on the existing 24 V, 44 × 52 mm for the BTicino 504 box,
ESPHome firmware with Sendspin for Music Assistant. Designed and verified by calculation, not built
yet: [`hardware/multiroom-amp/`](hardware/multiroom-amp/README.md).

The board is described by Python scripts: `gen_board.py` generates Gerber, BOM and CPL;
`verifica_gerber.py` rebuilds the circuit from the Gerbers; `simula_frontend.py` simulates receive,
transmit and faults; `gen_schematic.py` draws the schematic and checks it against the netlist.

### Wiring (PCB v3 connector J2)

| J2 | Signal | KinCony KC868-A6 | Seeed XIAO ESP32S3 |
|---|---|---|---|
| 1 | THR (threshold, PWM) | GPIO13 (header P17) | D0 (GPIO1) |
| 2 | 3V3 | 3V (header P17) | 3V3 |
| 3 | RX (to ESP32) | GPIO32 ("TEM./HUMI. 1", DATA) | D1 (GPIO2) |
| 4 | TX (from ESP32) | GPIO33 ("TEM./HUMI. 2", DATA) | D3 (GPIO4) |
| 5 | GND | GND | GND |

J1 goes to the two bus wires (polarity does not matter). Guides: [`docs/06`](docs/06-kincony-kc868a6.md)
(A6), [`docs/12`](docs/12-xiao-esp32s3.md) (XIAO).

### Power

The ESP32 is **not** powered from the bus: a step-down on the bus would clamp the signals and WiFi
draws more current than a bus device is allowed to. Use:
- XIAO: a **USB charger** (0.5–1 A), with the USB-C connector coming out of the bottom of the DIN
  enclosure, or a 5 V DIN-rail supply;
- KC868-A6: its **12 V** supply.

The PCB takes 3.3 V from the ESP32 (~5 mA) and only 0.3 mA from the bus. Alternatives without 230 V,
not tested: `docs/12` §5.

## Quick start

1. **Order or build** the v3 PCB (`hardware/pcb/README_JLCPCB.md`).
2. **Flash the firmware**:
   - Arduino IDE: sketch in `firmware_arduino_ide/SCS_ESP32/` (instructions in `ISTRUZIONI.txt`);
   - PlatformIO: `cd firmware` → `pio run -t upload` (A6) or `pio run -e xiao_esp32s3 -t upload` (XIAO);
   - the board profile is selected automatically (XIAO) or in `firmware/include/config.h`
     (`BOARD_PROFILE`).
3. **Wire** J2 as in the table above and J1 to the bus, with the installation powered off.
4. Open the serial monitor (115200) and configure:
   ```
   wifi <network> <password>
   mqtt <broker ip> 1883 <user> <password>
   thr auto
   save
   ```
5. `mon on` and press a wall button: `FRAME A8 …` lines must appear. Then `bustest` (receive and
   transmit) and `send 2 5 on` to switch a light on.
6. In Home Assistant the devices appear by themselves (MQTT discovery); for Alexa: "Alexa, discover
   devices".

Full procedure and troubleshooting:
[`docs/03-messa-in-servizio.md`](docs/03-messa-in-servizio.md) (Italian).

## Documentation

The detailed documentation is in Italian. Start from [`docs/README.md`](docs/README.md).

| Document | Content |
|---|---|
| [`docs/01-hardware.md`](docs/01-hardware.md) | front-end schematic, operation, threshold tuning |
| [`docs/02-protocollo-scs.md`](docs/02-protocollo-scs.md) | SCS protocol: frames, commands, addresses, load control |
| [`docs/03-messa-in-servizio.md`](docs/03-messa-in-servizio.md) | step-by-step commissioning and device inventory |
| [`docs/04-home-assistant.md`](docs/04-home-assistant.md) | MQTT, discovery, REST, serial commands, automations |
| [`docs/05-kincony-kc868a4.md`](docs/05-kincony-kc868a4.md) | KinCony KC868-A4 (not tested) and the F421/F412 case |
| [`docs/06-kincony-kc868a6.md`](docs/06-kincony-kc868a6.md) | KinCony KC868-A6 |
| [`docs/07-revisione-finale.md`](docs/07-revisione-finale.md) | design review (margins, A6 pins) |
| [`docs/08-bluetooth-android.md`](docs/08-bluetooth-android.md) | lights from an Android phone via Bluetooth (not tested) |
| [`docs/10-alexa.md`](docs/10-alexa.md) | Alexa with the emulated Hue bridge |
| [`docs/12-xiao-esp32s3.md`](docs/12-xiao-esp32s3.md) | Seeed XIAO ESP32S3: pins, firmware, power, DIN enclosure |
| [`docs/13-prove-effettuate.md`](docs/13-prove-effettuate.md) | tests on the installation, measurements, boards |
| [`docs/14-satellite-vocale-ble.md`](docs/14-satellite-vocale-ble.md) | "Hey Jarvis" BLE voice satellite on XIAO nRF54L15 Sense (experimental) |
| [`CHANGELOG.md`](CHANGELOG.md) | firmware and hardware versions |

## Repository layout

```
scs-esp32/
├─ README.md · README.en.md · CHANGELOG.md · NOTICE.md · LICENSE (MIT)
├─ CONTRIBUTING.md · SECURITY.md · CODE_OF_CONDUCT.md · ROADMAP.md
├─ .github/                      ← CI, issue and pull-request templates
├─ docs/                         ← documentation (01–15 + index), CC BY 4.0
├─ firmware/                     ← PlatformIO
│  ├─ platformio.ini             ← esp32dev (A6, A4, DevKit) and xiao_esp32s3 environments
│  ├─ include/config.h           ← board profiles, defaults, Bluetooth
│  └─ src/                       ← main.cpp, scs.*, devices.*, hue.*, ble_uart.*
├─ firmware_arduino_ide/         ← the same firmware for Arduino IDE
├─ hardware/                     ← CERN-OHL-P-2.0
│  ├─ pcb/                       ← SCS-FE1 v3
│  ├─ enclosure/                 ← 1-module DIN enclosure (STL, STEP, FreeCAD)
│  └─ multiroom-amp/             ← AMP504 multiroom node
├─ homeassistant/                ← YAML examples
├─ satellite-ble/                ← BLE voice satellite firmware and HA integration
└─ tools/                        ← frame tool, serial console, backtrace decoder, repo checks
```

## Security

The web page, REST API and Hue API have **no authentication**: anyone on the same WiFi can read
states and control the lights. Do not expose the board directly to the Internet. Change the
Bluetooth PIN (`BLE_PASSKEY`), use dedicated MQTT credentials and, if possible, keep the board on a
separate network. Security model, recommendations and how to report a problem:
[`SECURITY.md`](SECURITY.md).

## Contributing

Bug reports, measurements from other installations and pull requests are welcome. Read
[`CONTRIBUTING.md`](CONTRIBUTING.md) before opening an issue; for security issues use
[`SECURITY.md`](SECURITY.md). The roadmap is in [`ROADMAP.md`](ROADMAP.md).

## Other approaches

If you do not want to build hardware: the BTicino **F428/3477** contact interface with an ESP32 and
relays (supported by the manufacturer, requires MyHOME configuration), or a used **gateway** (MH202,
F454) with the official OpenWebNet protocol, supported by Home Assistant and openHAB.

## References

- SCS protocol reverse engineering for Arduino/ESP8266: <https://github.com/salviador/Biticino>
- SCS bus: <https://en.wikipedia.org/wiki/Bus_SCS>
- BTicino F428 contact interface: <https://www.bticino.com/products/bt-f428>
- OpenWebNet in openHAB: <https://www.openhab.org/addons/bindings/openwebnet>

## Licenses

- Software (`firmware/`, `firmware_arduino_ide/`, `tools/`, `homeassistant/`, `satellite-ble/` except the model): **MIT** — [`LICENSE`](LICENSE)
- "Hey Jarvis" model (`satellite-ble/firmware/model/`): **Apache-2.0** — [`LICENSE-Apache-2.0.txt`](satellite-ble/firmware/model/LICENSE-Apache-2.0.txt)
- Hardware (`hardware/`): **CERN-OHL-P-2.0** — [`hardware/LICENSE`](hardware/LICENSE)
- Documentation (`README.md`, `README.en.md`, `docs/` and community files): **CC BY 4.0** — [`docs/LICENSE.md`](docs/LICENSE.md)

Credits, third-party components, trademarks and warnings: [`NOTICE.md`](NOTICE.md).

---

[Italiano](README.md) · **English** · [documentation index](docs/README.md)

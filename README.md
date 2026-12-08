# SCS-ESP32 — luci BTicino SCS con un ESP32, senza gateway

**Italiano** · [English](README.en.md)

[![Licenza software: MIT](https://img.shields.io/badge/software-MIT-blue.svg)](LICENSE)
[![Licenza hardware: CERN-OHL-P-2.0](https://img.shields.io/badge/hardware-CERN--OHL--P--2.0-blue.svg)](hardware/LICENSE)
[![Documentazione: CC BY 4.0](https://img.shields.io/badge/docs-CC%20BY%204.0-lightgrey.svg)](docs/LICENSE.md)
[![Firmware 0.17.5](https://img.shields.io/badge/firmware-0.17.5-success.svg)](CHANGELOG.md)
[![PlatformIO](https://img.shields.io/badge/PlatformIO-ESP32-orange.svg)](firmware/platformio.ini)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-MQTT-41BDF5.svg)](docs/04-home-assistant.md)
[![PCB SCS-FE1 v3](https://img.shields.io/badge/PCB-SCS--FE1%20v3-red.svg)](hardware/pcb/)
[![CI](https://github.com/MarcoValleCS/scs-esp32/actions/workflows/ci.yml/badge.svg)](https://github.com/MarcoValleCS/scs-esp32/actions/workflows/ci.yml)

Controlla le luci di un impianto **BTicino / Legrand SCS** (LivingLight, LivingNow, Axolute, MyHOME)
collegando un **ESP32 direttamente al bus a 2 fili**, con una piccola scheda di interfaccia
(**SCS-FE1 v3**) e senza comprare un gateway (MH202, F454, MyHOMEServer).
Le luci compaiono in **Home Assistant** (MQTT) e in **Alexa** (bridge Hue emulato in rete locale).

> **English** — [full README](README.en.md). DIY interface between a BTicino/Legrand SCS two-wire home-automation bus and an
> ESP32: an open-hardware front-end PCB (SCS-FE1 v3: bridge rectifier, LM393 receiver with software
> threshold, MOSFET pulse transmitter), firmware with Home Assistant MQTT discovery, REST, serial CLI and
> a local Philips Hue bridge emulation for Alexa. Tested on a real 2003 installation with a KinCony
> KC868-A6 and a Seeed XIAO ESP32S3. Documentation is in Italian. Licences: MIT (software),
> CERN-OHL-P-2.0 (hardware), CC BY 4.0 (docs).

> ⚠️ Progetto amatoriale, non affiliato né approvato da BTicino/Legrand. Il protocollo SCS non è
> documentato ufficialmente: tutto viene da reverse engineering pubblico. Il bus è a ~27 Vcc, ma nei
> quadri c'è anche la 230 V. Leggi le [avvertenze](NOTICE.md#avvertenze) prima di collegare qualcosa.

---

## Cosa fa

- **Accende, spegne e regola** luci e dimmer SCS da Home Assistant, Alexa, HTTP, seriale USB e
  (sulle schede con Bluetooth) dal telefono Android.
- **Legge gli stati** dal bus in tempo reale, anche quando premi i pulsanti a muro; legge termosonde e
  campanello.
- **Impara da solo** i dispositivi: premi i pulsanti a muro e compaiono in Home Assistant e in Alexa;
  li rinomini con `name 2.5 Cucina`.
- **Pulsanti a muro come trigger** in Home Assistant (on/off/dim/su/giù/stop, doppia pressione).
- **Alexa senza cloud e senza Home Assistant**: la scheda si presenta come un bridge Philips Hue.
- **Sniffer** del bus (`mon on`, `frames`) e invio di trame grezze (`raw`) per scenari, gruppi,
  controllo carichi.
- **Controlla da sola il collegamento** col bus (ricezione e trasmissione) e lo segnala in Home Assistant.

## Stato: cosa è provato

Provato su **un impianto reale** del 2003 (E46ADCN, F421 + 3 F412, ~30 pulsanti, 26 indirizzi).
Dettagli, misure e date in [`docs/13-prove-effettuate.md`](docs/13-prove-effettuate.md).

| Scheda ESP32 | Profilo | Con la PCB v3 | Stato |
|---|---|---|---|
| **KinCony KC868-A6 v1.4SP** | 2 (default) | RX + TX, Home Assistant, Alexa | ✅ provata dal 25/11/2026 |
| **Seeed XIAO ESP32S3** | 3 (automatico) | RX + TX, Home Assistant, Alexa | ✅ provata dal 5/12/2026 |
| KinCony KC868-A4 | 1 | — | ⚪ solo pinout, non provata |
| ESP32 DevKit | 0 | — | ⚪ non provata |

| Parte | Stato |
|---|---|
| **PCB SCS-FE1 v3** | ✅ funziona (prodotta da JLCPCB); sull'impianto di prova soglia `thr 74` |
| PCB SCS-FE1 v2, front-end v1 su millefori | ❌ non funzionano, non usarle (`docs/09`) |
| Scatola DIN da 1 modulo (PCB v3 + XIAO) | ⚪ disegnata, non ancora stampata |
| Bluetooth verso il telefono | ⚪ compilato, non provato |
| Comandi agli attuatori F412 del controllo carichi | ⚪ di solito non hanno indirizzo A/PL (`docs/02` §7) |

## Come funziona

```
 BUS SCS (2 fili, ~27 Vcc, non polarizzato, 9600 bit/s)
    │
 [SCS-FE1 v3]  ponte raddrizzatore → comparatore con soglia da software + allungamento impulsi (RX)
    │          MOSFET che carica il bus con 100 Ω per 34 µs per ogni bit "0" (TX)
    │  5 fili: THR (PWM), 3V3, RX, TX, GND
 [ESP32]  ←→  WiFi  ←→  MQTT / Home Assistant · bridge Hue / Alexa · HTTP · seriale
```

1. Sul bus i dati viaggiano a **9600 bit/s, 8N1**. Un bit "0" è un **impulso di ~34 µs** in cui il bus
   scende di qualche volt (sull'impianto di prova solo ~2 V). Le trame sono `A8 … A3` con checksum XOR.
2. La PCB confronta il bus con una soglia regolata dal firmware (`thr auto`), allunga ogni impulso a
   ~100 µs perché la UART dell'ESP32 lo legga, e trasmette caricando il bus con 100 Ω.
3. Il firmware parla il protocollo: comandi `A8 <A/PL> 00 12 <stato> CK A3`, stati `B8`, ack `A5`,
   ripetizioni, attesa del bus libero.

## Hardware

**PCB SCS-FE1 v3** — 56 × 32 mm, 36 componenti SMD + 3 connettori, ordinabile già montata su JLCPCB.

| | |
|---|---|
| Schema elettrico | [`hardware/pcb/schema_scs-fe1_v3.pdf`](hardware/pcb/schema_scs-fe1_v3.pdf) · [SVG](hardware/pcb/schema_scs-fe1_v3.svg) · [PNG](hardware/pcb/schema_scs-fe1_v3.png) |
| Come ordinarla | [`hardware/pcb/README_JLCPCB.md`](hardware/pcb/README_JLCPCB.md) (Gerber in `SCS-FE1_jlcpcb_gerbers.zip`, BOM e CPL) |
| Come funziona il circuito, taratura | [`docs/01-hardware.md`](docs/01-hardware.md) §0 |
| Distinta componenti | [`hardware/BOM.md`](hardware/BOM.md) |
| Scatola DIN stampabile (1 modulo, PCB + XIAO) | [`hardware/enclosure/`](hardware/enclosure/README.md) |

![Schema elettrico della PCB SCS-FE1 v3](hardware/pcb/schema_scs-fe1_v3.png)

| PCB SCS-FE1 v3, fronte | PCB SCS-FE1 v3, retro |
|---|---|
| ![PCB SCS-FE1 v3, fronte](hardware/pcb/preview_top.png) | ![PCB SCS-FE1 v3, retro](hardware/pcb/preview_bottom.png) |

| PCB reale, montata da JLCPCB | PCB con i fili di J2 |
|---|---|
| ![PCB SCS-FE1 v3 reale](hardware/pcb/foto_scs-fe1_v3.jpg) | ![PCB con i fili di J2](hardware/pcb/foto_scs-fe1_v3_collegata.jpg) |

| Scatola DIN da 1 modulo (anteprima) | Profilo |
|---|---|
| ![Scatola DIN](hardware/enclosure/anteprima_3d.png) | ![Profilo della scatola](hardware/enclosure/anteprima_profilo.png) |

**AMP504** — nodo multiroom da incasso che sostituisce l'amplificatore della filodiffusione BTicino:
XIAO ESP32-S3, DAC PCM5102A e finale TPA3118D2 sui 24 V esistenti, 44 × 52 mm per la scatola 504,
firmware ESPHome con Sendspin per Music Assistant. Pilota un Dayton PC83-8 (8 Ω) in una
copertura stampata in 3D sulla vecchia scatola BTicino 506E del diffusore, oppure il diffusore
BTicino da 22 Ω.
Disegnata e verificata al calcolo, non ancora provata:
[`hardware/multiroom-amp/`](hardware/multiroom-amp/README.md).

La scheda è descritta da script Python: `gen_board.py` genera Gerber, BOM e CPL;
`verifica_gerber.py` ricostruisce il circuito dai Gerber; `simula_frontend.py` simula ricezione,
trasmissione e guasti; `gen_schematic.py` disegna lo schema e lo confronta con la netlist.

### Collegamenti (J2 della PCB v3)

| J2 | Segnale | KinCony KC868-A6 | Seeed XIAO ESP32S3 |
|---|---|---|---|
| 1 | THR (soglia, PWM) | GPIO13 (header P17) | D0 (GPIO1) |
| 2 | 3V3 | 3V (header P17) | 3V3 |
| 3 | RX (verso l'ESP32) | GPIO32 (porta TEM./HUMI. 1, DATA) | D1 (GPIO2) |
| 4 | TX (dall'ESP32) | GPIO33 (porta TEM./HUMI. 2, DATA) | D3 (GPIO4) |
| 5 | GND | GND | GND |

J1 va ai due fili del bus (polarità indifferente). Guide: [`docs/06`](docs/06-kincony-kc868a6.md) (A6),
[`docs/12`](docs/12-xiao-esp32s3.md) (XIAO).

### Alimentazione

L'ESP32 **non** si alimenta direttamente dal bus: uno step-down attaccato al bus ne schiaccia i segnali
e il WiFi chiede più corrente di quella prevista per un dispositivo di bus. Si usa:
- XIAO: un **caricatore USB** da 0,5–1 A (la USB-C esce dal fondo della scatola DIN), oppure un 5 V da
  guida DIN;
- KC868-A6: il suo alimentatore a **12 V**.

La PCB prende il 3,3 V dall'ESP32 (~5 mA) e dal bus solo 0,3 mA. Alternative senza 230 V, non provate:
`docs/12` §5.

## Quick start

1. **Ordina o costruisci** la PCB v3 (`hardware/pcb/README_JLCPCB.md`).
2. **Carica il firmware**:
   - Arduino IDE: sketch in `firmware_arduino_ide/SCS_ESP32/` (istruzioni in `ISTRUZIONI.txt`);
   - PlatformIO: `cd firmware` → `pio run -t upload` (A6) o `pio run -e xiao_esp32s3 -t upload` (XIAO);
   - il profilo della scheda si sceglie da solo (XIAO) o in `firmware/include/config.h` (`BOARD_PROFILE`).
3. **Collega** J2 come nella tabella sopra e J1 al bus, a impianto spento.
4. Apri il monitor seriale (115200) e configura:
   ```
   wifi <rete> <password>
   mqtt <ip del broker> 1883 <utente> <password>
   thr auto
   save
   ```
5. `mon on` e premi un pulsante a muro: devono comparire le trame `FRAME A8 …`. Poi `bustest`
   (ricezione e trasmissione) e `send 2 5 on` per accendere una luce.
6. In Home Assistant i dispositivi compaiono da soli (MQTT discovery); per Alexa: "Alexa, rileva i
   dispositivi".

Procedura completa e problemi frequenti: [`docs/03-messa-in-servizio.md`](docs/03-messa-in-servizio.md).

## Documentazione

| Documento | Contenuto |
|---|---|
| [`docs/README.md`](docs/README.md) | indice dei documenti e percorso di lettura consigliato |
| [`docs/01-hardware.md`](docs/01-hardware.md) | schema del front-end, funzionamento, taratura della soglia |
| [`docs/02-protocollo-scs.md`](docs/02-protocollo-scs.md) | il protocollo SCS: trame, comandi, indirizzi, controllo carichi |
| [`docs/03-messa-in-servizio.md`](docs/03-messa-in-servizio.md) | collaudo passo passo e censimento dei dispositivi |
| [`docs/04-home-assistant.md`](docs/04-home-assistant.md) | MQTT, discovery, REST, comandi seriali, automazioni |
| [`docs/05-kincony-kc868a4.md`](docs/05-kincony-kc868a4.md) | KinCony KC868-A4 (non provata) e il caso F421/F412 |
| [`docs/06-kincony-kc868a6.md`](docs/06-kincony-kc868a6.md) | KinCony KC868-A6 |
| [`docs/07-revisione-finale.md`](docs/07-revisione-finale.md) | revisione di progetto (margini, pin della A6) |
| [`docs/08-bluetooth-android.md`](docs/08-bluetooth-android.md) | luci dal telefono via Bluetooth (non provato) |
| [`docs/09-verifica-completa.md`](docs/09-verifica-completa.md) | verifiche di novembre 2026: difetti della v2 e correzioni |
| [`docs/10-alexa.md`](docs/10-alexa.md) | Alexa con il bridge Hue emulato |
| [`docs/11-home-assistant-su-portatile.md`](docs/11-home-assistant-su-portatile.md) | Home Assistant OS su un vecchio portatile |
| [`docs/12-xiao-esp32s3.md`](docs/12-xiao-esp32s3.md) | Seeed XIAO ESP32S3: pin, firmware, alimentazione, guida DIN |
| [`docs/13-prove-effettuate.md`](docs/13-prove-effettuate.md) | prove sull'impianto, misure, schede provate |
| [`docs/14-satellite-vocale-ble.md`](docs/14-satellite-vocale-ble.md) | satellite vocale "Hey Jarvis" su XIAO nRF54L15 Sense via Bluetooth LE (sperimentale) |
| [`docs/15-pubblicazione-github.md`](docs/15-pubblicazione-github.md) | come pubblicare e mantenere il repository su GitHub |
| [`CHANGELOG.md`](CHANGELOG.md) | versioni del firmware e dell'hardware |

## Struttura del repository

```
scs-esp32/
├─ README.md · README.en.md · CHANGELOG.md · NOTICE.md (licenze, crediti, marchi) · LICENSE (MIT)
├─ CONTRIBUTING.md · SECURITY.md · CODE_OF_CONDUCT.md · ROADMAP.md
├─ .github/                      ← CI (GitHub Actions), template issue e pull request
├─ docs/                         ← documentazione (01–15 + indice), licenza CC BY 4.0
├─ firmware/                     ← PlatformIO
│  ├─ README.md                  ← come compilare e caricare
│  ├─ platformio.ini             ← ambienti esp32dev (A6, A4, DevKit) e xiao_esp32s3
│  ├─ include/config.h           ← profili delle schede, default, Bluetooth
│  └─ src/                       ← main.cpp, scs.*, devices.*, hue.*, ble_uart.*
├─ firmware_arduino_ide/         ← lo stesso firmware per Arduino IDE (aggiorna.ps1 lo copia da firmware/)
├─ hardware/                     ← licenza CERN-OHL-P-2.0
│  ├─ README.md · BOM.md
│  ├─ pcb/                       ← PCB SCS-FE1 v3
│  │  ├─ schema_scs-fe1_v3.*     ← schema elettrico (PDF, SVG, PNG)
│  │  ├─ README_JLCPCB.md        ← come ordinarla e controllare l'anteprima
│  │  ├─ SCS-FE1_jlcpcb_gerbers.zip, gerber/, jlc_bom*.csv, jlc_cpl*.csv
│  │  ├─ gen_board.py            ← sorgente della scheda (Gerber, BOM, CPL, controlli)
│  │  ├─ gen_schematic.py        ← schema elettrico, controllato contro la netlist
│  │  ├─ verifica_gerber.py · simula_frontend.py · pin1_check.py
│  │  ├─ footprints/ · libraries/ ← footprint KiCad e JLC (vedi NOTICE.md)
│  │  └─ preview_*.png · verifica_*.png
│  ├─ enclosure/                 ← scatola DIN da 1 modulo (STL, STEP, FreeCAD + sorgente Python)
│  └─ multiroom-amp/             ← AMP504: nodo multiroom per la scatola 504 (Gerber, BOM, CPL, ESPHome)
├─ homeassistant/                ← esempi YAML e note per Home Assistant
├─ satellite-ble/                ← satellite vocale BLE: firmware nRF54L15, integrazione HA, prova dal PC
└─ tools/                        ← scs_tool.py, console_seriale.ps1, decodifica_backtrace.ps1, check_repo.py
```

## Sicurezza

La pagina web, l'API REST e l'API Hue **non hanno autenticazione**: chi è nella stessa rete WiFi può
leggere gli stati e comandare le luci. Non esporre la scheda direttamente su Internet. Cambia il PIN
Bluetooth (`BLE_PASSKEY`), usa credenziali MQTT dedicate e, se puoi, tieni la scheda su una rete
separata. Modello di sicurezza, raccomandazioni e come segnalare un problema: [`SECURITY.md`](SECURITY.md).

## Contribuire

Segnalazioni, misure su altri impianti e pull request sono benvenute. Prima di aprire una issue leggi
[`CONTRIBUTING.md`](CONTRIBUTING.md); per i problemi di sicurezza usa [`SECURITY.md`](SECURITY.md).
Le idee e le cose ancora da provare sono in [`ROADMAP.md`](ROADMAP.md).

## Altre strade

Se non vuoi costruire hardware: l'interfaccia contatti BTicino **F428/3477** con un ESP32 a relè
(previsto dal produttore, serve la configurazione MyHOME), oppure un **gateway** usato (MH202, F454) con
il protocollo ufficiale OpenWebNet, supportato da Home Assistant e openHAB.

## Riferimenti

- Reverse engineering del protocollo SCS per Arduino/ESP8266: <https://github.com/salviador/Biticino>
- Bus SCS: <https://en.wikipedia.org/wiki/Bus_SCS>
- Interfaccia contatti BTicino F428: <https://www.bticino.com/products/bt-f428>
- OpenWebNet in openHAB: <https://www.openhab.org/addons/bindings/openwebnet>

## Licenze

- Software (`firmware/`, `firmware_arduino_ide/`, `tools/`, `homeassistant/`, `satellite-ble/` escluso il modello): **MIT** — [`LICENSE`](LICENSE)
- Modello "Hey Jarvis" (`satellite-ble/firmware/model/`): **Apache-2.0** — [`LICENSE-Apache-2.0.txt`](satellite-ble/firmware/model/LICENSE-Apache-2.0.txt)
- Hardware (`hardware/`): **CERN-OHL-P-2.0** — [`hardware/LICENSE`](hardware/LICENSE)
- Documentazione (`README.md`, `README.en.md`, `docs/` e file di comunità): **CC BY 4.0** — [`docs/LICENSE.md`](docs/LICENSE.md)

Crediti, componenti di terze parti, marchi e avvertenze: [`NOTICE.md`](NOTICE.md).

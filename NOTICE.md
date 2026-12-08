# Licenze, crediti e avvertenze

## Licenze

| Parte | Licenza | File |
|---|---|---|
| Software: `firmware/`, `firmware_arduino_ide/`, `tools/`, `homeassistant/`, `satellite-ble/` (escluso il modello qui sotto) | **MIT** | [`LICENSE`](LICENSE) |
| Modello "Hey Jarvis": `satellite-ble/firmware/model/` | **Apache-2.0** (da esphome/micro-wake-word-models, autore Kevin Ahrendt) | [`satellite-ble/firmware/model/LICENSE-Apache-2.0.txt`](satellite-ble/firmware/model/LICENSE-Apache-2.0.txt) |
| Hardware: `hardware/` (PCB SCS-FE1 v3, schema, Gerber, BOM, scatola DIN e gli script che li generano) | **CERN-OHL-P-2.0** (CERN Open Hardware Licence v2, permissiva) | [`hardware/LICENSE`](hardware/LICENSE) |
| Documentazione: `README.md`, `README.en.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `ROADMAP.md`, `docs/`, immagini | **CC BY 4.0** | [`docs/LICENSE.md`](docs/LICENSE.md) |

Sono tre licenze permissive: puoi usare, modificare, produrre e vendere quello che trovi qui, anche
per scopi commerciali, a patto di mantenere l'avviso di copyright e la licenza (per l'hardware: le
note di licenza nei file sorgente e nei file di produzione).

## Crediti

- **salviador/Biticino** (<https://github.com/salviador/Biticino>): reverse engineering del protocollo
  SCS per Arduino/ESP8266. Da lì vengono la struttura delle trame, i comandi luce/dimmer/serranda, la
  ripetizione e l'ack. Questo repository non contiene codice copiato da quel progetto: il firmware è
  scritto da zero.
- Community e documentazione pubblica sul bus SCS (pagina Wikipedia "Bus SCS", forum, misure del
  livello fisico pubblicate dal progetto SCSGate) per livelli elettrici e indirizzamento.

## Componenti di terze parti inclusi

| Cartella | Origine | Licenza |
|---|---|---|
| `hardware/pcb/footprints/` | librerie ufficiali KiCad (`kicad-footprints`) | CC-BY-SA 4.0 con l'eccezione KiCad: i progetti che li usano e i file generati (Gerber ecc.) **non** sono vincolati dalla CC-BY-SA |
| `hardware/pcb/libraries/footprints/JLC-MCP.pretty/` | footprint della libreria LCSC/EasyEDA, convertiti in formato KiCad | restano soggetti ai termini di LCSC/EasyEDA; servono solo a controllare l'orientamento dei componenti rispetto al montaggio JLCPCB |

## Dipendenze (non incluse, si installano a parte)

- Firmware: core Arduino per ESP32 di Espressif (LGPL-2.1), **PubSubClient** di Nick O'Leary (MIT).
- Script Python: `schemdraw` (MIT), `matplotlib`, `numpy`, `manifold3d` (Apache-2.0).
- Satellite vocale BLE: Zephyr RTOS (Apache-2.0), nRF Connect SDK di Nordic (LicenseRef-Nordic-5-Clause),
  TensorFlow Lite Micro con il suo microfrontend e KissFFT (Apache-2.0 / BSD-3-Clause), CMSIS-NN
  (Apache-2.0); per la prova dal PC `bleak` (MIT).

## Marchi

BTicino, Legrand, SCS, MyHOME, LivingLight, LivingNow e Axolute sono marchi dei rispettivi proprietari.
Philips Hue è un marchio di Signify. Amazon, Alexa ed Echo sono marchi di Amazon.com, Inc. o delle sue
affiliate. KinCony, Seeed e XIAO sono marchi dei rispettivi produttori. Sono citati solo per indicare la
compatibilità: **questo progetto non è affiliato, approvato o sostenuto da nessuna di queste aziende**.
Il bridge Hue del firmware è un'emulazione per l'uso in rete locale con i propri dispositivi.

## Avvertenze

- Progetto amatoriale. Il protocollo SCS non è documentato ufficialmente: tutto viene da reverse
  engineering pubblico, fatto per l'interoperabilità con il proprio impianto.
- Il bus SCS è a bassissima tensione di sicurezza (SELV, ~27 Vcc), ma nei quadri e nelle scatole c'è
  anche la **230 V**: lavora a impianto spento e, se non sei pratico, fatti aiutare da un elettricista.
- Un dispositivo autocostruito sul bus può disturbare l'impianto. Il materiale è fornito **"così
  com'è", senza garanzia** (vedi le licenze): lo usi sul tuo impianto e a tuo rischio.
- Non è un prodotto certificato: non va venduto come tale.

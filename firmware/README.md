# Firmware (PlatformIO)

Firmware unico per **KinCony KC868-A6**, **Seeed XIAO ESP32S3**, KC868-A4 e ESP32 DevKit. Il profilo
della scheda si sceglie da solo in `include/config.h` (XIAO) o con `BOARD_PROFILE` / l'ambiente
PlatformIO.

## Compilare e caricare

```bash
pio run -e esp32dev                 # KC868-A6, A4, DevKit (profilo 2 di default)
pio run -e xiao_esp32s3             # Seeed XIAO ESP32S3 (profilo 3)
pio run -e esp32dev -t upload       # carica sulla scheda collegata
pio device monitor -b 115200
```

La prima compilazione scarica la toolchain Espressif (alcune centinaia di MB). La CI di GitHub compila
entrambi gli ambienti a ogni push.

## Struttura

| File | Contenuto |
|---|---|
| `platformio.ini` | ambienti `esp32dev` e `xiao_esp32s3`, partizioni, dipendenze |
| `include/config.h` | profili scheda, pin, WiFi/MQTT di default, BLE, Alexa, apprendimento dispositivi |
| `src/main.cpp` | setup, loop, CLI seriale, WiFi, MQTT, REST, pagina web |
| `src/scs.cpp` / `scs.h` | livello fisico e protocollo SCS: ricezione, trasmissione, trame |
| `src/devices.cpp` / `devices.h` | elenco dispositivi, apprendimento, nomi, tipi |
| `src/hue.cpp` / `hue.h` | bridge Philips Hue emulato per Alexa (SSDP + API) |
| `src/ble_uart.cpp` / `ble_uart.h` | Bluetooth LE (Nordic UART) per i comandi da telefono |

## Configurazione

I valori in `config.h` sono **default**: WiFi, MQTT e ID si possono impostare dal monitor seriale e
salvare in NVS:

```
wifi <rete> [password]
mqtt <host> [porta] [utente] [password]
id <nome>
thr auto
save
```

`help` elenca tutti i comandi. La procedura completa è in
[`docs/03-messa-in-servizio.md`](../docs/03-messa-in-servizio.md); i comandi e i topic MQTT in
[`docs/04-home-assistant-scs.md`](../docs/04-home-assistant-scs.md).

## Arduino IDE

Lo stesso firmware è pronto anche come sketch in
[`../firmware_arduino_ide/SCS_ESP32/`](../firmware_arduino_ide/SCS_ESP32/). Dopo una modifica qui,
rilancia `../firmware_arduino_ide/aggiorna.ps1`: i due alberi devono restare identici (lo controlla
`tools/check_repo.py`).

## Versioni

La versione è `FW_VERSION` in `include/config.h`. Quando la cambi, aggiorna anche il
[`CHANGELOG.md`](../CHANGELOG.md) e il badge del README.

# Documentazione

Licenza **CC BY 4.0** ([`LICENSE.md`](LICENSE.md)). I documenti sono in italiano; il README principale
ha una versione inglese in [`../README.en.md`](../README.en.md).

| Documento | Contenuto |
|---|---|
| [`01-hardware.md`](01-hardware.md) | schema del front-end, funzionamento, taratura della soglia |
| [`02-protocollo-scs.md`](02-protocollo-scs.md) | il protocollo SCS: trame, comandi, indirizzi, controllo carichi |
| [`03-messa-in-servizio.md`](03-messa-in-servizio.md) | collaudo passo passo e censimento dei dispositivi |
| [`04-home-assistant.md`](04-home-assistant.md) | MQTT, discovery, REST, comandi seriali, automazioni |
| [`05-kincony-kc868a4.md`](05-kincony-kc868a4.md) | KinCony KC868-A4 (non provata) e il caso F421/F412 |
| [`06-kincony-kc868a6.md`](06-kincony-kc868a6.md) | KinCony KC868-A6 |
| [`07-revisione-finale.md`](07-revisione-finale.md) | revisione di progetto (margini, pin della A6) |
| [`08-bluetooth-android.md`](08-bluetooth-android.md) | luci dal telefono via Bluetooth (non provato) |
| [`09-verifica-completa.md`](09-verifica-completa.md) | verifiche di novembre 2026: difetti della v2 e correzioni |
| [`10-alexa.md`](10-alexa.md) | Alexa con il bridge Hue emulato |
| [`11-home-assistant-su-portatile.md`](11-home-assistant-su-portatile.md) | Home Assistant OS su un vecchio portatile |
| [`12-xiao-esp32s3.md`](12-xiao-esp32s3.md) | Seeed XIAO ESP32S3: pin, firmware, alimentazione, guida DIN |
| [`13-prove-effettuate.md`](13-prove-effettuate.md) | prove sull'impianto, misure, schede provate |
| [`14-satellite-vocale-ble.md`](14-satellite-vocale-ble.md) | satellite vocale "Hey Jarvis" su XIAO nRF54L15 Sense via Bluetooth LE |
| [`15-pubblicazione-github.md`](15-pubblicazione-github.md) | come pubblicare e mantenere il repository su GitHub |

## Da dove iniziare

- **Vuoi capire se fa per te?** Leggi il [README principale](../README.md) e
  [`13-prove-effettuate.md`](13-prove-effettuate.md).
- **Devi costruire l'hardware?** [`01-hardware.md`](01-hardware.md) e
  [`../hardware/pcb/README_JLCPCB.md`](../hardware/pcb/README_JLCPCB.md).
- **Hai la scheda pronta?** [`03-messa-in-servizio.md`](03-messa-in-servizio.md).
- **Vuoi integrarla in Home Assistant?** [`04-home-assistant.md`](04-home-assistant.md).

## Legenda

✅ provato su un impianto reale · 🧪 verificato solo su file o in simulazione · ⚪ non provato ·
❌ non funziona.

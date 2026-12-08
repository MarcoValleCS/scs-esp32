# Satellite vocale Bluetooth LE

Seeed XIAO nRF54L15 Sense che riconosce **"Hey Jarvis"** da sola e manda la frase via Bluetooth LE
all'adattatore di Home Assistant, dove una pipeline Assist locale la esegue.

| Cartella | Contenuto |
|---|---|
| [`firmware/`](firmware/) | firmware Zephyr / nRF Connect SDK 3.4.3 (`build.ps1 -Flash`) |
| [`homeassistant/custom_components/ble_voice_satellite/`](homeassistant/custom_components/ble_voice_satellite/) | integrazione per Home Assistant |
| [`tools/prova_ble.py`](tools/prova_ble.py) | prova dal PC senza Home Assistant (salva le frasi in WAV) |

Istruzioni, protocollo e stato delle prove: [`docs/14-satellite-vocale-ble.md`](../docs/14-satellite-vocale-ble.md).

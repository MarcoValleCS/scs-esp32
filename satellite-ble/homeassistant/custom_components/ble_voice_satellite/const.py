"""Costanti del satellite vocale BLE (devono coincidere con il firmware)."""

DOMAIN = "ble_voice_satellite"

# Servizio GATT del satellite (vedi firmware/src/ble.c)
SERVICE_UUID = "7a1e0001-5c3b-4d6e-9f10-6a7b8c9d0e1f"
AUDIO_CHAR_UUID = "7a1e0002-5c3b-4d6e-9f10-6a7b8c9d0e1f"  # notify: audio ADPCM
CTRL_CHAR_UUID = "7a1e0003-5c3b-4d6e-9f10-6a7b8c9d0e1f"  # write + notify: comandi

# Satellite -> Home Assistant (notifiche su CTRL)
EVT_WAKE = 0x01  # [0x01, indice parola, probabilita 0-255]: parte lo streaming audio
EVT_AUDIO_END = 0x02  # [0x02, motivo]: 0 richiesto, 1 tempo scaduto, 2 tasto, 3 nessun client
EVT_HELLO = 0x03  # [0x03, versione protocollo, fw major, fw minor, fw patch]

# Home Assistant -> satellite (scrittura su CTRL)
CMD_STOP_AUDIO = 0x10
CMD_START_AUDIO = 0x11  # avvia lo streaming senza parola di attivazione
CMD_STATE = 0x12  # [0x12, stato] per il LED

STATE_IDLE = 0
STATE_LISTENING = 1
STATE_PROCESSING = 2
STATE_RESPONDING = 3
STATE_ERROR = 4

WAKE_WORDS = {0: ("hey_jarvis", "Hey Jarvis")}

PROTOCOL_VERSION = 1
SAMPLE_RATE = 16000

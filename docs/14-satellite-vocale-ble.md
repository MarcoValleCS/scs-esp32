# 14 — Satellite vocale Bluetooth LE (XIAO nRF54L15 Sense)

Un microfono da 2 cm per comandare le luci con la voce da Home Assistant, **senza Wi-Fi e senza
cloud**: la Seeed XIAO nRF54L15 Sense ascolta in continuazione la parola **"Hey Jarvis"**, la
riconosce da sola e solo dopo manda la frase via **Bluetooth LE** all'adattatore Bluetooth del
computer di Home Assistant. Home Assistant la trascrive (Speech-to-Phrase, in locale) ed esegue il
comando: *"Hey Jarvis… accendi corridoio"*.

Cartella: [`satellite-ble/`](../satellite-ble/)

```
 [XIAO nRF54L15 Sense]                         [Home Assistant]
  microfono PDM 16 kHz                          adattatore Bluetooth (BlueZ)
   │                                             │
   ├─ microWakeWord "hey_jarvis" (TFLite Micro)  │
   │   sempre acceso, 2,6 ms ogni 30 ms          │
   │                                             │
   └─ dopo la parola: audio IMA ADPCM ──BLE───►  integrazione ble_voice_satellite
      64 kbit/s, max 8 s                          │ decodifica → PCM 16 kHz
      ◄── stato per il LED, stop ───────────────  └► pipeline Assist: STT → intento
```

## 1. Cosa serve

| Cosa | Note |
|---|---|
| Seeed **XIAO nRF54L15 Sense** | quella "Sense" ha il microfono PDM; la normale no |
| Cavo USB-C | per caricare il firmware; poi basta un alimentatore USB |
| Home Assistant con **Bluetooth** funzionante | integrazione Bluetooth già configurata (adattatore interno o chiavetta USB) |
| Speech-to-Phrase | componente aggiuntivo Wyoming, trascrive in italiano i comandi della casa |

### Portata: il punto debole

L'adattatore Bluetooth deve **sentire bene** la XIAO: serve un segnale migliore di circa −90 dBm
(lo vedi in *Impostazioni → Dispositivi e servizi → Bluetooth → Monitor degli annunci*). Il firmware
trasmette già alla potenza massima del chip (+8 dBm) e resta sul PHY a 1 Mbit/s, il più
sensibile, ma l'antenna di un portatile in un'altra stanza non basta: nella prova a −98/−100 dBm HA
vedeva gli annunci solo a tratti e il collegamento cadeva per timeout. Per stanze lontane serve una
chiavetta Bluetooth USB su prolunga, oppure un'altra soluzione (il satellite Wi-Fi con ESP32-S3 non
ha questo problema).

## 2. Firmware

### Ambiente (Windows, una volta sola)

1. **nrfutil** di Nordic in una cartella senza spazi, es. `C:\ncs-tools\nrfutil.exe`, poi:
   ```powershell
   C:\ncs-tools\nrfutil.exe install sdk-manager
   C:\ncs-tools\nrfutil.exe sdk-manager install --ncs-version v3.4.3
   ```
   L'SDK finisce in `C:\ncs\v3.4.3` e la toolchain (CMake, Ninja, compilatore, Python, pyOCD)
   viene gestita da nrfutil.
2. **TensorFlow Lite Micro** come modulo Zephyr, alla stessa revisione che Zephyr dichiara in
   `submanifests/optional.yaml`:
   ```powershell
   git clone https://github.com/zephyrproject-rtos/tflite-micro.git C:\ncs-extra\tflite-micro
   git -C C:\ncs-extra\tflite-micro checkout fcc760af130f3a595b5802cdebcc77461e54f382
   ```

### Compilare e caricare

```powershell
cd satellite-ble\firmware
.\build.ps1 -Flash
```

- `build.ps1` copia i sorgenti in `%LOCALAPPDATA%\satellite-ble-fw` (Zephyr non accetta percorsi con
  spazi), carica l'ambiente della toolchain e lancia `west build` per
  `xiao_nrf54l15/nrf54l15/cpuapp`.
- `-Flash` carica con **pyOCD** (`-t nrf54l`) attraverso il CMSIS-DAP che la XIAO ha a bordo: non
  servono J-Link né OpenOCD. `-Pristine` ricompila da zero. I percorsi si cambiano con
  `-NcsRoot`, `-Nrfutil`, `-TflmDir`.
- Il log esce sulla porta COM del CMSIS-DAP a 115200 baud; ogni 10 s una riga con picco/rms del
  microfono, inferenze, tempo medio e massimo, probabilità massima e connessioni.

Occupazione: ~340 KB di flash su 1,5 MB, ~110 KB di RAM su 256 KB.

### Come funziona

| Parte | File | Dettagli |
|---|---|---|
| Microfono | `src/main.c` | PDM a 16 kHz / 16 bit, blocchi da 10 ms, filtro anti-continua |
| Parola di attivazione | `src/wakeword.cc` | microfrontend TFLite (40 canali, finestra 30 ms, passo 10 ms) e modello `hey_jarvis` v2 in streaming; soglia 0,97 su 5 inferenze; arena 32 KB; kernel CMSIS-NN |
| Audio verso HA | `src/main.c`, `src/adpcm.c` | guadagno automatico (fino a ×24), IMA ADPCM 4 bit; ogni pacchetto porta lo stato del codec e si decodifica da solo |
| Bluetooth | `src/ble.c` | periferica, fino a 2 centrali, MTU 247, pacchetti da 251 byte, intervallo 15–30 ms, +8 dBm |
| LED | `src/main.c` | lampo ogni 2 s = nessuno collegato; acceso = ascolto; lampeggio = elaborazione; 2 lampi = fatto; 5 lampi rapidi = errore |
| Tasto | `src/main.c` | avvia l'ascolto senza dire la parola |

Il guadagno di partenza e quello massimo si cambiano in `prj.conf` con `CONFIG_SAT_AGC_START_GAIN` e
`CONFIG_SAT_AGC_MAX_GAIN`.

### Protocollo GATT

Servizio `7a1e0001-5c3b-4d6e-9f10-6a7b8c9d0e1f`.

| Caratteristica | UUID | Proprietà | Contenuto |
|---|---|---|---|
| AUDIO | `7a1e0002-…` | notify | `[seq, predittore int16 LE, indice]` + campioni ADPCM (nibble basso per primo); 240 byte = 480 campioni = 30 ms |
| CTRL | `7a1e0003-…` | read, write, notify | eventi e comandi qui sotto; la lettura restituisce HELLO |

| Dal satellite | Byte |
|---|---|
| WAKE | `01 indice probabilità` (indice `FF` = tasto o comando START): da qui parte l'audio |
| AUDIO_END | `02 motivo` (0 richiesto, 1 tempo scaduto 8 s, 2 tasto, 3 nessun client) |
| HELLO | `03 protocollo major minor patch` |

| Verso il satellite | Byte |
|---|---|
| STOP | `10` |
| START | `11` (ascolto senza parola) |
| STATE | `12 stato` per il LED: 0 riposo, 1 ascolto, 2 elaborazione, 3 fatto, 4 errore |

### Prova senza Home Assistant

`satellite-ble/tools/prova_ble.py` (Python con `bleak`) si collega dal PC, stampa gli eventi e
salva ogni frase in `frase_N.wav`:

```powershell
pip install bleak
python satellite-ble\tools\prova_ble.py --minutes 5
python satellite-ble\tools\prova_ble.py --ptt 4      # ascolto per 4 s senza parola
```

## 3. Home Assistant

### Integrazione

1. Copia `satellite-ble/homeassistant/custom_components/ble_voice_satellite` in
   `/config/custom_components/` (con il componente aggiuntivo *File editor*, Samba o SSH).
2. Riavvia Home Assistant.
3. Se l'adattatore sente la XIAO compare **"Satellite BLE" rilevato**: conferma. Altrimenti
   *Aggiungi integrazione → BLE Voice Satellite* e scegli dall'elenco.

Nascono un dispositivo "Satellite BLE" e tre entità:

| Entità | A cosa serve |
|---|---|
| `assist_satellite.satellite_ble` | il satellite (non disponibile quando non è collegato) |
| `select.satellite_ble_assistente` | quale assistente (pipeline) usare; "Preferito" segue quello predefinito |
| `select.satellite_ble_rilevamento_fine_frase` | quanto silenzio aspettare prima di chiudere la frase |

L'integrazione tiene aperto il collegamento e lo riapre da sola quando cade (attesa da 2 s fino a
60 s). La pipeline parte dalla trascrizione e si ferma all'intento: il satellite non ha
altoparlante, la risposta si vede dal LED.

### Assistente in italiano

- Componente aggiuntivo **Speech-to-Phrase**, poi *Impostazioni → Assistenti vocali → assistente
  preferito → Riconoscimento vocale: Speech-to-Phrase, lingua italiano*. Conosce i nomi di aree ed
  entità esposte: "accendi corridoio", "spegni luce cucina".
- Le luci devono essere **esposte ad Assist**. Se il nome dell'entità è lungo, aggiungi un alias
  corto (es. *corridoio*) nelle impostazioni dell'entità, sezione *Assistenti vocali*.

### Log

```yaml
logger:
  logs:
    custom_components.ble_voice_satellite: debug
    bleak_retry_connector: debug
```

Con `debug` si vedono i tentativi di collegamento, la frase capita ("ho capito …") e i pacchetti
audio persi a ogni frase.

## 4. Stato delle prove

| Prova | Esito |
|---|---|
| Riconoscimento "Hey Jarvis" sulla XIAO (voce sintetica dal PC) | ✅ 4 su 4, probabilità 251–254/255; 2,6 ms per inferenza |
| Audio via BLE verso il PC (`prova_ble.py`) | ✅ 0 pacchetti persi, MTU 247, audio pulito |
| Integrazione in Home Assistant (rilevamento, entità, ricollegamento) | ✅ |
| Collegamento con l'adattatore interno del portatile di HA, XIAO in un'altra stanza | ❌ −98/−100 dBm: cade per timeout di supervisione |
| Comando completo "Hey Jarvis, accendi corridoio" | ⏳ da fare con la XIAO vicina all'adattatore |

## 5. Licenze

Codice del satellite: MIT, come il resto del software. Il modello `hey_jarvis.tflite` viene da
[esphome/micro-wake-word-models](https://github.com/esphome/micro-wake-word-models) (autore Kevin
Ahrendt, Apache-2.0); TensorFlow Lite Micro è Apache-2.0, Zephyr è Apache-2.0, l'nRF Connect SDK
è sotto licenza Nordic 5-Clause. Vedi [`NOTICE.md`](../NOTICE.md).

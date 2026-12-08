# 03 — Messa in servizio passo-passo

Questa procedura è pensata per **non avere mai sorprese**: prima si ascolta, poi si misura, solo
alla fine si trasmette. Ogni fase ha un criterio di "OK, vai avanti".

## Fase 0 — Sicurezza e preparazione

- Procura: ESP32 + front-end (anche solo la parte RX per iniziare), alimentatore USB, cavetti, multimetro.
- **Individua l'alimentatore del BUS SCS** nel quadro: deve essere facile spegnerlo in ogni momento.
- Lavora sul bus **SELV** con impianto sicuro: non toccare conduttori 230 V. Se hai dubbi, chiama un elettricista.
- Tieni il front-end in una scatolina isolante; segna i fili BUS.

## Fase 1 — Front-end solo in ricezione

1. Monta solo: ponte D1, partitore R1/R2, confronto LM393, soglia (v2: R13/R14 + C5, o v1: trimmer), R5/R6/R7, condensatori, TVS.
   **Niente Q1/Q2/D2/Re/R8/R9/R10** (sezione TX assente).
2. Collega l'uscita RX del front-end al tuo "ricevitore" (a scelta):
   - **lettore USB-UART** sul PC (consigliato per il primo collaudo → vedi Fase 1b), oppure
   - **ESP32 / KinCony KC868-A4**: RX→GPIO16 (profilo DevKit) / socket 433 "RX" (GPIO19, profilo A4).
   Collega anche 3V3→Vcc del front-end e GND comune; morsettiera BUS ai due fili del bus (polarità indifferente).
3. Alimenta il front-end (3,3 V) e il ricevitore.

## Fase 1b — Collaudo del front-end con il lettore USB-UART (consigliata)

Hai un adattatore USB-UART: usiamolo per validare **il front-end senza ESP32**.

1. Alimenta il front-end con il 3,3 V del lettore (se disponibile) o con un alimentatorino: GND in comune.
2. Collega l'uscita RX del front-end (OUT del comparatore) al pin **RX del lettore**.
3. Da PC (richiede pyserial: `pip install pyserial`):
   ```
   python tools/scs_tool.py sniff COM5
   ```
   (COM5 = porta del tuo lettore; 9600 8N1 impostato automaticamente dal tool)
4. Premi un pulsante a muro del tuo impianto: devono comparire **trame `A8 ... A3` con checksum OK**.
   - niente → regola la soglia (`docs/01` §5): v2 `thr <0..100>`, v1 trimmer;
   - "spazzatura"/KO → soglia al limite: regola la soglia più fine.
5. (Solo successivamente) prova del **pilotaggio dal PC**: collega il **TX del lettore** all'ingresso TX
   del front-end (al posto del GPIO della scheda) e invia una trama di prova:
   ```
   python tools/scs_tool.py send COM5 "A8 25 00 12 00 37 A3" --repeat 3 --gap 0.5
   ```
   Se il relè/la luce reagisce, il front-end è a posto: puoi passare all'ESP32.

## Fase 2 — Firmware e primo ascolto

1. Installa [PlatformIO](https://platformio.org/) (VS Code) e apri la cartella `firmware/`.
2. Compila e carica:
   ```
   pio run -t upload
   pio device monitor -b 115200
   ```
   > Su **KinCony KC868-A6 v1.4SP** i pin sono già configurati (`config.h`, `BOARD_PROFILE 2`):
   > vedi `docs/06-kincony-kc868a6.md`. (Per la **KC868-A4**: `BOARD_PROFILE 1` → `docs/05`.)
3. Comandi utili (CLI seriale):
   - `help` — elenco comandi
   - `mon on` — mostra le trame ricevute
   - `bus` — livelli bus stimati (richiede la connessione ADC opzionale; **la PCB v3 non la porta**,
     quindi su v3 il comando risponde "ADC disabilitato")
   - `state` — stato noto dei dispositivi
   - `thr auto` — **taratura automatica della soglia RX** (firmware ≥ 0.12.0): con il bus collegato e
     a riposo, cerca il livello di riposo, stampa la tensione stimata del bus (deve essere 24–29 V) e
     mette la soglia **4 punti sotto** (~1,4 V sotto il riposo; dal firmware 0.14.0, prima erano 7).
     Poi `save`. È il primo comando da dare sulla PCB v3.
     *Misurato sull'impianto reale (bus 27 V):* i bit "0" scendono di soli **~2 V**. Con la soglia a
     7 punti sotto (vecchio default) non arrivava nulla; a 3 punti sotto si perde qualche bit, a 2
     il comparatore resta bloccato basso (`stat` mostra `liv=0`). Riposo a `thr 78` → soglia giusta `thr 74`.
   - `thr 67` — regola la soglia RX a mano (vedi `docs/01` §0.1)
   - `frames` / `frames clear` — tabella delle trame diverse viste sul bus, con conteggio
   - `mon raw` — come `mon on`, ma mostra anche i **byte grezzi** ricevuti, compresi quelli scartati:
     se `stat` mostra `garbage` che cresce, qui si vede come arrivano rovinate le trame
4. **Criterio OK**: premi un pulsante a muro dell'impianto SCS → nel monitor compare
   una riga `FRAME A8 ...` con checksum valido e, tipicamente, anche una riga
   `[STATO A=… PL=… ON]` / `[STATO A=… PL=… OFF]`.
   Se non succede, vai a "Taratura RX" in `docs/01-hardware.md` §5.

## Fase 3 — Censimento degli indirizzi (automatico dal firmware 0.13.0)

Il firmware **impara da solo** luci, dimmer e tapparelle: non serve più annotare gli indirizzi e
modificare `config.h`.

1. Con il bus collegato e la ricezione funzionante (Fase 2), premi **uno alla volta** i pulsanti a muro.
   Per ogni luce nuova compare una riga come:
   ```
   [DEV] IMPARATO 2.5 SCS 2.5 (luce)
   ```
   (serve il comando del pulsante **e** la risposta dell'attuatore, o due pressioni: così una trama
   sporca non crea dispositivi fantasma). Un dimmer viene riconosciuto quando lo regoli, una tapparella
   quando la muovi.
2. Dai il nome subito, mentre sai quale pulsante hai premuto:
   ```
   name 2.5 Cucina
   ```
   (oppure dal telefono via Bluetooth, o con "rinomina" nella pagina web).
3. `list` mostra tutto l'elenco con tipo e stato. Se un tipo è sbagliato: `type 2.5 dimmer`
   (`luce` / `dimmer` / `tapparella`). Un indirizzo indesiderato: `forget 2.5`.
4. Quando hai finito, se vuoi un elenco "chiuso": `learn off` (si riattiva con `learn on`).

L'elenco è salvato nella memoria della scheda e sopravvive a riavvii e aggiornamenti del firmware.
Home Assistant riceve ogni dispositivo appena viene imparato (`docs/04-home-assistant-scs.md` §2).

Attenzione:

- Se il pulsante comanda **più luci**, vengono imparati tutti gli indirizzi che rispondono.
- I pulsanti di **gruppo, ambiente o generale** ("spegni tutto") usano trame diverse: non creano
  dispositivi, ma si vedono con `frames` e si possono replicare con `raw`.
- Se un pulsante è "toggle", vedrai alternarsi ON e OFF: normale.

> Nel **tuo impianto** (2003) ci sono anche i 3× **F412** (lavastoviglie, forno, cappa) gestiti dalla
> **F421** (controllo carichi), che non hanno un pulsante a muro. Procedura:
> 1. `thr auto`, poi `save`.
> 2. `frames clear`, poi premi il **tasto di forzatura** di un F412 o provoca uno stacco (forno +
>    lavastoviglie accesi insieme): `frames` deve mostrare trame con checksum OK. Se compaiono, la
>    ricezione funziona anche senza pulsanti a muro.
> 3. A quadro spento, apri lo sportellino dei configuratori dei F412: se ci sono **A e PL**, sono
>    l'indirizzo da usare con `send`; se c'è **solo `CC`** (priorità 1–8), i comandi `send` non hanno
>    effetto e servono le trame viste al punto 2 (`raw`) oppure configuratori A/PL aggiuntivi.
>    Dettagli in `docs/02` §7.

## Fase 4 — Prima trasmissione (prova "sacrificabile")

> ⚠️ **Impianto F421/F412 (elettrodomestici)**: fai i test con gli elettrodomestici **spenti e con i loro
> interruttori in OFF**. Il comando ON ri-alimenta l'apparecchio: se il suo interruttore è inserito, può
> avviarsi! Mai OFF durante un ciclo (lavastoviglie, forno, cappa).

1. Completa il front-end con la sezione TX (Q1, Q2, Re=100 Ω, R8/R9/R10, D2).
2. Scegli una luce comoda e un orario tranquillo. Fai una prova:
   ```
   send 2 5 on
   send 2 5 off
   ```
   (con A=2, PL=5 sostituiti dai tuoi).
3. **Criterio OK**: la luce cambia stato e nel monitor compare una trama di stato `B8` con il nuovo stato
   (e/o il messaggio `CMD ... ok=1`).
4. Se non succede nulla:
   - sulla **v3** chiudi il ponticello **J3 "TX+"**: il carico passa da 100 Ω a 50 Ω (~440 mA).
     Non cambiare R12/R15: sono da 1206 e dimensionati per entrambi i casi;
   - controlla `thr`: se è troppo alto il front-end non vede nemmeno l'eco; prova `thr 65` o `thr 60`;
   - la v3 non ha l'ADC del bus: per vedere il livello usa un oscilloscopio sul morsetto BUS
     oppure l'eco nel monitor (se l'eco c'è, il TX sta caricando);
   - controlla la trama: usa `tools/scs_tool.py decode "A8 25 00 12 00 37 A3"` e confronta con ciò che
     emette il monitor quando premi il pulsante fisico; se il tuo impianto usa indirizzi diversi, correggi;
   - verifica che l'eco compaia nel monitor: se non compare nulla, il TX non sta caricando il bus.
5. Dimmer (solo con dimmer SCS): `send 3 1 dim 40`.

## Fase 5 — Censimento e funzioni avanzate

- **Scenari / altri comandi**: attiva `mon on`, premi il pulsante che attiva lo scenario, copia la trama
  (riga `FRAME ...`) e reinviala con:
  ```
  raw A8 xx xx xx xx xx A3
  ```
  Nota: le trame di tipo "toggle" cambiano stato a ogni invio.
- **Serrande**: `send 4 2 up` / `down` / `stop` (se hai serrande SCS).
- **Campanello**: quando qualcuno suona compare un evento (e su MQTT un messaggio `scs/<id>/event/...`).
- **Termosonde**: le temperature arrivano periodicamente e vengono pubblicate su MQTT.

## Fase 6 — WiFi, MQTT, Home Assistant

1. In CLI:
   ```
   wifi MIA_RETE MIA_PASSWORD
   mqtt 192.168.1.50 1883 utente password
   id scscasa
   save
   reboot
   ```
   (oppure imposta i default in `config.h`).
2. Verifica: `http://<ip-esp32>/` mostra la pagina di comando; il broker MQTT riceve `scs/scscasa/online`.
3. Home Assistant: con `MQTT_DISCOVERY 1` i dispositivi imparati (Fase 3) e quelli di `DEVICES[]`
   compaiono da soli in **Impostazioni → Dispositivi → MQTT**. Dettagli e alternativa manuale: `docs/04-home-assistant-scs.md`.

## Fase 7 — Troubleshooting rapido

| Sintomo | Cause probabili | Rimedi |
|---|---|---|
| Luci segnate accese/spente a torto, comandi che a volte non arrivano | **filo jumper allentato** tra A6 e scheda (caso reale) | `bustest` (firmware ≥ 0.16.0) dice se il problema è in ricezione o in trasmissione; in Home Assistant l'entità "Bus SCS" diventa *Disconnesso*. Ripremi i 5 fili su J2 e sulla A6 e fissali |
| Nessuna `FRAME` nel monitor | soglia fuori range; RX non collegato; polarità | `thr` tra 60 e 72 (default 70, PCB v3; sempre **sotto** il livello di riposo, vedi `docs/01` §0.1); controlla RX = GPIO32 (A6) / GPIO16 (DevKit) |
| Trame con checksum KO ("garbage") | soglia al limite; rumore | regola la soglia a passi di 2–3 (`thr 67`, `thr 65`), a metà tra riposo e bit "0" |
| `FRAME` giuste ma nessun comando al muro | pulsanti non SCS / altro bus | verifica che l'impianto sia BUS SCS |
| Il comando `send` non fa nulla | corrente TX insufficiente; indirizzo errato | PCB v3: chiudi il ponticello J3 "TX+" (carico 50 Ω); confronta indirizzi con lo sniffing |
| La luce va su/giù da sola durante il boot dell'ESP32 | impulsi sul TX durante il boot | normale se raro; R9 presente; evita reset durante l'uso |
| All'avvio: `assert failed: xQueueSemaphoreTake ...` | corretto nelle **v0.9.2/0.9.3**: niente più task/code RTOS e server web avviato **solo dopo il collegamento WiFi** (non prima) | aggiorna lo sketch; se ricompare, annota l'ultimo `[BOOT] N` e lancia `tools\decodifica_backtrace.ps1 <indirizzi>` |
| `echo = 0` dopo un `send` (PCB v3 sul bus) | TX non collegato (GPIO33) o soglia sbagliata | controlla il filo TX di J2; regola `thr`; se l'eco c'è ma l'attuatore non risponde prova il ponticello J3 "TX+" |
| WiFi instabile / MQTT cade | alimentazione USB debole | alimentatore 5 V 2 A, cavo corto |
| ESP32 si riavvia quando comanda | picchi di corrente | non alimentare dal bus; USB robusta |

## Fase 8 — Recupero dell'impianto

Se qualcosa va storto: **scollega il front-end dal bus** (o spegni l'alimentatore SCS per qualche secondo).
Il BUS SCS è un bus a carico passivo aggiuntivo: a riposo questo front-end non carica il bus
(Q1 spento), quindi non può "bloccare" l'impianto in modo permanente; un guasto hardware (es. transistor
in corto) si manifesta solo durante i comandi e si risolve scollegando l'interfaccia.

# Changelog

Versioni del firmware (`FW_VERSION` in `firmware/include/config.h`) e revisioni dell'hardware.
Le prove sull'impianto sono in [`docs/12-prove-effettuate.md`](docs/12-prove-effettuate.md).

## Firmware

| Versione | Novità |
|---|---|
| **0.17.5** | La seriale USB non blocca più il programma quando nessuno la legge (righe in più perse). La pagina `/hue` mostra da quanto è accesa la scheda, il motivo dell'ultimo riavvio, la memoria libera e il giro di loop più lungo. |
| 0.17.4 | Se il broker MQTT resta irraggiungibile per 2 minuti con il WiFi collegato, la scheda ricollega il WiFi e chiede un indirizzo nuovo; con il broker spento i tentativi si diradano fino a uno ogni 30 minuti. |
| 0.17.3 | `hue mac <aa:bb:..>`: il bridge Hue può prendere l'identità di una scheda sostituita, così Alexa ritrova le stesse luci. |
| 0.17.2 | Alla prima connessione MQTT la scheda rilegge la discovery "retained" lasciata sul broker dalla scheda precedente (stesso `id`) e ricrea indirizzi, tipi e nomi. |
| 0.17.0–0.17.1 | Profilo 3 **Seeed XIAO ESP32S3** (scelto da solo compilando per la XIAO, senza Bluetooth); `stat` mostra da quanto è accesa e il motivo dell'ultimo riavvio. |
| 0.16.1 | Corretto: un annuncio di rete oltre 599 byte bloccava per sempre la presa SSDP e Alexa non trovava più la scheda. |
| 0.16.0 | Controllo di salute del collegamento col bus (ricezione ogni minuto, trasmissione a ogni comando), comando `bustest`, entità diagnostiche in Home Assistant. |
| 0.15.3 | `uniqueid` diverso per ogni luce del bridge Hue (prima Alexa ne teneva una sola). |
| 0.15.0 | Bridge **Philips Hue** emulato in rete locale: comandi vocali con Alexa senza Home Assistant né cloud. |
| 0.14.2 | `wifi` e `mqtt` si collegano subito, senza `save` + `reboot`; gli errori dicono il motivo. |
| 0.14.0 | `thr auto` mette la soglia 4 punti sotto il riposo (prima 7), dopo le misure sul bus reale; un cambio di stato senza un comando nei 0,7 s precedenti diventa una pressione del pulsante a muro (evento in Home Assistant). |
| 0.13.1 | Il pin della soglia (`thr pin <n>`) resta salvato dopo il riavvio. |
| 0.13.0 | I dispositivi si **imparano da soli** premendo i pulsanti a muro; `name <A.PL> <nome>`. |
| 0.12.0 | `thr auto` (taratura automatica della soglia di ricezione) e `frames` (tabella delle trame viste). |
| 0.11.0 | Trasmissione a **impulsi da 34 µs** per ogni bit "0" (necessaria per la PCB v3), soglia di default 70 %. |
| 0.10.0 | Bluetooth Low Energy (servizio Nordic UART) per comandare le luci dal telefono; corretti tre bug (indici fuori dall'array con indirizzi ≥ 11, livello dimmer sbagliato di uno, comandi persi). |

## Hardware

| Revisione | Stato |
|---|---|
| **PCB SCS-FE1 v3** (3/11/2026; valori del ricevitore aggiornati il 6/11/2026) | ✅ funziona, provata con KinCony KC868-A6 e Seeed XIAO ESP32S3 |
| PCB SCS-FE1 v2 | ❌ non funziona (footprint specchiati, C1 sul nodo di misura); file rimossi |
| Front-end v1 su millefori | storico, non usarlo |
| Scatola DIN da 1 modulo per PCB v3 + XIAO (5/12/2026; accoppiamento XIAO verificato il 7/12/2026: USB-C mid-mount, ingombro 5,0 mm, finestra 11 mm, asole per lo stagno; 8/12/2026: molla DIN da 1,6 mm invece di 1,4, modello FreeCAD modificabile e STEP; **12/12/2026: stampata e provata da Marco Capitanio "Cap"**) | ✅ stampata e provata: PCB, XIAO, USB-C e coperchio OK |

## Repository

| Data | Novità |
|---|---|
| 8/12/2026 | Preparazione della pubblicazione su GitHub: README italiano e inglese, `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `ROADMAP.md`, template per issue e pull request, CI (link, versioni, sincronia dei sorgenti, build dei due ambienti PlatformIO), `docs/13-pubblicazione-github.md`. Verificata la compilazione PlatformIO 6.13.0 di `esp32dev` e `xiao_esp32s3`. |
| 8/12/2026 | Aggiunte foto reali: PCB SCS-FE1 v3 montata e cablata, XIAO con antenna esterna, attuatore BTicino del controllo carichi, installazione con alimentatore USB e schermate di Alexa e Home Assistant (`hardware/pcb/foto_*.jpg`, `docs/img/`). |
| 12/12/2026 | Aggiunte le foto della scatola DIN stampata e provata (`hardware/enclosure/foto_*.jpg`); ringraziamento a Marco Capitanio ("Cap") per la stampa 3D. |

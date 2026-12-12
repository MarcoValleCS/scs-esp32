# 12 — Prove effettuate e schede provate

Qui c'è cosa è stato provato davvero, su quale impianto, con quale scheda e quale firmware.
Tutto il resto del repository va considerato **progettato ma non provato**, finché non compare qui.

Legenda: ✅ provato sull'impianto · 🧪 verificato solo su file o in simulazione · ⚪ non provato · ❌ non funziona

---

## 1. Schede provate

| Scheda ESP32 | Profilo firmware | Front-end | Firmware | Esito | Quando |
|---|---|---|---|---|---|
| **KinCony KC868-A6 v1.4SP** (ESP32-WROOM-32) | 2 (default) | PCB SCS-FE1 v3 | 0.13 → 0.16.1 | ✅ ricezione, trasmissione, Home Assistant (MQTT), Alexa (bridge Hue) | dal 25/11 al 5/12/2026 |
| **Seeed XIAO ESP32S3** (antenna esterna) | 3 (automatico) | PCB SCS-FE1 v3 | 0.17.1 → 0.17.5 | ✅ ricezione, trasmissione (`bustest`), Home Assistant, Alexa | dal 5/12/2026 |
| KinCony KC868-A4 | 1 | — | — | ⚪ solo pinout ufficiale, mai collegata | — |
| ESP32 DevKit generica | 0 | — | — | ⚪ mai collegata | — |

| Front-end | Esito |
|---|---|
| **PCB SCS-FE1 v3** (56 × 32 mm, prodotta e montata da JLCPCB) | ✅ funziona con entrambe le schede sopra, sullo stesso impianto, con `thr 74` |
| PCB SCS-FE1 v2 | ❌ non funziona: footprint di LM393 e transistor specchiati e C1 sul nodo di misura (`docs/09`). File rimossi |
| Schema v1 su millefori (`docs/01` dal §1) | ⚪ storico, ha gli stessi difetti di progetto della v2: non usarlo |

## 2. Impianto di prova

- Impianto BTicino SCS del 2003, **un solo impianto**: i risultati valgono per questo, su altri impianti i
  livelli del bus possono essere diversi (per questo la soglia `thr` si regola da software).
- Alimentatore di bus **E46ADCN** (27 Vcc, 1,2 A); controllo carichi **F421** con tre attuatori **F412**.
- Una trentina di pulsanti a muro per le luci; **26 indirizzi** A/PL usati (luci, campanello, suono di
  emergenza).
- Due tipi di pulsante visti sul bus: comando separato con mittente `40` (`A8 42 40 12 00 10 A3`, poi
  l'ack `A5`) e pulsante integrato nell'attuatore, che manda solo lo stato `B8`, ripetuto 3 volte.

## 3. Misure sul bus (25/11/2026, PCB v3 + KC868-A6)

| Misura | Valore |
|---|---|
| Bus a riposo (multimetro) | **27,0 V** |
| Quanto scende il bus durante un bit "0" | solo **~2 V** (i documenti pubblici parlano di ~5 V) |
| Riposo trovato da `thr auto` | `thr 78` |
| Isteresi effettiva del comparatore | ~0,9 V |

Prova della soglia, alzandola un punto alla volta:

| `thr` | Ricezione |
|---:|---|
| 70–71 | nessuna trama |
| 73 | si perde qualche trama |
| **74** | **tutto pulito** (valore salvato) |
| 75 | errori di bit |
| ≥ 76 | comparatore bloccato basso, nessuna trama |

Conseguenza nel firmware 0.14.0: `thr auto` mette la soglia **4 punti** sotto il riposo (prima 7).
Il 5/12/2026 la XIAO ha trovato lo stesso risultato da sola: riposo ~27,3 V, soglia 74.

## 4. Cronologia delle prove

| Data | Cosa | Esito |
|---|---|---|
| 3/11/2026 | Verifica completa della PCB v2 e del firmware | ❌ v2 da buttare (footprint specchiati, C1); progettata la v3 |
| 5/11/2026 | Verifica dei file d'ordine v3: R7 fuori stock sostituita, C5 tra le parti "basic", CPL THT, pad SOD-323 | 🧪 ok |
| 5/11/2026 | `simula_frontend.py`: ricezione con componenti ±10 %, bus lento, bit "0" poco profondi; trasmissione; TX bloccato basso (guasto) | 🧪 ok; carico limitato a ~1,2 ms dal guasto |
| 5/11/2026 | `verifica_gerber.py` ricostruisce il circuito dai Gerber; provato con 5 errori introdotti apposta | 🧪 li trova tutti |
| 6/11/2026 | REF del comparatore 2 portato a ~1,05 V (modo comune dell'LM393 a 3,3 V); solo valori, Gerber invariati | 🧪 ok in simulazione |
| 25/11/2026 | **Prima prova sul bus** (PCB v3 + KC868-A6): misure e soglia del §3 | ✅ ricezione pulita con `thr 74` |
| 25/11/2026 | Errore di cablaggio trovato: RX e TX sui morsetti delle uscite analogiche 0–10 V della A6 (~10 V) | ✅ spostati sulle porte TEM./HUMI. (GPIO32/33), poi tutto ok |
| 25/11/2026 | Apprendimento: premendo i pulsanti compaiono le luci (5.1, 4.2, 4.5, 4.6, 1.9, 5.3, …) | ✅ |
| fine 11/2026 | Alexa con il bridge Hue emulato (0.15.x): trovate tutte le 18 luci di allora | ✅ dopo tre correzioni: `uniqueid` diverso per ogni luce, `ble off` (con il BLE acceso il WiFi risponde in ~730 ms), access point più forte |
| 30/11/2026 | Un filo jumper staccato tra A6 e PCB rende la scheda "sorda" | ✅ da allora il firmware controlla da solo ricezione e trasmissione (entità "Bus" in Home Assistant, comando `bustest`) |
| 2/12/2026 | Richiesta di stato `A8 <A/PL> 00 15 00 CK A3` | ✅ gli attuatori 1.9, 3.1, 3.3, 1.2 rispondono con lo stato `B8` senza commutare; 3.2 non risponde (pulsante senza attuatore) |
| 2/12/2026 | Firmware 0.16.1: correzione della presa SSDP (un annuncio oltre 599 byte la bloccava) | ✅ 312 risposte su 312; 26 voci lette da entrambi gli Echo |
| 5/12/2026 | **XIAO ESP32S3 al posto della A6** (firmware 0.17.1) | ✅ `thr auto` 74, `bustest` ricezione e trasmissione ok |
| 5/12/2026 | Ripristino dei dispositivi dalla discovery MQTT lasciata dalla A6 (0.17.2) | ✅ 26 dispositivi ricreati con nomi e tipi |
| 5/12/2026 | Identità del bridge Hue presa dalla A6 (`hue mac`, 0.17.3) | ✅ Alexa ritrova le stesse luci, routine e gruppi; comandi vocali arrivano sul bus |
| 5/12/2026 | Antenna esterna della XIAO sistemata | ✅ WiFi da −85/−90 dBm a −50 dBm |
| 5/12/2026 | XIAO collegata al PC: riavvio ogni ~30 s (un programma del PC apre la porta COM) | ⚠️ non è un guasto: va alimentata da un caricatore; 0.17.5 non si blocca più sulla seriale e mostra in `/hue` da quanto è accesa |
| 12/12/2026 | **Scatola DIN stampata e provata** da Marco Capitanio ("Cap") | ✅ PCB v3, XIAO, USB-C e coperchio OK |

## 5. Non ancora provato

| Cosa | Stato |
|---|---|
| Alimentazione dal bus o dai morsetti 1-2 dell'E46ADCN | ⚪ solo ipotesi (`docs/11` §5) |
| Comandi ai F412 del controllo carichi | ⚪ di solito non hanno A/PL (`docs/02` §7) |
| Ponticello J3 "TX+" chiuso (carico 50 Ω) | ⚪ non è servito: con 100 Ω la trasmissione funziona |
| Bluetooth verso il telefono (app Android, `docs/08`) | ⚪ compilato, mai provato con un telefono |
| PlatformIO per la XIAO (`pio run -e xiao_esp32s3`) | 🧪 compila con PlatformIO 6.13.0 (8/12/2026); non ancora caricato su hardware |
| Ricollegamento WiFi automatico in un vero cambio di rete (0.17.4) | ⚪ |
| Funzionamento continuo per settimane | ⚪ |

## 6. Controlli automatici nel repository

Si rilanciano dopo ogni modifica:

| Script | Cosa controlla |
|---|---|
| `hardware/pcb/gen_board.py` | genera Gerber, BOM e CPL e fa i controlli di sbroglio (distanze, corti, reti) |
| `hardware/pcb/verifica_gerber.py` | ricostruisce il circuito leggendo solo i Gerber e lo confronta con la netlist |
| `hardware/pcb/simula_frontend.py` | simulazione nel tempo di ricezione, trasmissione e guasto del TX |
| `hardware/pcb/gen_schematic.py` | disegna lo schema e controlla che ogni piedino sia sulla rete giusta della netlist |
| `hardware/pcb/pin1_check.py` | posizione del pin 1 dei componenti polarizzati, per l'anteprima JLCPCB |
| `hardware/enclosure/gen_enclosure.py` | genera gli STL e controlla che PCB, XIAO, spina USB-C e coperchio non si tocchino |
| `hardware/enclosure/esporta_step.py` | con FreeCAD: la stessa scatola come modello Part Design modificabile (FCStd) e in STEP; la confronta con la geometria di `gen_enclosure.py` (differenza 0,0000 mm³ l'8/12/2026) e controlla che base e coperchio non si compenetrino |
| `tools/scs_tool.py` | costruisce e decodifica trame, analizza i log |
| `tools/check_repo.py` | link relativi, versioni, sincronia dei sorgenti, file essenziali |
| GitHub Actions (`.github/workflows/ci.yml`) | `check_repo.py`, sintassi Python e compilazione dei due ambienti PlatformIO |

## 7. Foto

Foto reali dell'8 e 12/12/2026, scattate durante le prove:

| Foto | Cosa mostra |
|---|---|
| [`../hardware/enclosure/foto_chiusa.jpg`](../hardware/enclosure/foto_chiusa.jpg) | scatola DIN chiusa, con le 4 viti e la USB-C sul fondo |
| [`../hardware/enclosure/foto_aperta.jpg`](../hardware/enclosure/foto_aperta.jpg) | interno della scatola con PCB v3 e XIAO |
| [`../hardware/enclosure/foto_profilo.jpg`](../hardware/enclosure/foto_profilo.jpg) | profilo della scatola e gancio per guida DIN |
| [`../hardware/enclosure/foto_interna.jpg`](../hardware/enclosure/foto_interna.jpg) | dettaglio interno con i fili di J2 |
| [`../hardware/pcb/foto_scs-fe1_v3.jpg`](../hardware/pcb/foto_scs-fe1_v3.jpg) | PCB SCS-FE1 v3 montata da JLCPCB, vista dal lato componenti |
| [`../hardware/pcb/foto_scs-fe1_v3_collegata.jpg`](../hardware/pcb/foto_scs-fe1_v3_collegata.jpg) | la stessa PCB con i cinque fili di J2 |
| [`img/xiao_esp32s3_antenna.jpg`](img/xiao_esp32s3_antenna.jpg) | XIAO ESP32S3 con l'antenna esterna U.FL |
| [`img/attuatore_f412.jpg`](img/attuatore_f412.jpg) | attuatore BTicino del controllo carichi e i suoi configuratori |
| [`img/xiao_installazione.jpg`](img/xiao_installazione.jpg) | la XIAO in un vano BTicino alimentata da un caricatore USB |
| [`img/alexa_dispositivi.png`](img/alexa_dispositivi.png) | le luci SCS nell'app Alexa |
| [`img/home_assistant_luci.png`](img/home_assistant_luci.png) | le luci SCS nella dashboard di Home Assistant |

I nomi delle stanze nelle schermate sono quelli dell'impianto di prova. La scatola DIN è stata
stampata e provata da **Marco Capitanio ("Cap")** il 12/12/2026.

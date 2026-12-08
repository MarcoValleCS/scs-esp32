# 09 — Verifica completa del progetto (3 novembre 2026)

Verifica eseguita su tutto il repository: firmware, PCB "SCS-FE1 v2", documentazione.

---

## Aggiornamento 8 novembre 2026 — pulizia e compatibilità con l'impianto F421/F412 del 2003

**Pulizia** (file spostati nel Cestino di Windows, recuperabili): `jlc-tools/` (strumento Node usato
una volta per scaricare i footprint, 88 MB), la v2 difettosa, footprint, simboli, modelli 3D e
tabelle di libreria KiCad non usati, `preview_orientamento.*`, `silk_check.png`, il vecchio
`schema_frontend.svg` (v1/v2), le cache Python. Dopo la pulizia `gen_board.py` rigenera Gerber, BOM e
CPL **identici**; `verifica_gerber.py` e `simula_frontend.py` superati.

**Impianto dell'utente** (guide BTicino dell'epoca: *My Home Gestione Energia*, catalogo *R 9400P*):

| Punto | Esito |
|---|---|
| Livello fisico (27 Vcc, 9600 bit/s, trame `A8 … A3`) | ✅ stesso SCS dell'Automazione |
| Bus alimentato dalla sola F421 (27 V, 0,1 A, fino a 4 attuatori) | ✅ il front-end preleva 0,3 mA; budget 70 mA usati su 100 |
| Indirizzo dei F412 | ⚠️ nel solo controllo carichi hanno la priorità 1–8 nella sede `CC` e di solito **nessun A/PL** → `send A PL` non li raggiunge. Da controllare sullo sportellino; alternative: configuratori A/PL aggiuntivi oppure sniffing + `raw` |
| Taratura RX senza pulsanti a muro (poco traffico) | ✅ nuovo comando `thr auto` (firmware 0.12.0): trova il livello di riposo dal comparatore, stima la tensione del bus e mette la soglia ~2,4 V sotto |
| Scoperta delle trame F421/F412 | ✅ nuovo comando `frames`: tabella delle trame diverse viste, con conteggio |

---

## Aggiornamento 6 novembre 2026 — nuova verifica e modifica al ricevitore

Verifica ripetuta da zero dopo le correzioni del 5 novembre: `gen_board.py` rieseguito su una copia
(Gerber, foratura, BOM e CPL **identici** al repository), `verifica_gerber.py` e `simula_frontend.py`
superati, **codici LCSC ricontrollati sulle pagine JLCPCB** (tra cui C78418 = SMBJ30CA bidirezionale,
C37130 = AO3422 AOS, C23163 = 4,7 MΩ, C15849 = 1 µF 50 V X5R, C225480/C225477 = pin header),
posizione assoluta di piedini e corpi (SMD e THT, verso di ingresso dei fili di J1) contro i
footprint JLC. Tutto corretto, tranne un punto di progetto che la simulazione non poteva vedere
(tratta i comparatori come ideali):

| Trovato | Correzione | Verifica |
|---|---|---|
| **REF del comparatore 2 = 1,65 V fuori dal modo comune garantito dell'LM393 a 3,3 V**: il datasheet onsemi dà VCC − 1,5 V = 1,8 V a 25 °C (margine 0,15 V) e VCC − 2,0 V = **1,3 V** su 0–70 °C; STR sale a 3,3 V, quindi anche l'altro ingresso è fuori → uscita OUT2 non garantita (RX muto o sporco, soprattutto al freddo) | **R18 10k → 4,7k** (REF ≈ 1,055 V), **D5 1N4148WS → BAT54WS** (STR scende a ≈ 0,3 V invece di 0,8–1 V), **R16 10k → 47k**, **C6 10 nF → 4,7 nF** (τ 221 µs). Nessun codice LCSC nuovo, stessi setup extended; piste e Gerber invariati | simulazione: 12 casi RX decodificati, bit "0" isolato basso 74–138 µs (finestra 56–145 µs), controllo automatico del modo comune aggiunto a `simula_frontend.py`; `gen_board.py` e `verifica_gerber.py` superati |
| Documenti: `RX (J2.2)` in `docs/01` (è J2.3); gate con 1N4148WS indicato a 2,28 V (la simulazione dà 2,19 V); consiglio sul fusibile da 0,5 A presentato come protezione da Q1 in corto (non interviene: 0,26 A); `thr` "60–80" e "thr 75" in `docs/03`/`docs/06` (sopra ≈ 72 la soglia supera il riposo a 27 V); THR indicato "solo v2" | corretti | — |

Nota: la combinazione estrema "−10 % su R e C + STR a 0,75 V + bit 0 a 24 V" non decodifica (basso
49 µs), ma STR a 0,75 V con un BAT54WS richiederebbe ~30 mA in D5 a fine scarica (reali ~60 µA):
non è un caso fisico. Con i valori vecchi la combinazione equivalente (1N4148WS al limite, STR a
1,15 V) falliva anche (basso 48 µs).

---

## Aggiornamento 5 novembre 2026 — verifica dei file d'ordine v3

Questa sezione aggiorna la verifica del 3 novembre. La scheda **non è stata riprogettata**:
sono stati corretti i file d'ordine e alcuni dettagli di fabbricazione, poi tutto è stato
riverificato da zero.

| Trovato | Correzione | Verifica |
|---|---|---|
| **R7 C123423 (4,7 MΩ) esaurito** su JLCPCB (stock 0) | sostituito con **C23163** (4,7 MΩ 1%, extended, 125k in stock) | stesso valore, stesso footprint |
| **C5 C26413 (1 µF) extended** | sostituito con **C15849** (1 µF 50 V X5R, **basic**, 11,4 M in stock) | filtro soglia invariato (τ 5 ms), risparmio 3,07 $ |
| **CPL THT sbagliato**: `PLACE` usava l'origine del footprint KiCad, non il centro; i footprint JLC dei connettori sono ruotati di 90° | aggiunti `jlc_cpl_tht.csv`, `jlc_bom_full.csv`, `jlc_cpl_full.csv` con **centro reale e rotazione 270° verificata**; nuovo controllo `check_tht_cpl` | J1 (5,00;16,25), J2 (52,00;21,92), J3 (28,50;11,23); pin 1 sui fori del Gerber, errore < 0,001 mm |
| **Pad SOD-323 piccoli** (0,6 × 0,45 mm) per D5/D7 | portati a **0,9 × 0,6 mm** | generatore + verifica Gerber + isolamenti: OK (min 0,24 mm) |
| **Cifre serigrafate illeggibili** (3→Ʒ, 4→H, 8→B, 0→D) | font vettoriale corretto per 0/3/4/8; etichetta `BUS` spostata; `J1` sopra il morsetto | immagini `verifica_top.png` / `preview_top.png` |
| **D7 BAT54WS**: tentativo di sostituirlo con 1N4148WS basic per risparmiare 3,07 $ | **non adottato**: la simulazione dà gate 2,19 V (< 2,5 V garantiti per Rds(on)); anche 1N5819WS basic dà 2,51 V, al limite | D7 resta **BAT54WS C168799** |
| Arduino IDE: sketch a 1,71 MB, non ci sta nella partizione default | compila con **Huge APP (3 MB)** | 54 % di 3 MB, RAM 19 %, core 3.3.12 |

**Simulazione indipendente** (`simula_frontend.py`, modello a costanti concentrate):
- RX: byte `A8 12 34 00 FF A3` decodificati correttamente a 9600 8N1 con R/C ±10 %, VBT lento
  20 µs, bus 28/23 V, bias 250 nA, bit 0 a 24 V con `thr 69`; basso di OUT2 67–84 µs (UART
  campiona a 52 µs).
- TX: gate Q1 ≥ **2,55 V** con BAT54WS su 9 bit "0" consecutivi; carico ≈ 259 mA.
- Guasto TX bloccato basso: carico spento in **1,18 ms**, energia in R12 **7,7 mJ**.
- Nota: `thr 70` corrisponde a ≈ **25,6 V** sul bus, non 24 V (il ponte toglie 1,4 V). La
  taratura va fatta tra riposo e bit "0" (vedi `docs/01` §0.1).

**Gerber**: tutti i layer riletti con gerbonara 1.6.3 (parser esterno), 26 fori
(0,3/1,0/1,2 mm), unità mm, nessun errore di sintassi; `SCS-FE1_jlcpcb_gerbers.zip` rigenerato.

**File d'ordine**: `jlc_bom.csv` + `jlc_cpl.csv` (36 SMD), `jlc_bom_tht.csv` + `jlc_cpl_tht.csv`
(3 THT), `jlc_bom_full.csv` + `jlc_cpl_full.csv` (39 pezzi in un solo ordine). Guida:
`hardware/pcb/README_JLCPCB.md`.

---

**Come è stata fatta** (verifica originale del 3 novembre)
- PCB: `gen_board.py` rieseguito su una copia → Gerber, BOM e CPL **identici** a quelli del repository;
  connettività, distanze, profilo e orientamento CPL **0 errori**. Netlist ricontrollata a mano pin per pin.
  Posizione **reale** dei piedini dei componenti montati da JLCPCB ricalcolata e confrontata con
  l'anteprima di assemblaggio JLCPCB (pallini del piedino 1).
- Elettronica: calcolo dei margini + **simulazione transitoria** del ricevitore (ponte, nodo VBUS,
  partitore) con un byte `0xA8` a 9600 baud.
- Firmware: compilato con Arduino CLI, core **esp32 3.3.12** (prima e dopo le modifiche).

## Esito in breve

| Area | Esito |
|---|---|
| **Footprint di U1 (LM393), Q1, Q2** | ❌❌ **specchiati**: i chip montati da JLCPCB hanno i piedini sui pad sbagliati → né RX né TX possono funzionare (§1.0). **È la causa del `mon on` muto** |
| Netlist, piste, distanze, Gerber, BOM | ✅ coerenti (0 errori) |
| Diodi D1–D6, J1, J2 ↔ A6 | ✅ orientati e collegati correttamente |
| **Ricezione (RX), anche con i chip giusti** | ❌ **difetto di progetto**: C1 tiene il picco, non si vedono le trame degli altri dispositivi (§1.1) |
| Trasmissione (TX) | ⚠️ corrente dipendente dal β del transistor (§1.3) |
| Firmware | ✅ compila; corretti 3 bug (§2.1); aggiunto il Bluetooth (§2.2) |
| Documentazione | ⚠️ numerazione componenti diversa tra docs e PCB, alcuni valori non aggiornati (§3) |
| **Livello fisico SCS** (scoperto dopo) | ❌ il bit "0" è un **impulso di ~34 µs**, non un bit UART pieno: serve allungarlo in RX e generarlo in TX (§4) |
| **PCB v3** | ✅ rifatta da capo con tutte le correzioni; verifiche superate (§4) |

---

## 4. PCB v3 — cosa è stato corretto e come è stato verificato

**Il segnale SCS reale.** Tre fonti indipendenti concordano: misure all'oscilloscopio (bus 28 V a riposo,
22 V nel bit "0", impulso basso 34 µs + 70 µs alto), un progetto di sniffer MyHOME (impulso ≈ 30 µs per
ogni bit "0") e il driver del gateway SCSGate (impulso dominante = 1/3 del bit da 104 µs). I dispositivi
trasmettono caricando il bus con ≈ 100 Ω. Conseguenze: una UART letta direttamente sbaglia i byte (campiona
a 52 µs, quando l'impulso è finito) e i 24 mA della v2 avrebbero abbassato il bus di meno di 1 V.

| Problema | Correzione v3 |
|---|---|
| footprint specchiati (§1.0) | `gen_board.py` inverte l'asse Y dei `.kicad_mod`; rotazioni CPL ricalcolate nella vista reale (SOIC +270°, SOT-23 +180°) e controllate |
| C1 / TVS sul nodo di misura (§1.1) | C1 eliminato, TVS **bidirezionale** SMBJ30CA tra i fili del bus prima del ponte (clamp 48 V) |
| impulsi da 34 µs illeggibili per la UART | **allungamento**: D5 + R16/C6 + secondo comparatore dell'LM393 → basso per ≈ 78 µs |
| TX debole (24 mA) e a bit pieni | carico **100 Ω (≈ 220 mA)** con MOSFET **AO3422** (55 V, Rds(on) ≤ 200 mΩ **garantiti** a Vgs 2,5 V dal datasheet AOS), impulsi da 34 µs generati dal firmware; ponticello J3 per 50 Ω |
| TX bloccato = carico sempre acceso | gate accoppiato in alternata (C7 4,7 nF / R21 220k + clamp Schottky D7): si spegne da solo entro 1,8 ms |
| margine GPIO32, β del transistor (§1.3) | R8 = 100 Ω; il TX ora è un interruttore, non dipende dal β |
| massa a piste | piano di massa su B.Cu con thermal sul pin GND |
| serigrafia ("THR" senza H, "1" capovolto) | font corretto |
| piste disordinate (angoli qualsiasi, diagonali lunghe) | router a 0°/45°/90° con penalità sulle curve, angoli smussati a 45°, placement per funzione, albero del 3,3 V scelto a mano, ordine di J2 cambiato (THR, 3V3, RX, TX, GND) per eliminare gli incroci |

**Verifiche eseguite**
1. `gen_board.py`: ingombri, orientamento CPL (vista reale), sbroglio, connettività, isolamenti esatti,
   distanza fori, bordo, rilettura del profilo → tutte superate. Prima di fidarsi del controllo di
   orientamento, è stato fatto girare sulla v2: segnala correttamente U1 sbagliato.
2. `verifica_gerber.py` (indipendente, solo Gerber + foratura + CPL + footprint JLC): circuito ricostruito
   identico allo schema scritto per funzione (21 net, 89 piedini), nessun corto, isolamento ≥ 0,24 mm,
   anelli ≥ 0,13 mm, piano di massa unico, pasta su tutti gli 80 terminali SMD. Provato con 5 errori
   introdotti apposta (LM393 ruotato, Q1 ruotato, diodo invertito, corto, pista tagliata): **tutti trovati**.
3. Simulazione: allungamento corretto per impulsi 20–50 µs con R/C ±10 % e con il nodo VBT lento fino a 20 µs;
   gate dell'AO3422 ≥ 2,64 V (caso peggiore: Ciss 300 pF, Schottky a caldo) con 9 bit "0" di
   fila; spegnimento automatico del carico con TX bloccato.
4. Firmware 0.11.0 (TX a impulsi, soglia di default 70 %) compilato con i core ESP32 3.3.12 e 2.x.

**Cosa resta da verificare sul campo**: i livelli reali del tuo bus (si regola `thr`), che 100 Ω bastino
(altrimenti J3), il riscontro `0xA5` degli attuatori. Il controllo finale prima del pagamento è
l'anteprima JLCPCB con la tabella di `hardware/pcb/README_JLCPCB.md` §2.

---

## 1. Scheda SCS-FE1 v2

### 1.0 ❌❌ BLOCCANTE — U1, Q1, Q2 montati con i piedini sbagliati (footprint specchiati)

**Causa.** `gen_board.py` legge i footprint `.kicad_mod`, che hanno l'asse Y **verso il basso**, e li
scrive nel Gerber, che ha l'asse Y **verso l'alto**, senza invertire Y: ogni footprint esce
**specchiato**. Per i componenti a 2 pad (R, C, diodi) non cambia nulla. Per SOIC-8 e SOT-23 invece
la numerazione dei pad diventa speculare (in senso orario invece che antiorario) e **nessuna
rotazione nel CPL la può correggere**: un chip reale non è mai speculare. Il controllo
"ORIENTAMENTO CPL" passava perché confrontava due footprint specchiati allo stesso modo.

**Conferma sull'anteprima JLCPCB.** Il pallino rosa (piedino 1) di **U1** è sul pad **in basso a
destra**, cioè il pad 8 (+3,3 V); il pad 1 (OUT1) è quello in basso a sinistra. Per **Q1** e **Q2** il
pallino rosa è sul pad 2 (emettitore). Il calcolo indipendente dà esattamente le stesse posizioni.

| Componente | Cosa succede sulla scheda montata |
|---|---|
| **U1 LM393** | piedino *n* sul pad *9−n*: VCC (8) sulla rete OUT1 (alimentato solo dal pull-up da 10 kΩ), OUT1 (1) sul +3,3 V, IN1+ (3) a massa, IN1− (2) scollegato, IN2− (6) sul segnale del bus |
| **Q1 MMBT2222A** | base sul pad dell'emettitore (R12 → massa), emettitore sulla base (R11 → 3,3 V): **sempre spento** |
| **Q2 MMBT3904** | base a massa, emettitore sul segnale TX: **sempre spento** |

**Effetto.** La linea RX resta ferma (nessun byte → `mon on` non mostra niente) e il TX non può mai
caricare il bus. **Niente si è danneggiato**: le tensioni inverse base-emettitore sono 3,3 V (limite 6 V),
il bus non viene caricato, la KC868-A6 non corre rischi.

**Cosa fare.** Le schede montate **non si correggono** né dal firmware né ruotando i componenti
(servirebbe microsaldatura: chip capovolto o fili volanti, sconsigliato). Serve una **PCB v3** con
footprint corretti e le modifiche di §1.2. Nel frattempo il front-end si può provare su
**breadboard** (LM393 DIP, transistor TO-92, nessuna saldatura) seguendo `docs/01`, **senza C1** e
con la TVS bidirezionale prima del ponte (§1.1).

### 1.1 ❌ BLOCCANTE — C1 trasforma il ricevitore in un "rilevatore di picco"

C1 (100 nF) e la TVS D6 sono **a valle del ponte**, tra VBUS e GND, cioè proprio sul nodo da cui il
partitore R1/R2/R3 legge il bus. Quando un altro dispositivo abbassa il bus (bit "0"), i diodi del
ponte si interdicono e C1 resta carico: si può scaricare solo attraverso il partitore da 2,1 MΩ
(costante di tempo **0,21 s**, contro un bit da 104 µs). Il comparatore non vede nulla.

Simulazione (bus a riposo 27 V, bit "0" a 20 V):

| Configurazione | τ scarica | Escursione su Vx | Rilevabile? (isteresi ~130 mV) |
|---|---|---|---|
| **Attuale** (C1 + TVS su VBUS, partitore 2M/100k) | 210 ms | **1 mV** | ❌ |
| Solo C1 tolto (TVS ancora su VBUS) | 315 µs | 245 mV su 3 bit, ~90 mV su 1 bit | ❌ sui bit singoli |
| TVS prima del ponte, niente C1, 2M/100k | 32 µs | 333 mV | ✅ (fronti in discesa ritardati ~20 µs) |
| **Proposta v3**: come sopra + partitore 200k/10k | 3 µs | 333 mV | ✅ |

**Effetto ingannevole**: il test di loopback e l'eco della *nostra* trasmissione **funzionano lo
stesso**, perché il nostro Q1 scarica direttamente C1. Si vede quindi l'eco (`echo > 0`), ma non
le trame dei pulsanti a muro né gli stati `B8` degli attuatori. Lo stesso difetto c'è nello schema
millefori di `docs/01` §2.1 ("C1 100 nF tra VBUS+ e GND").

C1 rallenta anche il TX: all'inizio di ogni bit "0" Q1 deve prima scaricare C1, alla fine C1 si
ricarica prelevando corrente dal bus, e i fronti si allungano.

### 1.2 Correzioni

**PCB v3** (modifiche a `gen_board.py`, oltre alla correzione dei footprint di §1.0):

| Rif. | Oggi | v3 | Perché |
|---|---|---|---|
| C1 | 100 nF su VBUS | **eliminato** | §1.1 |
| D6 | SMBJ33A unidirezionale su VBUS | **SMBJ33CA bidirezionale tra i due morsetti del bus (prima del ponte)** | protegge senza caricare il nodo di misura; deve essere bidirezionale perché il bus non è polarizzato |
| R1, R2 | 1 MΩ | **100 kΩ** | τ di scarica ~3 µs (assorbimento dal bus 0,13 mA, trascurabile) |
| R3 | 100 kΩ (basso partitore) | **10 kΩ** | stesso rapporto 1/21 → soglie e firmware invariati |
| R11 | 4,7 kΩ | **1 kΩ** | corrente di pilotaggio indipendente dal β (§1.3) |
| R8 | 1 kΩ | **100 Ω** | margine del livello basso su GPIO32 (§1.3) |

Inoltre in `gen_board.py`: **invertire Y** quando si leggono i footprint (§1.0), rifare le piste di
U1/Q1/Q2 e J2, e riscrivere il controllo dell'orientamento confrontando il piedino reale (vista
dall'alto, Y in su) con il pad del Gerber, verificandolo anche sull'anteprima JLCPCB.

**Breadboard / millefori secondo `docs/01`**: non montare C1 e metti la TVS bidirezionale tra i due
fili del bus. Con il partitore 2M/100k si ottiene la riga "TVS prima del ponte" della tabella: funziona.
(Sulle schede v2 già montate questa modifica da sola **non basta**, per via di §1.0.)

### 1.3 ⚠️ Importanti

- **Corrente TX dipendente dal transistor.** La base di Q1 è alimentata da R11 = 4,7 kΩ, che limita la
  corrente di base: la corrente sul bus dipende dal guadagno β di Q1. Con Re = 100 Ω: **18 mA (β=100)
  … 23 mA (β=300)**. Con Re = 47 Ω: 28 … 42 mA, non i ~50 mA indicati nei documenti. Con **R11 = 1 kΩ**
  la base diventa una tensione quasi fissa: 24–25 mA con 100 Ω, 46–52 mA con 47 Ω, come previsto.
  (Q2 assorbe 3,3 mA a riposo: nessun problema per il 3,3 V della A6.)
- **Livello basso su GPIO32 al limite.** Sulla A6 la porta "TEM./HUMI." ha un pull-up da 4,7 kΩ + 100 Ω.
  Con R8 = 1 kΩ, quando il comparatore è basso il GPIO vede **≈ 0,75 V**, contro un V<sub>IL</sub> massimo
  ESP32 di 0,82 V: margine di soli ~70 mV (in pratica funziona, ma fuori dalle specifiche). Con R8 = 100 Ω: ≈ 0,3 V.
- **Isteresi più ampia di quanto scritto.** Con i valori attuali è ≈ 0,13 V su IN+ ≈ **2,9 V sul bus**
  (i documenti dicono 1,4–2 V). Se in campo il bit "0" abbassa il bus di pochi volt, è troppa. Con la
  v3 (partitore 200k/10k) scende a ≈ 1,6 V; per ridurla ancora: R7 da 4,7 MΩ a 10 MΩ.
- **Q1 in SOT-23.** Durante un bit "0" Q1 dissipa ≈ 23 V × 24 mA ≈ 0,55 W (MMBT2222A: ~0,3 W
  continui). Va bene a impulsi come oggi, ma con Re = 47 Ω (~1,1 W di picco) o se il TX restasse
  basso per un guasto si scalda troppo. Se in campo servisse più corrente, meglio un transistor in
  SOT-89/SOT-223 (il footprint SOT-223 è già in `footprints/`).

### 1.4 Minori

- LM393, canale 2 non usato: IN2+ e IN2− entrambi a GND → uscita indefinita (open collector, senza
  pull-up: innocuo). Meglio IN2− a 3,3 V.
- Nessun isolamento galvanico: la massa della A6 (e del PC collegato via USB) è riferita a un filo del
  bus attraverso il ponte. Per un bus SELV flottante è accettabile, ma evita di collegare a terra altri
  punti del bus.
- In caso di Q1 in corto C-E la corrente è limitata solo da Re (26 V / 100 Ω ≈ 0,26 A): `docs/07` §2.2
  dice "nessun rischio anche in caso di guasto", non è esatto (Re 0603 si brucia e fa da fusibile).

### 1.5 Verificato corretto

Ponte (D1–D4) e verso dei diodi, anche come montati da JLCPCB · TVS con catodo su VBUS · D5 in serie al
collettore nel verso giusto · netlist dell'LM393 (1 OUT, 2 IN−, 3 IN+, 4 GND, 8 VCC) e dei SOT-23
(1 B, 2 E, 3 C), *a parte lo specchiamento dei footprint di §1.0* · stato sicuro al boot (R9 +
pull-up della A6 → Q2 ON → Q1 OFF) · logica non invertita (UART idle alto = bus non caricato) ·
J2 (GND, RX, 3V3, TX, THR) ↔ GPIO32/33/13 della A6 · soglia PWM (ripple ~20 mV, τ 5 ms) · rotazioni CPL ·
BOM/CPL coerenti · profilo scheda.

---

## 2. Firmware

### 2.1 Bug corretti (v0.10.0)

| Bug | Effetto | Correzione |
|---|---|---|
| `g_stateKnown[176]` / `g_level[176]` indicizzati con `(A<<4)\|PL` presi **dal bus** | una trama di stato con A ≥ 11 (es. indirizzi di gruppo) scrive fuori dall'array → memoria corrotta, riavvii casuali | array da 256 |
| `codeToLevel()` sbagliato di uno | `0x0D` (10 %) letto come 0 % → stato ignorato; `0x9D` (100 %) letto come 90 % | `(nibble + 1) × 10`, coerente con `levelToCode()` |
| Un solo comando "in attesa" | un secondo comando nello stesso giro di loop veniva scartato (es. Home Assistant manda ON + luminosità) | coda di 4 comandi |

### 2.2 Aggiunto: Bluetooth (BLE) per comandare le luci dal telefono

Vedi `docs/08-bluetooth-android.md`. Nuovi file `firmware/src/ble_uart.{h,cpp}`, impostazioni in
`config.h` (`BLE_ENABLED`, `BLE_NAME`, `BLE_PASSKEY`), partizione "Huge APP" in `platformio.ini`.

### 2.3 Da migliorare (non bloccante)

- `send()` blocca il loop: senza ack 8 invii ≈ 3 s; con bus occupato fino a ~19 s (MQTT può cadere).
  Si potrebbe considerare "ack" anche la trama di stato `B8` dello stesso indirizzo.
- Ack: qualsiasi trama valida che contiene il byte `0xA5` (anche come checksum) vale come riscontro → falsi positivi possibili.
- `mqttCallback`: il riconoscimento con `strstr(topic, "/thr")` sbaglia se l'id MQTT contiene "thr";
  ripubblica il valore ricevuto non limitato a 0..100.
- `mqtt.setBufferSize(512)`: con un id MQTT lungo (> ~20 caratteri) la discovery dei dimmer non ci sta.
- Dimmer in Home Assistant: aggiungere `"on_cmd_type":"brightness"` alla discovery evita il doppio comando ON + livello.
- Web e REST senza autenticazione: chiunque sulla LAN può inviare trame `raw`.
- `send` da seriale non controlla i limiti di A/PL.
- Build PlatformIO (`espressif32@^6.9.0` = core 2.0.17) non ricompilata in questa verifica: il codice BLE
  ha i rami per entrambe le versioni del core, ma va provato.

---

## 3. Documentazione

- **Numerazione componenti diversa** tra `docs/01`, `hardware/BOM.md` e la PCB. Corrispondenze:
  isteresi 4,7 MΩ = docs R6 → PCB **R7** · serie RX 1 kΩ = docs R7 → PCB **R8** · pull-up uscita 10 kΩ
  = docs R5 → PCB **R6** · Re 100 Ω → PCB **R12** · diodo serie TX = docs D2 → PCB **D5** · disaccoppiamento
  LM393 = docs C5 → PCB **C4** · filtro RX = docs C6 1 nF → PCB **C3 100 pF** · Q1 = docs BC337 TO-92 →
  PCB **MMBT2222A SOT-23**. Conviene allineare i documenti alla PCB.
- `docs/03` Fase 5 cita `send 4 2 up/down/stop`: il firmware non gestisce le serrande in `send` (usa `raw`).
- `docs/03` Fase 2 cita righe `STATE A=… => ON/OFF`: il firmware stampa `[STATO A=… PL=… ON]`.
- `hardware/BOM.md` §1.4 parla di "24 SMD": sono 27.
- `README.md`: riga di `docs/06` duplicata nella struttura del repository.

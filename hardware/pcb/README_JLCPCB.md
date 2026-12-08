# SCS-FE1 v3 — scheda front-end BUS SCS: come ordinarla su JLCPCB

> ✅ **Provata e funzionante** (dal 25/11/2026) con KinCony KC868-A6 e Seeed XIAO ESP32S3: vedi
> `docs/12-prove-effettuate.md`. Schema elettrico: `schema_scs-fe1_v3.pdf` / `.svg` / `.png`
> (generato da `gen_schematic.py`, controllato contro la netlist di `gen_board.py`).

> **v3 (3 novembre 2026, file riallineati il 5 novembre 2026) — sostituisce la v2, che NON funziona.**
> La v2 (file rimossi l'8 novembre 2026: non va mai ordinata) aveva i footprint di LM393 e transistor
> **specchiati** e il condensatore C1 sul nodo di misura. Dettagli in `docs/09-verifica-completa.md`.
>
> La verifica del 5 novembre 2026 ha corretto: **R7 fuori stock** (C123423 → C23163),
> **C5 da extended a basic** (C26413 → C15849), **posizione/rotazione CPL dei 3 connettori THT**
> (prima l'origine del footprint veniva scambiata per il centro), **pad SOD-323 troppo piccoli**
> e **cifre illeggibili in serigrafia**. Aggiunta la simulazione indipendente `simula_frontend.py`.
>
> **6 novembre 2026 — modifica al ricevitore (solo valori, piste e Gerber invariati).** Il riferimento
> del comparatore 2 (1,65 V) era fuori dal modo comune garantito dell'LM393 a 3,3 V (1,3 V su 0–70 °C).
> Ora: **R18 4,7k** (REF ≈ 1,05 V), **D5 BAT54WS** (stesso codice di D7), **R16 47k**, **C6 4,7 nF**.
> Nessun codice LCSC nuovo: cambia solo `jlc_bom.csv` / `jlc_bom_full.csv` (20 righe, sempre 36 pezzi).

## Cosa cambia nella v3

| | v2 | v3 |
|---|---|---|
| Footprint | specchiati (asse Y non invertito) | corretti, verificati nella vista reale dall'alto |
| Ricezione | partitore dopo il ponte con C1 da 100 nF (non vedeva i bit) | niente C1, TVS prima del ponte, **allungamento dell'impulso** (2° comparatore dell'LM393) |
| Trasmissione | 24 mA a bit UART pieni | **~220 mA a impulsi di 34 µs** (carico 100 Ω, come i dispositivi SCS), con limite di durata hardware |
| Ponte | 1N4148WS | M7 (1 A) |
| Massa | piste | **piano di massa** sul lato inferiore |
| Connettori | morsetto + header 1×5 | morsetto + header 1×5 + header 1×2 "TX+" |
| Dimensioni | 46 × 25 mm | 56 × 32 mm |
| Montaggio | 24 SMD | **36 SMD + 3 THT** |

## File da caricare

| File | Cosa contiene |
|---|---|
| `SCS-FE1_jlcpcb_gerbers.zip` | Gerber (F.Cu, B.Cu, F/B.Mask, F.Paste, F.SilkS, Edge.Cuts) + foratura `scs-fe1.drl` |
| `jlc_bom.csv` | componenti **SMD**: 20 righe, 36 pezzi, codici LCSC |
| `jlc_cpl.csv` | posizione e rotazione dei **36 SMD** (solo lato Top) |
| `jlc_bom_tht.csv` | i **3 connettori THT** (J1, J2, J3), con quantità |
| `jlc_cpl_tht.csv` | posizione e rotazione dei **3 THT** (centro reale, pin 1 corretto) |
| `jlc_bom_full.csv` | **tutti i 39 componenti** (SMD + THT) in un solo BOM |
| `jlc_cpl_full.csv` | **tutti i 39 componenti** in un solo CPL |
| `verifica_top.png` / `verifica_bottom.png` | rame ricostruito dai Gerber (controllo visivo) |
| `simula_frontend.py` | simulazione indipendente RX/TX/guasto (Python, senza dipendenze) |
| `gen_board.py` | sorgente della scheda: `python gen_board.py` rigenera tutto |
| `verifica_gerber.py` | verifica indipendente: `python verifica_gerber.py` |

**Caratteristiche**: 56 × 32 mm, 2 strati, 1,6 mm, montaggio solo lato superiore,
36 SMD + 3 THT, piste a 0°/45°/90° (segnale 0,25 mm, potenza 0,6 mm), isolamento minimo 0,24 mm,
17 vie 0,6/0,3 mm, piano di massa sul lato inferiore con un solo ponticello.
I pad dei diodi SOD-323 (D5, D7) sono stati portati a **0,9 × 0,6 mm** (erano 0,6 × 0,45 mm):
più facili da montare per JLCPCB e più robusti in caso di ripresa a mano.

---

## 1. Due modi per avere i 3 connettori (leggi prima di ordinare)

JLCPCB **non spedisce componenti sfusi**: o li monta, o li compri a parte. Entrambe le strade
possono arrivare in **una sola spedizione**.

### A. SMD montati da JLCPCB + 3 connettori saldati da te (consigliato per risparmiare)

1. Ordina **PCB + PCBA Economic, lato Top**, caricando `jlc_bom.csv` e `jlc_cpl.csv`
   (36 SMD). La scheda arriva con tutti i componenti SMD montati.
2. Ordina i 3 connettori da **LCSC** usando `jlc_bom_tht.csv`:
   `C474892` (J1), `C225480` (J2), `C225477` (J3) — quantità = numero di schede.
3. Chiedi a **LCSC support (support@lcsc.com)** di **combinare la spedizione** con l'ordine
   JLCPCB: servono stesso customer ID e stessa valuta; la richiesta va fatta **prima** che
   l'ordine LCSC parta. È il servizio ufficiale "Combine LCSC and JLCPCB Orders".
4. Salda a mano J1, J2 e J3 (9 punti in totale). Nessuna tariffa THT.

**Costo indicativo in più rispetto al solo SMT**: solo i connettori (~1,2 $ per 5 schede)
e la spedizione combinata. **Nessun** costo di montaggio THT.

### B. JLCPCB monta anche i THT (zero saldature)

1. Carica `jlc_bom_full.csv` e `jlc_cpl_full.csv` (39 componenti).
2. Nel preventivo attiva il montaggio **THT / hand soldering**. JLCPCB monta gli SMD in reflow
   e i THT a mano/onda nello stesso ordine.
3. Controlla l'anteprima: J2 **pin 1 (THR) in alto**, J1 pin 1 (pad quadrato) in alto,
   J3 pin 1 in alto (tabella §4).

**Costo indicativo in più**: 3 parti extended (≈ 9,2 $) + 3,58 $ di mano d'opera +
0,0164 $/giunto (9 giunti per scheda) ≈ **13–14 $ per 5 schede**.

### C. SMT only + connettori comprati altrove

Stessa scheda del punto A, ma i 3 connettori li compri in un negozio locale/Amazon.
Costo più basso di tutti, ma non arrivano nella stessa spedizione.

> **Consiglio**: se sai saldare 9 pin, la strada A è la più conveniente e ti dà anche la
> possibilità di sostituire un connettore senza dissaldare la scheda. La strada B è comoda
> se non vuoi toccare il saldatore.

---

## 2. Ordine (sequenza su jlcpcb.com)

1. **Order now → Add gerber file**: `SCS-FE1_jlcpcb_gerbers.zip`.
2. **Specifiche**: Layers 2 · 56 × 32 mm (rilevato) · FR-4 · 1,6 mm · HASL (con o senza piombo) ·
   quantità 5. Non servono impedance control, castellated holes, V-cut o panelizzazione.
3. **PCB Assembly**: attivo, lato **Top**, **Economic** va bene.
4. **BOM/CPL**:
   - strada A/C: `jlc_bom.csv` + `jlc_cpl.csv` (36 SMD);
   - strada B: `jlc_bom_full.csv` + `jlc_cpl_full.csv` (39 pezzi, SMD + THT).
   Non invertirli: il BOM va nello slot BOM, il CPL nello slot CPL.
5. **Parti extended SMT** (≈ 3,07 $ cad. di setup su Economic): `Q1` AO3422 (C37130),
   `D6` SMBJ30CA (C78418), `D5`+`D7` BAT54WS (C168799, un solo setup), `R7` 4,7 MΩ (C23163).
   Le altre SMD sono **Basic**. `C5` è passata da extended (C26413) a **basic C15849**
   (1 µF 50 V X5R 0603): risparmio di un setup.
6. **THT**:
   - strada A: **non** attivare il montaggio THT; ordina i connettori su LCSC e combina la spedizione;
   - strada B: attiva THT/hand soldering e carica il file full (oppure, se il form lo chiede,
     `jlc_bom_tht.csv` + `jlc_cpl_tht.csv`).
7. **Controlla l'anteprima** prima di pagare (§4). È l'ultima rete di sicurezza.

### Nota sulle scorte (verificata il 5 novembre 2026)

| Codice | Componente | Stato |
|---|---|---|
| C23163 | 4,7 MΩ 0603 1% (R7) | **in stock** (125k) — sostituisce C123423, esaurito |
| C15849 | 1 µF 50 V X5R 0603 (C5) | **basic**, 11,4 M in stock |
| C168799 | BAT54WS (D5, D7) | extended, ~2k in stock (2 per scheda): ordina presto |
| C78418 | SMBJ30CA (D6) | extended, ~29k in stock |
| C37130 | AO3422 (Q1) | extended, ~70k in stock |
| C474892 / C225480 / C225477 | J1 / J2 / J3 | extended, 15k–20k in stock |

Se `C168799` (BAT54WS) non fosse disponibile, **non** mettere un 1N4148WS al suo posto, né
in D7 né in D5: su D7 il gate di Q1 scende a 2,19 V (sotto i 2,5 V garantiti per
Rds(on) ≤ 200 mΩ); su D5 il nodo STR resterebbe a 0,8–1 V, troppo vicino a REF (1,05 V).
Un 1N5819WS basic dà 2,51 V sul gate, al limite: usalo solo se accetti questo margine.
Meglio aspettare il BAT54WS o usare un altro Schottky SOD-323 con Vf ≤ 0,3 V a 20 mA.

---

## 3. Costi indicativi (5 schede, novembre 2026)

Prezzi JLCPCB in USD, IVA esclusa, senza spedizione. I prezzi cambiano: guarda il totale
nel carrello. Voci Economic PCBA: setup 8,18 $, stencil 1,53 $, SMT 0,0016 $/giunto,
extended 3,07 $/tipo, mano d'opera THT 3,58 $ + 0,0164 $/giunto.

| Voce | A — SMT + THT a mano | B — SMT + THT montati |
|---|---:|---:|
| Setup PCBA + stencil | 9,71 $ | 9,71 $ |
| SMT 80 giunti × 5 schede | 0,64 $ | 0,64 $ |
| Componenti SMD (5 schede) | ≈ 2,2 $ | ≈ 2,2 $ |
| Setup extended SMT (4 tipi) | 12,28 $ | 12,28 $ |
| Setup extended THT (3 tipi) | — | 9,21 $ |
| Mano d'opera THT + 45 giunti | — | 4,32 $ |
| Componenti THT (5 schede) | ≈ 1,2 $ (LCSC) | ≈ 1,2 $ |
| PCB 5 pezzi 56×32 | ≈ 2 $ | ≈ 2 $ |
| **Totale indicativo** | **≈ 28 $** | **≈ 42 $** |

La differenza (~14 $) è quasi tutta il montaggio THT. Con 10 schede il costo per scheda
scende (setup e stencil si diluiscono), ma il totale sale.

---

## 4. Controllo dell'anteprima JLCPCB (fallo davvero, 2 minuti)

Nella schermata di assemblaggio ogni componente polarizzato ha un **pallino rosa = piedino 1**
e i diodi mostrano la **fascia del catodo** sul modello 3D. Con la scheda orientata come
nell'anteprima (scritta "SCS-FE1 V3" in alto a sinistra, morsetto a sinistra, header J2 sul
bordo destro):

| Componente | Dove deve essere | Perché |
|---|---|---|
| **U1** LM393 (in alto a destra, al centro) | pallino rosa sul piedino **in alto a sinistra** | pin 1 = uscita OUT1 |
| **Q1** AO3422 (centro, sotto) | pallino rosa sul piedino **in basso a destra** (dei 2 piedini sul lato destro) | pin 1 = Gate |
| **Q2** MMBT3904 (in basso, a destra del centro) | pallino rosa sul piedino **in basso a destra** | pin 1 = Base |
| **D1, D2** M7 (colonna di sinistra, prima e ultima riga) | fascia del catodo **a destra** | catodo verso VBT |
| **D3, D4** M7 (colonna di sinistra, righe centrali) | fascia del catodo **a sinistra** | catodo verso il bus |
| **D5** BAT54WS (sotto U1) | fascia del catodo **a sinistra** | catodo verso OUT1 |
| **D7** BAT54WS (vicino a Q1, verticale) | fascia del catodo **in alto** | |
| D6 SMBJ30CA | indifferente (bidirezionale) | |
| **J1** morsetto (a sinistra) | pad quadrato (pin 1) **in alto**, ingresso fili verso il bordo sinistro | 2 fili BUS, polarità indifferente |
| **J2** header 1×5 (bordo destro) | **THR in alto (pin 1)**, poi 3V3, RX, TX, GND | se è ruotato di 180° il pin 1 finisce in basso: non pagare |
| **J3** header 1×2 "TX+" | pin 1 (pad quadrato) **in alto** | ponticello TX+ |

Se anche **uno solo** non corrisponde, **non pagare**: scrivi all'assistenza JLCPCB indicando
il componente e la posizione corretta del piedino 1 presa da questa tabella. Per AO3422, M7 e
BAT54WS il footprint di riferimento JLC non era scaricabile al momento della generazione
(API EasyEDA bloccata): il controllo automatico ha usato quelli dello stesso package, quindi
su Q1 e D1–D4 l'occhio serve di più. **J1/J2/J3** sono invece verificati contro i footprint
JLC reali (file `jlc_cpl_tht.csv`, controllo `check_tht_cpl` in `gen_board.py`).

---

## 5. Verifiche fatte su questa versione

`python gen_board.py` (tutte superate):
- ingombri dei componenti (nessuna sovrapposizione, incluso il corpo dei THT)
- orientamento CPL: piedino reale (footprint JLC, vista dall'alto) sul pad giusto
- **posizione CPL THT**: centro reale e pin 1 di J1/J2/J3 sui fori del Gerber
- sbroglio completo, connettività per net, isolamenti esatti (pad tondi trattati come cerchi)
- distanza tra fori (vie e THT) ≥ 0,5 mm bordo-bordo, rame ≥ 0,3 mm dal bordo, profilo riletto

`python verifica_gerber.py` (indipendente: legge solo Gerber, foratura e CPL):
- circuito ricostruito dal rame **identico allo schema scritto per funzione** (21 net, 89 piedini)
- nessun corto, isolamento minimo 0,24 mm (F.Cu) / 0,28 mm (B.Cu)
- anelli dei fori ≥ 0,13 mm, piano di massa in un solo pezzo, nessuna isola flottante
- pasta saldante sotto tutti gli 80 terminali SMD, maschera aperta sulla pasta
- **il verificatore è stato provato con errori introdotti apposta** (LM393 ruotato, transistor
  ruotato, diodo invertito, corto, pista interrotta): li ha trovati tutti

`python simula_frontend.py` (modello transitorio a costanti concentrate):
- RX: impulsi bus da 34 µs, byte `A8 12 34 00 FF A3` decodificati correttamente a 9600 8N1
  con R/C ±10 %, VBT lento 20 µs, bus 28/23 V, bias 250 nA, bit 0 a 24 V con `thr 69` e
  livello di scarica di STR da 0,20 a 0,60 V; un bit "0" isolato resta basso 74–138 µs
  (≈ 100 µs nominale): copre il campionamento UART a 52 µs e finisce prima di quello del bit
  successivo (≈ 150 µs)
- modo comune LM393 a 3,3 V (max 1,3 V su 0–70 °C): REF 1,055 V e soglia `thr 70` 1,155 V,
  entrambi dentro (controllo automatico nella simulazione)
- TX: con BAT54WS il gate di Q1 resta ≥ 2,55 V durante i 9 bit "0" di fila (garanzia
  Rds(on) ≤ 200 mΩ a 2,5 V); corrente di carico ≈ 259 mA; con 1N4148WS scende a 2,19 V
  (per questo D7 resta BAT54WS); con 1N5819WS basic 2,51 V (al limite, non adottato)
- guasto TX bloccato basso: carico spento in 1,18 ms, energia in R12 7,7 mJ (< 1,8 ms / 9 mJ)

**Firmware**: lo sketch Arduino IDE compila con core **esp32 3.3.12** e partition scheme
**"Huge APP (3MB No OTA/1MB SPIFFS)"**: 1.710.006 byte = 54 % di 3 MB, RAM 19 %. Con la
partizione di default (1,2 MB) non ci sta: il partition scheme è obbligatorio (è scritto in
`firmware_arduino_ide/ISTRUZIONI.txt`).

**Gerber**: tutti i layer riletti con un parser esterno (gerbonara 1.6.3), unità mm,
bounding box coerenti, 26 fori (0,3 / 1,0 / 1,2 mm), nessun errore di sintassi.

---

## 6. Taratura della soglia (importante)

Il firmware genera un PWM su GPIO13; R13/R14 lo dividono per 2 e C5 lo filtra. La soglia
sul nodo IN1− vale `Vth = 0,0165 × thr` (thr in %). Il partitore R1/R2/R3 divide il bus
per 21, ma il ponte toglie ~1,4 V:

```
Vth(70%) = 1,155 V  ->  bus = 1,155 × 21 + 1,4 = 25,6 V
Vth(65%) = 1,073 V  ->  bus = 23,9 V
Vth(60%) = 0,990 V  ->  bus = 22,2 V
```

Quindi **`thr 70` non è 24 V ma ≈ 25,6 V**. Va bene se il bus a riposo è 27–28 V e il bit "0"
scende a 22 V, ma il margine verso il riposo è di soli ~1,5 V. In campo:
1. misura il livello di riposo e il livello del bit "0" (con oscilloscopio o con un altro
   strumento; la v3 **non** porta l'ADC del bus, quindi il comando `bus` è disabilitato);
2. scegli `thr` in modo che la soglia stia **a metà** tra i due livelli, e comunque
   **sotto** il livello di riposo (altrimenti il comparatore resta basso e non vede lo start);
3. verifica con `mon on`: devono comparire trame `FRAME A8 ...` valide premendo un pulsante.

Esempio: riposo 27 V (VX 1,219 V), bit 0 22 V (VX 0,981 V) → metà ≈ 1,10 V → `thr 67`.
Se il bit 0 scende solo a 24 V, la soglia va abbassata a `thr 65–69`, ma il margine si riduce.
Non serve toccare C6: anche in quel caso il basso di OUT2 resta ≥ 66 µs (simulato, caso
pessimistico). **Non aumentare C6**: già con 5,6 nF, nel caso limite opposto, il basso
invaderebbe il campionamento del bit successivo.

---

## 7. Avvertenze

- **Provata**: prodotta da JLCPCB e in funzione dal 25/11/2026 su un impianto reale, con la KinCony
  KC868-A6 e poi con la Seeed XIAO ESP32S3 (`docs/12-prove-effettuate.md`). Su quell'impianto i bit "0"
  scendono di soli ~2 V e la soglia giusta è `thr 74`: i livelli del tuo impianto si regolano con
  `thr auto` / `thr` (vedi §6).
- Richiede il **firmware ≥ 0.11.0** (trasmissione a impulsi). Con un firmware precedente la v3 non
  trasmette correttamente.
- BUS SCS = SELV, ma nel quadro c'è la 230 V: collega a impianto spento.
- **Fusibile**: la scheda non ha un fusibile on-board. Se Q1 va in corto, R12 (1206) porta 0,26 A,
  dissipa ~6,8 W e si interrompe facendo lei da fusibile (può annerire la scheda): nessun fusibile
  esterno la protegge, perché la corrente di guasto è la stessa degli impulsi TX. Un **fusibile da
  0,5 A in serie a uno dei due fili del BUS**, fuori dalla scheda e vicino al morsetto, resta utile
  contro i cortocircuiti veri (TVS o ponte in corto, cablaggio sbagliato), che altrimenti
  fermerebbero tutto l'impianto SCS.
- La TVS D6 (SMBJ30CA) regge 600 W/10 ms e clampa a 48,4 V; il ponte M7 è da 1 A. Con J3 chiuso
  (50 Ω, ~440 mA) restano entro i limiti, ma non tenere il TX attivo a lungo: il firmware lo fa
  solo a impulsi e il gate è accoppiato in alternata (si spegne da solo in ~1,2 ms).

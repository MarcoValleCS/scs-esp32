# 01 — Hardware: front-end per il BUS SCS + ESP32

> ✅ **Lo schema valido è quello della PCB SCS-FE1 v3, nel §0 qui sotto** (sorgente:
> `hardware/pcb/gen_board.py`, ordine: `hardware/pcb/README_JLCPCB.md`; schema disegnato:
> `hardware/pcb/schema_scs-fe1_v3.pdf`).
> Dal §1 in poi c'è la versione storica (v1/v2, millefori; il vecchio `schema_frontend.svg` è stato
> rimosso): **non va usata**,
> ha due difetti di progetto (C1 sul nodo di misura, trasmissione a bit UART pieni). Vedi `docs/09`.

## 0. Schema v3 (PCB SCS-FE1 v3)

**Come è fatto il segnale** (misure pubbliche e driver del gateway SCSGate): bus a riposo ≈ 27–28 V;
un bit "0" è un **impulso di ~34 µs** in cui il bus scende a ≈ 22 V, all'inizio dei 104 µs del bit
(9600 bit/s, 8N1, LSB per primo); un "1" è bus a riposo. I dispositivi trasmettono caricando il bus con
circa 100 Ω per la durata dell'impulso.

```
 BUS ─ J1 ─┬─ D6 SMBJ30CA (bidirezionale, tra i 2 fili, PRIMA del ponte; clamp 48 V)
           └─ ponte D1..D4 (M7, 1 A) ──> VBT (+) / GND (−)     [nessun condensatore su VBT]

 RX:  VBT ─ R1 47k ─ R2 47k ─┬─ VX ─ R3 4,7k ─ GND            VX = VBT/21 (28 V → 1,33 V)
                               ├─ C2 100 pF ─ GND
                               └─ R4 100k ─ IN1+ (U1 pin 3) ─ R7 4,7M ─ OUT1   (isteresi ≈ 1,6 V sul bus)
      THR (PWM GPIO13) ─ R13 10k ─ IN1− (pin 2) ─ R14 10k ∥ C5 1 µF ─ GND      (soglia 0..1,65 V)
      OUT1 (pin 1) ─ R6 10k ─ 3V3
      allungamento: OUT1 ─|<─ D5 BAT54WS ─ STR ;  STR ─ R16 47k ─ 3V3 ;  STR ─ C6 4,7 nF ─ GND
      comparatore 2: IN2+ (pin 5) = STR, IN2− (pin 6) = REF ≈ 1,05 V (R17 10k verso 3V3, R18 4,7k verso GND)
      OUT2 (pin 7) ─ R19 10k ─ 3V3 ;  OUT2 ─ R20 470k ─ STR (isteresi) ;  OUT2 ─ R8 100 Ω ─ RX (J2.3) ─ C3 100 pF ─ GND

 TX:  TX (J2.4) ─ R9 10k ─ 3V3 (riposo alto) ;  TX ─ R10 4,7k ─ base Q2 (MMBT3904, emettitore a GND)
      collettore Q2 = NA ─ R11 2,2k ─ 3V3 ;  NA ─ C7 4,7 nF ─ GATE ;  GATE ─ R21 220k ─ GND ;  GATE ─|<─ D7 BAT54WS (clamp Schottky) ─ GND
      Q1 AO3422 (55 V, Rds(on) ≤ 200 mΩ garantiti a Vgs 2,5 V): G = GATE, S = GND, D = LD ;  VBT ─ R12 100 Ω (1206) ─ LD
      J3 "TX+" (aperto): chiuso aggiunge R15 100 Ω in parallelo a R12

 J2 (header 1×5): 1 THR · 2 3V3 · 3 RX · 4 TX · 5 GND        U1 LM393 alimentato dal 3V3, C4 100 nF
```

**Come funziona**
- **RX**: il comparatore 1 confronta il bus (VX) con la soglia del firmware (`thr`; attenzione:
  `thr 70` corrisponde a ≈ **25,6 V** sul bus, non 24 V, perché il ponte toglie ~1,4 V — vedi §0.1).
  Ad ogni impulso "0" OUT1 va basso e, tramite D5 (Schottky), scarica subito C6 a ≈ 0,3 V; quando
  l'impulso finisce C6 si ricarica da R16 e il comparatore 2 torna alto quando STR supera REF.
  Risultato: un bit "0" isolato diventa basso per ≈ 100 µs (simulato 74–138 µs nei casi limite) e la
  UART dell'ESP32, che campiona a metà bit (52 µs), legge i byte normalmente; il basso finisce prima
  del campionamento del bit successivo (≈ 150 µs). Simulato con componenti ±10 %, bus lento, bit "0"
  poco profondi e livello di scarica di STR da 0,20 a 0,60 V: decodifica sempre corretta.
- **Perché REF ≈ 1,05 V** (modifica del 6 novembre 2026): l'LM393 alimentato a 3,3 V garantisce il
  modo comune degli ingressi solo fino a VCC − 1,5 V = 1,8 V a 25 °C e VCC − 2,0 V = **1,3 V** su
  0–70 °C (datasheet onsemi). Basta che **un** ingresso di ogni comparatore resti in quell'intervallo:
  per il comparatore 1 è la soglia (`thr 70` = 1,155 V), per il comparatore 2 è REF. Con il vecchio
  REF a 1,65 V (R18 10k) l'uscita di OUT2 non era garantita, soprattutto al freddo. D5 è diventato
  Schottky perché STR deve scendere ben sotto REF (con un 1N4148 resterebbe a 0,8–1 V).
- **TX**: a riposo il pin TX è alto → Q2 acceso → NA basso → MOSFET spento. Per ogni bit "0" il firmware
  porta TX basso per 34 µs: NA sale, il fronte passa da C7 al gate e il MOSFET carica il bus con 100 Ω
  (≈ 220 mA). **Sicurezza**: il gate è accoppiato in alternata (C7 + R21): se il pin restasse basso per un
  guasto, il MOSFET si spegne da solo in ≈ 1,2 ms (energia in R12 ≈ 7,7 mJ, simulata) e il bus torna
  libero. Con il clamp BAT54WS il gate resta ≥ 2,55 V anche in una trama tutta di bit "0" (simulazione
  5 novembre 2026): sopra i 2,5 V a cui il datasheet AOS garantisce Rds(on) ≤ 200 mΩ, quindi la corrente
  sul bus è quella del resistore (≈ 220 mA). **Non** sostituire D7 con un 1N4148WS: il gate scende a
  ≈ 2,2 V e la garanzia Rds(on) non vale più. Senza 3,3 V (A6 spenta o cavo staccato) il MOSFET non
  può accendersi.
- **Ponte e protezioni**: la TVS è tra i due fili del bus (bidirezionale perché il bus non è
  polarizzato); su VBT non ci sono condensatori, così il partitore segue i bit (costante di tempo ≈ 6–9 µs,
  data dalle capacità di M7 e MOSFET; la decodifica regge fino a 20 µs). Il partitore assorbe 0,28 mA dal bus.

### 0.1 Taratura della soglia `thr` (v3)

Il PWM su GPIO13 viene diviso da R13/R14 (10k/10k) e filtrato da C5: la tensione su IN1− vale
`Vth = 0,0165 × thr` (thr in %). Il partitore R1/R2/R3 divide per 21, ma il ponte toglie ~1,4 V:

| `thr` | Vth su IN1− | Livello del bus |
|---:|---:|---:|
| 60 | 0,990 V | ≈ 22,2 V |
| 65 | 1,073 V | ≈ 23,9 V |
| 70 | 1,155 V | ≈ 25,6 V |
| 75 | 1,238 V | ≈ 27,4 V |

La soglia deve stare **tra** il livello di riposo (27–28 V) e il livello del bit "0" (≈ 22 V),
meglio a metà: con riposo 27 V e bit 0 22 V il punto centrale è ≈ 1,10 V → `thr 67`.
Se la soglia supera il livello di riposo, il comparatore resta basso anche senza impulsi e la
UART non vede lo start: è l'errore più comune. La v3 **non** porta l'ADC del bus, quindi il
comando `bus` del firmware è disabilitato; usa `mon on` e `thr` per la taratura.

Il front-end ha due funzioni:

1. **RX (ascolto)**: leggere il livello del bus e portarlo a logica 3,3 V compatibile con l'UART dell'ESP32.
2. **TX (pilotaggio)**: "caricare" il bus con una corrente limitata quando l'ESP32 invia bit "0".

Il bus è **non polarizzato** (ogni dispositivo può essere collegato nei due versi), quindi in ingresso si
usa un **ponte raddrizzatore**: il circuito vede sempre la polarità giusta.

> Regola d'oro del collaudo: **monta e prova prima solo la sezione RX**. Quando il firmware "sente" le trame,
> aggiungi la sezione TX.

---

## 1. Schema a blocchi

```
 BUS  o--------------------------o
 (2 fili, 27 Vcc, non polarizzato)
      |                          |
   [ponte D1 4×1N4148]      [TVS 33 V opz.]
      |                          |
    VBUS+ --------------------- GND  (nostro riferimento)
      |              |
   partitore       filtro
      |              |
   [comparatore LM393]   →  RX (3,3 V)  → ESP32 GPIO16
                                             ↑ UART 9600 8N1
   [driver TX: inverter + NPN a corrente limitata]
      ↑                                      |
   TX (3,3 V) ←──────────────────────────── ESP32 GPIO17
```

Alimentazione: l'ESP32 (e quindi il front-end) è alimentato da **USB 5 V esterno**.
Il front-end assorbe pochi mA a riposo (~13 µA dal bus per il partitore + ~2 mA dal 3,3 V dell'ESP32 per il comparatore).

## 2. Schema elettrico dettagliato (perfboard / millefori)

### 2.1 Ingresso bus e protezioni

```
 BUS1 o----+----|>|----+----|>|----+----o VBUS+
           |   D1a      |   D1c      |
           |            |            |
           +----|<|-----+----|<|-----+----o GND (bus-, nostro riferimento)
           |   D1d      |   D1b      |
           |            |            |
 BUS2 o----+------------+------------+
                       |
                  [TVS SMBJ33A]  (opzionale ma consigliata: tra VBUS+ e GND)
                  [C1 100 nF]    (tra VBUS+ e GND, vicino al ponte)
```

> ❌ **Correzione (verifica di novembre 2026, `docs/09` §1.1)**: **non montare C1** e metti la TVS
> **bidirezionale (SMBJ33CA) tra BUS1 e BUS2, prima del ponte**. Un condensatore (o la capacità della
> TVS) tra VBUS+ e GND, dopo il ponte, tiene la tensione al valore di picco: il partitore non vede più
> i bit "0" degli altri dispositivi (si vede solo l'eco della propria trasmissione).

D1 = ponte a 4 diodi **1N4148** (o equivalenti rapidi; i 1N4004 funzionano ma più lenti).
Il bus fornisce la 27 V: dopo il ponte `VBUS+ ≈ 26 V`.

### 2.2 RX — lettura con comparatore LM393 (alimentato a 3,3 V)

```
 VBUS+ --[R1a 1M0]--[R1b 1M0]--o--Vx--[R2 100k]--GND
                                 |
                              [C2 100 pF]        (filtro anti-spike)
                                 |
                                GND

 Vx -----[R3 100k]------------------------o IN1+ (pin 3)   LM393 (U1)
                                           |                pin 8 Vcc → +3,3 V, con C5 100 nF a GND
  THR (PWM ESP32) --[R13 10k]--o THR_DIV --o IN1- (pin 2)    pin 4 GND
                              |          |                (canale 2 non usato: pin5/pin6 → GND, pin7 libero)
                         [R14 10k]   [C5 1uF]
                              |          |
                             GND        GND
 OUT1 (pin 1) --[R5 10k a 3,3V]----o
                                   |
 isteresi [R6 4M7] da OUT1 a IN1+ |
                                   |
 OUT1 --[R7 1 k]--+--o RX ESP32 (GPIO16)
                  |
               [C6 1 nF]
                  |
                 GND
```

- Partitore: `Vx = VBUS × 100k / 2,1M ≈ VBUS/21` → con bus in riposo (~26 V) `Vx ≈ 1,25 V`.
- **v2: la soglia è generata dal firmware** (PWM 4 kHz su GPIO13 → partitore R13/R14 10k/10k → filtro C5 1 µF):
  `V_soglia = 0,5 × PWM`, da 0 a 1,65 V (0 % … 100 %). **Niente trimmer**: si tarature con
  `thr <0..100>` (o dallo slider in Home Assistant). Vedi §5 Taratura.
- *Variante v1 (con trimmer 10 kΩ): 3V3—trimmer—wiper—[R4 100k]→IN1−, con R5 10k di pull-up.
  Se hai già la v1 stampata continua a usarla così com’è: il firmware v2 gestisce entrambe
  (senza `thr` la soglia resta quella del trimmer).*
- `R6` crea un'isteresi (≈ 0,1 V su Vx, ≈ 2 V sul bus) per evitare "battito" su rumore.
- Uscita pulita, **idle HIGH** (bus alto = 1 logico), compatibile con l'UART dell'ESP32.

### 2.3 TX — pilotaggio del bus a corrente limitata (~24 mA)

```
 TX ESP32 (GPIO17) --+---------o
                     |
                  [R9 10k]  pull-up a +3,3 V ("stato sicuro" durante il boot: linea alta)
                     |
                     +--[R8 4k7]--o-- base Q2 (2N3904)
                                   |
                          emettitore Q2 → GND
                          collettore Q2 --o-- base Q1 (BC337)
                                             |
                                          [R10 4k7]  pull-up a +3,3 V
                                             |
 Q1 (BC337): emettitore --[Re 100 Ω]-- GND    (corrente ≈ (2,9 − 0,7)/100 ≈ 22 mA)
             collettore --[D2 1N4148]-- VBUS+   (D2 opzionale, consigliata)
```

Logica di funzionamento:

| GPIO17 (UART) | Q2 | base Q1 | Q1 | Bus |
|---|---|---|---|---|
| HIGH (riposo / bit "1") | ON | LOW | OFF | non caricato (bus alto) |
| LOW (start bit / bit "0") | OFF | HIGH | ON | caricato → il bus scende |

- La corrente di pilotaggio è data da `I ≈ (Vbase − 0,7) / Re`; con **Re = 100 Ω → ~22 mA**.
  Se il test in campo non producesse effetto, prova **68 Ω (~34 mA)** oppure **47 Ω (~50 mA)**
  (restando entro le capacità dissipative: il transistor lavora solo in brevi burst).
- `R9` tiene la linea alta (quindi Q1 spento = stato sicuro) quando l'ESP32 è in reset/ non alimentato.
- **Mai** tenere il pilotaggio attivo a lungo: il firmware lo fa solo per pochi ms per trama.

### 2.4 Misura livelli bus (opzionale ma consigliata)

```
 Vx --[R11 100 k]--+-- GPIO34 (solo input, ADC1)
                   |
                [C7 10 nF]
                   |
                  GND
```

Serve per la modalità `bus` del firmware: mostra il livello in riposo e il livello durante l'attività
(scala ≈ ×21). È lo strumento con cui regoli la soglia del comparatore senza oscilloscopio.

---

## 3. Distinta base (BOM) indicativa

| Q.tà | Componente | Note | Costo indicativo |
|---|---|---|---|
| 1 | ESP32 DevKitC / WROOM-32 dev board | va benissimo un clone | 5–8 € |
| 1 | LM393 (SOIC-8 o DIP-8) | comparatore; alternativa: TLV1701, MCP6541 | 0,5 € |
| 2 | Resistenza **10 kΩ** + 1 condensatore **1 µF** | soglia RX pilotata dal firmware (v2, niente trimmer) | 0,1 € |
| 1 | BC337-40 (TO-92) | driver TX | 0,2 € |
| 1 | 2N3904 (TO-92) | inverter | 0,1 € |
| 4 | 1N4148 | ponte raddrizzatore | 0,1 € |
| 1 | 1N4148/BAV21 | D2 serie TX | 0,1 € |
| 1 | SMBJ33A (opz.) | TVS bus | 0,5 € |
| — | R: 4×1M0, 100k, 10k, 4k7, 1k | 1/4 W | 0,5 € |
| — | C: 100 nF, 100 pF, 1 nF, 10 nF | ceramici | 0,5 € |
| 1 | Morsettiera 2 poli 3,5/5 mm | ingresso BUS | 0,5 € |
| 1 | Millefori / basetta | + scatolina isolante | 2–3 € |

**Totale ≈ 10–15 €** (ESP32 incluso). Serve inoltre un alimentatore USB 5 V per l'ESP32.

> ⚠️ Nei pressi del quadro: usa una **scatola isolante** e tieni il front-end lontano dai conduttori
> di rete 230 V. I fili del BUS possono correre negli stessi tubi della 230 V: non toccare nulla
> a impianto "vivo" se non sei certo di cosa stai facendo.

---

## 4. Collegamenti (riepilogo)

| Segnale | ESP32 | Front-end |
|---|---|---|
| RX (bus → ESP32) | GPIO16 | OUT1 del comparatore (via R7 1k) |
| TX (ESP32 → bus) | GPIO17 | ingresso inverter (R9/R8) |
| **THR (soglia)** | GPIO13 (v2) | partitore R13/R14 + filtro C5 → IN1− del comparatore |
| 3,3 V | 3V3 | Vcc LM393, pull-up |
| GND | GND | GND del front-end (lato ponte) |
| ADC (opz.) | GPIO34 | partitore Vx (via R11) |
| BUS | — | morsettiera verso i 2 fili del bus SCS |

Collega il front-end **vicino** a un morsetto BUS dell'impianto: dietro un pulsante a muro SCS
(lì i fili sono già disponibili) oppure nel quadro centrale. Meglio se entro 1–2 m, con i due fili
del bus possibilmente twistati; il cavo USB può essere lungo.

---

## 5. Taratura e verifica (procedura)

> **Nota per la v3**: i valori di questa sezione sono quelli storici della v2. Sulla v3 la soglia
> predefinita è `thr 70` (≈ 25,6 V sul bus, non 24 V) e la taratura corretta è descritta in §0.1;
> il vecchio `thr 50` (≈ 18,7 V) è troppo basso per un bit "0" a 22 V e non va usato come default.

1. **Solo RX montata** (niente Q1/Q2/D2/Re). Alimenta l'ESP32 da USB, collega il bus.
2. Apri il monitor seriale 115200 → comando `bus` → leggi i valori:
   - **livello di riposo** atteso ≈ 26–28 V (dopo il ponte);
   - **premi un pulsante a muro**: il livello minimo mostrato è il livello del bit "0".
3. Regola la soglia in modo che stia **circa a metà** tra i due livelli
   (tipico: riposo 26 V, bit 0 tra 10 e 20 V). Verifica: comando `mon on` e
   premi un pulsante → devono comparire righe `FRAME A8 ...` legittime (checksum OK).
   - **v2 (soglia PWM)**: comando `thr 50` (0–100 %) e alza/abbassa di 5 punti finché le trame sono pulite.
     Default: 50 % (soglia ≈ 0,82 V → ≈ 17 V sul bus).
   - **v1 (trimmer)**: ruota il trimmer lentamente a impianto in ascolto (pulsanti premuti);
   - prova ad aumentare l'isteresi (R6 → 2M2) o ridurla (R6 → 10M);
   - controlla col multimetro che `Vx` cambi tra riposo e attività;
   - in ultima istanza, se hai un oscilloscopio, guarda la forma d'onda su VBUS+.
5. **Aggiungi la sezione TX** e prova il primo comando verso una luce "sacrificabile":
   `send 2 5 on` (sostituisci A/PL con quelli reali del tuo impianto).
   - Se la luce non reagisce: prova `Re = 68 Ω` poi `47 Ω`;
   - verifica con l'oscilloscopio (o col comando `bus`) che durante l'invio il bus si "abbassi";
   - verifica che il comando sia quello giusto: nel monitor compare anche l'eco della tua trama
     e (tipicamente) una trama di stato `B8` dell'attuatore: se compare lo stato, il comando è arrivato.

---

## 6. Varianti e piani B

### 6.1 Percorso B — nessun reverse engineering: interfaccia contatti + relè

BTicino produce interfacce che "traducono" contatti tradizionali in comandi BUS:

- **F428** — interfaccia di comando 2 moduli DIN, **2 contatti indipendenti** NO/NC,
  alimentazione dal **BUS SCS 18–27 Vcc**, assorbimento 9 mA (scheda tecnica MQ00283).
- **3477** — interfaccia contatti (serie storica) per pulsanti/interruttori tradizionali.

Con un ESP32 + 2 (o più) **relè/contatti puliti** pilotati in parallelo ai contatti del F428,
si ottiene il controllo completo **senza toccare il protocollo**. Il vincolo è che i contatti
devono essere **configurati** (con MyHome Suite / configuratore dell'impianto) per comandare gli
attuatoti desiderati. Ideale per chi ha già il progetto MyHome o l'installatore disponibile.

### 6.2 Front-end con transceiver KNX TP1 (da valutare, non testato in questo progetto)

Esistono integrati che implementano il livello fisico TP1 (stessa famiglia del bus a 2 fili a 27–29 V):

- **onsemi NCN5110** — "analog only IC … acts as a bit transceiver. The MAC layer being pushed to
  the micro-controller" (chi fa il lavoro di decodifica è il micro) — ideale in teoria per un bus
  "UART-like" come SCS; pin RXD/TXD verso l'ESP32, più rete di componenti del datasheet.
- **onsemi NCN5130 / NCN5120**, **ST STKNX** (kit **EVALKITSTKNX** con header Arduino).

⚠️ Sono chip progettati per la codifica di linea **KNX**, non per SCS: prima di acquistarli verifica
che il segnale SCS passi in modo trasparente (fattibilità non verificata in questo progetto).
La strada del front-end discreto descritta sopra è quella collaudabile con gli strumenti di questo repo.

### 6.3 La scheda del progetto originale

Il progetto [salviador/Biticino](https://github.com/salviador/Biticino) mostra due schede ("gialla"
per Arduino e "verde" per ESP8266) che fanno la stessa conversione bus↔UART. Se non vuoi costruire
il front-end, puoi provare a chiedere all'autore del progetto (c'è una issue aperta proprio su questo);
il firmware di questo repository è compatibile con qualunque front-end che presenti **UART 9600 8N1**
con **idle HIGH** su RX.

---

## 7. Sicurezza

- Lavora **a impianto spento** quando colleghi/ scolleghi i fili del bus (basta togliere l'alimentatore
  del BUS; il resto dell'impianto elettrico non va toccato).
- Non caricare il bus con correnti "a caso": parti da Re = 100 Ω e sali solo se necessario.
- Tieni una protezione (TVS) e non superare i limiti dei transistor indicati.
- Il progetto è sperimentale: se qualcosa non funziona, **scollega il front-end** e l'impianto SCS
  torna esattamente come prima (è un carico passivo aggiuntivo, sempre spento a riposo).

# BOM — Lista completa dell'hardware necessario

Progetto **SCS-ESP32** (controllo luci/utenze su BUS SCS BTicino con una KinCony KC868-A6 o una Seeed XIAO ESP32S3, senza gateway; per la XIAO vedi `docs/12-xiao-esp32s3.md`).

> ✅ **Versione attuale: PCB SCS-FE1 v3. I 36 SMD sono montati da JLCPCB; i 3 connettori THT
> li monta JLCPCB (strada B) oppure li saldi tu (strada A, più economica).**
> La distinta esatta con i codici LCSC è in `hardware/pcb/jlc_bom.csv` (36 SMD) e
> `hardware/pcb/jlc_bom_tht.csv` (3 connettori); per l'ordine completo ci sono anche
> `jlc_bom_full.csv` + `jlc_cpl_full.csv`. Come ordinarla: `hardware/pcb/README_JLCPCB.md` §1.
> Da comprare a parte servono solo: **5 jumper wire Dupont** (femmina-femmina / femmina-maschio) verso la
> A6, **1 jumper wire femmina-femmina** di riserva per il ponticello J3 "TX+", il cavo bipolare del BUS
> e l'alimentatore 12 V della A6 (§2–3).
>
> Le sezioni §1 e §6–7 qui sotto descrivono la **versione storica** su breadboard/millefori (v1/v2):
> **non costruirla**, ha i difetti descritti in `docs/09`.

| Rif. (v3) | Componente | LCSC |
|---|---|---|
| U1 | LM393DR2G (SOIC-8) | C7955 |
| Q1 | AO3422 MOSFET 55 V, Rds(on) garantito a 2,5 V (SOT-23) | C37130 |
| Q2 | MMBT3904 (SOT-23) | C20526 |
| D1–D4 | M7 1 A 1000 V (SMA), ponte | C95872 |
| D5, D7 | BAT54WS Schottky (SOD-323) | C168799 |
| D6 | SMBJ30CA TVS bidirezionale (SMB) | C78418 |
| R1, R2, R16 | 47 kΩ 0603 | C25819 |
| R4 | 100 kΩ 0603 | C25803 |
| R6, R9, R13, R14, R17, R19 | 10 kΩ 0603 | C25804 |
| R7 | 4,7 MΩ 0603 (C23163, in stock; C123423 era esaurito) | C23163 |
| R8 | 100 Ω 0603 | C22775 |
| R3, R10, R18 | 4,7 kΩ 0603 | C23162 |
| R11 | 2,2 kΩ 0603 | C4190 |
| R12, R15 | 100 Ω 1206 (carico TX) | C17901 |
| R20 | 470 kΩ 0603 | C23178 |
| R21 | 220 kΩ 0603 | C22961 |
| C2, C3 | 100 pF 0603 | C14858 |
| C4 | 100 nF 0603 | C14663 |
| C5 | 1 µF 50 V X5R 0603 (basic; prima C26413 extended) | C15849 |
| C6, C7 | 4,7 nF 0603 | C53987 |
| J1 | morsettiera a vite 3,5 mm 2 poli KF350 (THT) | C474892 |
| J2 | header maschio 1×5 2,54 mm (THT) | C225480 |
| J3 | header maschio 1×2 2,54 mm (THT) | C225477 |

**Legenda:** ✅ obbligatorio · 🔶 fortemente consigliato · ⬜ opzionale/alternativa
Prezzi indicativi IVA esclusa, per singolo pezzo (2026). Nelle quantità sono inclusi 1–2 pezzi di ricambio
per i componenti da pochi centesimi.

---

## 1. Interfaccia BUS SCS ("front-end") ✅

### 1.1 Ingresso, protezioni e alimentazione

| Q.tà | Componente | Valore / nota | Dove si usa |
|---|---|---|---|
| 1 | Morsettiera **a vite** 2 poli | passo 3,5 mm (**LCSC C474892**, KF350-3.5-2P) — ordina pure a JLCPCB (vedi `hardware/pcb/README_JLCPCB.md` §2) | ingresso BUS SCS (polarità indifferente) |
| 6–7 | Diodo **1N4148** | (4 per il ponte + 1 serie TX + ricambi) | ponte raddrizzatore D1, diodo D2 |
| 1 | **TVS SMBJ33A** | bidirezionale/unidirezionale 33 V | protezione transitori sul BUS ⬜🔶 |
| 3 | Condensatore ceramico **100 nF** | 50 V | C1 (bus), C5 (Vcc LM393), ricambio |
| 1 | Condensatore ceramico **10 nF** | 50 V | filtro sulla soglia del comparatore ⬜ |

### 1.2 Sezione RX (ricezione) ✅

| Q.tà | Componente | Valore / nota | Dove si usa |
|---|---|---|---|
| 1 | **LM393** | comparatore doppio, DIP-8 (comodo su breadboard) o SOIC-8 | cuore del front-end RX |
| 1 | Zoccolo DIP-8 | — | per l'LM393 (consigliato) |
| 2 | Resistenza **10 kΩ** | R13/R14: partitore della soglia (v2, senza trimmer) — **LCSC C25804** | soglia di comparazione |
| 1 | Condensatore **1 µF** | 0603, filtro RC sulla soglia (v2) — **LCSC C26413** | soglia di comparazione |
| 1 | **Trimmer 10 kΩ** | solo per la v1 (3296W, **LCSC C48641779**): taratura manuale | soglia (v1) |
| 2 | Resistenza **1 MΩ** | 1/4 W, 1% | R1a, R1b (partitore dall'alto) |
| 3 | Resistenza **100 kΩ** | 1/4 W | R2 (basso del partitore), R3 (verso IN1+), R4 (dal trimmer, v1) |
| 1 | Resistenza **10 kΩ** | 1/4 W | R5 (pull-up uscita OUT1) |
| 1 | Resistenza **4,7 MΩ** | 1/4 W | R6 (isteresi OUT1 → IN1+) |
| 1 | Resistenza **1 kΩ** | 1/4 W | R7 (serie verso il pin RX dell'ESP32) |
| 1 | Condensatore ceramico **100 pF** | 50 V | C2 (filtro sul nodo Vx) |
| 1 | Condensatore ceramico **1 nF** | 50 V | C6 (filtro uscita RX) |

### 1.3 Sezione TX (pilotaggio) — si aggiunge dopo il collaudo RX ✅

| Q.tà | Componente | Valore / nota | Dove si usa |
|---|---|---|---|
| 1 | Transistor **2N3904** | TO-92 (NPN, inverter) | Q2 |
| 1 | Transistor **BC337-40** | TO-92 (NPN, driver BUS) | Q1 |
| 1 | Resistenza **10 kΩ** | 1/4 W | R9 (pull-up linea TX a 3,3 V — stato sicuro al boot) |
| 2 | Resistenza **4,7 kΩ** | 1/4 W | R8 (serie verso base Q2), R10 (pull-up base Q1) |
| 1 | Resistenza **100 Ω** | 1/4 W | Re (corrente di pilotaggio ≈ 24 mA) |
| 1+1 | Resistenza **68 Ω** e **47 Ω** | 1/4 W | alternative di Re (≈ 34 mA / 50 mA) se serve più "forza" |

### 1.4 Montaggio

| Q.tà | Componente | Nota |
|---|---|---|
| 1 | **Breadboard** 400/830 punti | per la prima versione e i test (nessuna saldatura) |
| 1 kit | **Fili jumper Dupont** | maschio-maschio e maschio-femmina |
| 1 | **Pin header 1×5 2,54 mm** verticale (**LCSC C225480**) | usato dalla PCB SCS-FE1 v2 come J2 (cavi Dupont verso la A6: GND, RX, 3V3, TX, THR) |
| 1 | **Basetta millefori** ~5×7 cm | per la versione definitiva da installare |
| 1 | **Scatolina isolante** (o guaina + nastro) | contiene il front-end vicino al BUS |
| — | Guaina termorestringente assortita | isolamento giunzioni |
| 1–2 m | **Cavo bipolare intrecciato** | per portare i 2 fili del BUS fino al front-end |

> **Variante "zero saldature"**: se compri la PCB SCS-FE1 su JLCPCB con il servizio di montaggio THT
> (`jlc_bom_full.csv` + `jlc_cpl_full.csv`), i **3** pezzi THT (morsettiera a vite + header 1×5 + header 1×2)
> arrivano **già montati** e non serve né saldatore né breadboard: restano i **36 SMD** montati da loro
> e il cablaggio con morsettiera a vite + Dupont. La soglia si regola da software (`thr 0..100`).
> Se preferisci risparmiare e saldare tu i 3 connettori, ordina solo gli SMD (`jlc_bom.csv` + `jlc_cpl.csv`),
> compra i connettori su LCSC (`jlc_bom_tht.csv`) e chiedi la spedizione combinata: vedi
> `hardware/pcb/README_JLCPCB.md` §1 (strade A e B).

---

## 2. Scheda di controllo e alimentazione

| Q.tà | Componente | Nota | Stato |
|---|---|---|---|
| 1 | **KinCony KC868-A6 v1.4SP** (ESP32-WROOM-32) | la scheda che hai già | ✅ posseduta |
| 1 | **Alimentatore 12 V DC 0,5–1 A** | morsetto della A6: serve per il funzionamento stabile (l'USB da solo non basta su tutte le revisioni) | ✅ da procurarsi se manca |
| 1 | Cavo **USB** per la A6 | per programmazione + monitor seriale (chip CH340C) | ✅ posseduto (usato finora) |
| 1 | Alimentatore USB 5 V 2 A | in alternativa alla 12 V per test da banco ⬜ | |

---

## 3. Collegamenti alla scheda KinCony

| Q.tà | Componente | Nota | Stato |
|---|---|---|---|
| 1 kit | **Connettori JST XH 2,54 mm** (o pigtail) | per le porte "TEM./HUMI. 1/2" della A6 — verificare il tipo esatto sulla tua revisione; in alternativa **salda i fili sulle piazzole** (lato saldature) o riutilizza i 2 fili già collegati per il test | 🔶 |
| 1 kit | Fili Dupont femmina-femmina / femmina-maschietto | collegamenti A6 ↔ front-end | ✅ |
| 4 | Fili ~20–30 cm | RX, TX, 3,3 V, GND (dal front-end alla A6) | ✅ |

---

## 4. Attrezzatura da lavoro

| Q.tà | Strumento | Nota | Stato |
|---|---|---|---|
| 1 | **Lettore USB-UART** (FTDI/CH340/CP2102) | per collaudare la RX dal PC (`scs_tool.py sniff`) | ✅ posseduto |
| 1 | **Multimetro** | taratura e controlli (fortemente consigliato) | 🔶 |
| 1 | **Saldatore** + stagno 0,6–0,8 mm + pompetta/treccia | per millefori e fili | ✅ |
| — | Tronchesino, pinzette, spellafili | — | ✅ |
| 1 | **PC** con Arduino IDE | già usato per il collaudo scheda | ✅ |
| 1 | Oscilloscopio o **logic analyzer 8 ch** (clone + Sigrok/PulseView) | utile solo in caso di debug difficile ⬜ | |

---

## 5. Alternative / piani B (non necessari adesso) ⬜

| Prodotto | Uso | Costo indic. |
|---|---|---|
| onsemi **NCN5110** (o NCN5120/NCN5130) + componenti del datasheet | front-end "a chip" KNX TP1 (da verificare su SCS) | 10–15 € |
| ST **STKNX** / kit **EVALKITSTKNX** | front-end alternativo certificato TP1 | 60–90 € |
| BTicino **F428** (o 3477) + 2 relè | pilotaggio tramite ingresso contatti (nessun reverse engineering) | 40–70 € |
| Gateway usato **MH202 / F454** + OpenWebNet | integrazione "ufficiale" senza elettronica | 50–120 € |

---

## 6. Costi indicativi del front-end (percorso A)

| Blocco | Costo |
|---|---|
| LC: LM393, trimmer, transistor, diodi | ~2 € |
| Resistenze e condensatori | ~1 € |
| TVS + morsettiera | ~1 € |
| Breadboard + jumper + millefori + scatolina | ~8–10 € |
| **Totale** (esclusi A6 e alimentatore 12 V) | **~12–15 €** |

Dove comprare: componente singolo → negozio di elettronica locale / RS / Mouser / DigiKey / Amazon;
kit (breadboard, jumper, JST, millefori) → Amazon/AliExpress.

---

## 7. Ordine di montaggio consigliato

1. **Sezione RX** su breadboard → collaudo con pulsante a muro (lettore USB-UART o A6, `mon on`).
2. **Sezione TX** → prova `send A PL on`.
3. Passaggio su **millefori** + scatolina (versione definitiva).
4. (Solo a fine collaudo) installazione vicino al quadro con i 2 fili del BUS.

Riferimenti: `docs/01-hardware.md` (schema dettagliato), `docs/03-messa-in-servizio.md` (procedura di collaudo).

---

## 8. Filodiffusione multiroom (AMP504) ⚪

Un nodo per stanza; dettagli, file per JLCPCB e firmware in
[`multiroom-amp/README.md`](multiroom-amp/README.md).

| Cosa | Quantità | Note |
|---|---|---|
| Scheda AMP504 montata da JLCPCB | 1 per stanza | 57 SMD da `multiroom-amp/jlc_bom.csv` |
| Morsettiera a vite 3,5 mm 2 poli KF350 | 2 per stanza | C474892 (o montate da JLCPCB con `jlc_bom_full.csv`) |
| Seeed XIAO ESP32-S3 (antenna esterna) | 1 per stanza | ESP32-S3R8, 8 MB flash, 8 MB PSRAM |
| Header maschio 1×7, passo 2,54 mm | 2 per stanza | distanziale da 2,5 mm |
| Alimentatore DIN 24 V | 1 | 2,5 A bastano per 6 nodi (40 W tutti a fondo scala), mai sopra 25 V |
| Dayton Audio PC83-8 (3", 8 Ω) | 1 per stanza | Parts Express 295-156; ~16 € a dicembre 2026. Con i file pronti R10 = 4,7k, R11 = 3,3k; per tenere il diffusore BTicino da 22 Ω vedi la variante nel README |
| Copertura stampata (piastra A + coperchio B) | 1 per stanza | `multiroom-amp/copertura/`, per scatola BTicino 506E; PETG, ~120 g (sottile) o ~220 g (profonda) se stampata piena |
| Viti M3,5 × 25 per scatole da incasso + rondelle larghe DIN 9021 M4 (4,3 × 12) | 4 + 4 per stanza | piastra A sulle linguette della 506E |
| Viti autofilettanti svasate 3 × 12 mm | 4 per stanza | coperchio B sulle colonnine di A |
| Viti autofilettanti testa tonda 2,9 × 6,5 mm | 4 per stanza | driver sul distanziale (spessore flangia + 5 mm) |
| Gommapiuma adesiva a celle chiuse 9 × 3 mm | ~1 m per stanza | tra muro e A, tra A e B |
| Ovatta di poliestere, silicone o stucco | poco | ovatta nella cassa, sigillante per i tubi della scatola |

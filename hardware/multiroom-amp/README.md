# AMP504 — nodo multiroom da incasso per la filodiffusione BTicino

> ⚪ **Disegnata e verificata al calcolo, non ancora prodotta né provata** (8/12/2026).
> Nessuna misura reale. Prima di ordinarne sei, fanne montare due e provale al banco (§8).

La scheda prende il posto dell'amplificatore della filodiffusione BTicino Living Light (L4481/L4485)
di una stanza. Riceve la musica in Wi-Fi da **Music Assistant** (Sendspin, anche Spotify Connect) e
pilota un diffusore **Dayton Audio PC83-8 (8 Ω)** al posto di quello vecchio, alimentata dai **24 V**
già presenti nell'impianto. Sta in una **scatola 504E**, dietro i 2 moduli liberi accanto al termostato.
Il diffusore va in una **copertura stampata in 3D** montata sulla scatola BTicino 506E del vecchio
diffusore (§12, cartella `copertura/`). Con una sola coppia di resistenze diverse la stessa scheda
pilota invece il **diffusore BTicino da 22 Ω** già installato (§4).

```
24 V ─ J1 ─ PTC 0,5 A ─ SS34 ─┬──────────────── TPA3118D2 (BTL, 400 kHz) ─ LC 22 µH/470 nF ─ J2 ─ diffusore 8 Ω
                              │                         ▲
                              └─ AP63205 5 V ─┬─ XIAO ESP32-S3 ─ I2S ─ PCM5102A ─ somma L+R ─┘
                                              └─ XC6206 3,3 V (parte analogica del DAC)
```

## 1. Caratteristiche

| | |
|---|---|
| Dimensioni | **44 × 52 mm**, angoli R2, 2 strati, 1,6 mm, componenti solo sopra |
| Componenti | **57 SMD** (30 righe di BOM) + **2 morsettiere THT** + XIAO ESP32-S3 (la monti tu) |
| Piste | 405 segmenti a 0°/45°/90°, 88 vie, piano di massa sul lato inferiore (90 % della scheda) |
| Alimentazione | 24 V DC (massimo **25 V**), fusibile ripristinabile 0,5 A, diodo contro l'inversione, TVS 24 V |
| Consumo a 24 V (stima) | pausa 36 mA (0,85 W) · acceso in silenzio 68 mA · musica ~94 mA · fondo scala 279 mA |
| Potenza massima | **4,3 W su 8 Ω** a volume 100 % (~90 dB a 1 m con il PC83-8): è il tetto del circuito, il diffusore regge 30 W. Variante 22 Ω: **3,75 W** sul diffusore BTicino da 6 W |
| Finale | TI **TPA3118D2**, un canale a ponte (BTL), modulazione BD a 400 kHz, guadagno 20 dB |
| DAC | TI **PCM5102A**, I2S 48 kHz, i due canali sommati in mono con resistenze |
| Controllo | Seeed **XIAO ESP32-S3** su pin header, firmware ESPHome (`esphome/`) |

## 2. Ingombro nella scatola 504E

| | mm |
|---|---|
| Scatola BTicino 504E (dati del catalogo) | esterno 132 × 74 × 51,3, profondità interna ~50 |
| Spazio di 2 moduli liberi | ~45 di larghezza, ~69 di altezza interna |
| Scheda | 44 (lungo i moduli) × 52 |
| Componente più alto | morsettiere KF350 ~10, condensatore C1 8,0, induttori 4,5 |
| XIAO sopra la scheda | 1,6 PCB + 2,5 distanziale dell'header + 5,0 XIAO ≈ **9,1** |
| Sotto la scheda | punte dei THT ~1,5 → serve un distanziale isolante di 2–3 mm |
| **Totale** | **~13–15 su ~50**: restano oltre 30 mm per i cavi e il retro dei copriforo |

La scheda va **piatta sul fondo** dietro i 2 moduli ciechi: il telaio si toglie per posarla e si
rimonta sopra, quindi la scheda non deve passare dalla finestra dei moduli. Le morsettiere sono sul
lato destro (cavi da destra), la XIAO in alto a sinistra con l'USB-C verso il bordo superiore.

## 3. File

| File | Cosa contiene |
|---|---|
| `AMP504_jlcpcb_gerbers.zip` | Gerber (rame, maschere, pasta, serigrafia, profilo) + foratura `amp504.drl` |
| `jlc_bom.csv` / `jlc_cpl.csv` | i **57 SMD**: codici LCSC, posizione e rotazione (lato Top) |
| `jlc_bom_tht.csv` / `jlc_cpl_tht.csv` | le **2 morsettiere** J1, J2 (C474892) |
| `jlc_bom_full.csv` / `jlc_cpl_full.csv` | **tutti i 59 componenti** montati da JLCPCB in un solo BOM/CPL |
| `preview_top.png` / `preview_bottom.png` | anteprima della scheda dal generatore |
| `verifica_top.png` / `verifica_bottom.png` | rame ricostruito dai Gerber (controllo visivo) |
| `simulazioni_filtro.png` | risposta del filtro d'uscita su 8 Ω e su 22 Ω |
| `progetto.py` | dati della scheda: componenti, posizioni, net, BOM |
| `gen_amp.py` | `python gen_amp.py` rigenera Gerber, BOM, CPL e fa i controlli (~1 minuto) |
| `verifica_gerber.py` | verifica indipendente dai Gerber: `python verifica_gerber.py` |
| `simulazioni.py` | calcoli di guadagno, filtro, correnti e potenze: `python simulazioni.py` |
| `esphome/` | firmware: `common/amp504_base.yaml` + un file corto per stanza |
| `copertura/` | copertura stampata per il PC83-8: `python gen_copertura.py` rigenera gli STL e i controlli (§12) |

## 4. Come ordinarla su JLCPCB

Scheda: 2 strati, 44 × 52 mm, 1,6 mm, HASL senza piombo, colore a piacere.

**Variante del diffusore.** I file di questa cartella sono per un diffusore da **8 Ω** (PC83-8).
Cambiano solo due resistenze, scelte da `DIFFUSORE_OHM` in `progetto.py`; il circuito stampato è
lo stesso:

| Diffusore | `DIFFUSORE_OHM` | R10 | R11 | Potenza a volume 100 % |
|---|---|---|---|---|
| Dayton PC83-8, 8 Ω (file pronti) | `8` | 4,7k (C23162) | 3,3k (C22978) | 4,3 W (1,6 W se poi ci colleghi un 22 Ω) |
| BTicino originale, 22 Ω | `22` | 10k (C25804) | 5,1k (C23186) | 3,75 W |

Per la variante 22 Ω metti `DIFFUSORE_OHM = 22` e rilancia `python gen_amp.py`: cambiano solo i
file BOM. **Mai la variante 22 Ω con un diffusore da 8 Ω**: darebbe 10,3 W e porterebbe gli
induttori vicino alla saturazione.
Montaggio: **PCBA Economic, lato Top**. Il TPA3118, il PCM5102A, l'AP63205 e gli induttori sono
componenti *Extended* (piccolo costo fisso per codice). Controlla la disponibilità al momento
dell'ordine: l'8/12/2026 il TPA3118D2DAPR (C46497) aveva circa 28.700 pezzi a magazzino.

**A. JLCPCB monta solo gli SMD (consigliato).** Carica `jlc_bom.csv` e `jlc_cpl.csv`. Le 2
morsettiere (C474892, 2 per scheda) le compri su LCSC insieme all'ordine e le saldi tu: 4 punti.

**B. JLCPCB monta anche le morsettiere.** Carica `jlc_bom_full.csv` e `jlc_cpl_full.csv` e attiva
il montaggio THT nel preventivo.

La XIAO ESP32-S3 (versione con antenna esterna) **non** è nel BOM: si compra a parte e si salda su
pin header (§5).

**Prima di pagare, controlla l'anteprima del montaggio** (vista dall'alto). Le rotazioni sono state
ricavate dalle anteprime EasyEDA delle pagine JLCPCB dei componenti, ma l'ultima parola è la tua:

| Componente | Cosa guardare |
|---|---|
| U4 TPA3118D2 (HTSSOP-32) | pin 1 **in alto a sinistra**; il pad termico centrale coperto |
| U3 PCM5102A (TSSOP-20) | pin 1 **in basso a sinistra** |
| U1 AP63205 (TSOT-23-6) | pin 1 **in basso a sinistra** |
| U2 XC6206 (SOT-23) | pin 1 e 2 a sinistra, il piedino singolo (3, VIN) **a destra** |
| D1 SS34, D2 SMBJ24A, D3 B5819W | banda del catodo a **sinistra** |
| C1 100 µF polimerico | il **+ a destra**, verso D1 |

Se un componente appare ruotato, correggi solo la colonna *Rotation* del CPL nell'editor di JLCPCB.

## 5. Montaggio

1. **XIAO ESP32-S3 su pin header**: 2 strisce da 7 pin maschio, lato corto nella scheda AMP504,
   distanziale di plastica (2,5 mm) in mezzo, XIAO sopra. Sotto la XIAO ci sono solo componenti
   bassi (≤ 1,5 mm). Taglia le punte che sporgono sopra la XIAO.
2. **Antenna**: l'FPC della XIAO va verso il frontale, lontano da parti metalliche e dai cavi della
   230 V. Il sensore *Segnale Wi-Fi* dice se basta: sotto −75 dBm lo streaming può interrompersi.
3. **Isolamento**: sotto la scheda un distanziale o un foglio isolante (punte dei THT). Se il
   termostato accanto è a **230 V**, la scheda (bassa tensione) deve stare separata dai suoi
   conduttori: guaina sui fili, setto o un guscio stampato intorno alla scheda.

## 6. Collegamenti

| Morsetto | Serigrafia | Cosa |
|---|---|---|
| J1 (in basso a destra) | `+24V` (morsetto inferiore), `GND` | alimentazione 24 V DC |
| J2 (sopra J1) | `SPK-` (inferiore), `SPK+` | diffusore (8 Ω con i file pronti, 22 Ω con l'altra variante) |

- **Tensione**: 24 V nominali, **mai sopra 25 V**. Il TPA3118 è dato fino a 26 V e il TVS comincia
  a condurre da 26,7 V. Se l'alimentatore DIN ha il trimmer, lascialo a 24 V.
- **Alimentatore per 6 nodi**: con musica ~14 W in tutto, tutti al massimo 40 W (1,7 A). Un
  24 V / 2,5 A basta; un 4–5 A è abbondante.
- **Diffusore**: l'uscita è **a ponte**. Nessuno dei due fili va a massa né in comune con un altro
  diffusore o amplificatore: ogni diffusore ha la sua coppia di fili dedicata.

## 7. Firmware (ESPHome + Music Assistant)

File in `esphome/`:

- `common/amp504_base.yaml` — parte comune a tutti i nodi (audio, controllo del finale, sensori).
- `amp504-soggiorno.yaml` — esempio di nodo: copialo per ogni stanza (`amp504-cucina.yaml`, …) e
  cambia `nome`, `nome_amichevole` e il nome della chiave API.
- `secrets.yaml.esempio` — le voci che servono in `secrets.yaml` (che non va pubblicato).

Richiede **ESPHome 2026.11** o più recente (`sendspin`, `media_source`, `speaker_source`) e
**Music Assistant 2.11.0b4** o più recente. Il nodo compare da solo in Music Assistant come player
Sendspin; da lì si raggruppano le stanze, e il plugin Spotify Connect di Music Assistant rende i
player (o i gruppi) visibili nell'app Spotify.

Il primo caricamento si fa con il cavo USB-C della XIAO, poi in Wi-Fi (OTA).

**Come comanda il finale**

| Evento | Sequenza |
|---|---|
| Accensione della scheda | SDZ basso (resistenza da 4,7k), MUTE alto, DAC in soft-mute |
| Play | SDZ alto con MUTE alto → 150 ms → MUTE basso → DAC attivo |
| Pausa / fine | DAC in soft-mute → MUTE alto subito → dopo **60 s** SDZ basso (32 mA in meno) |
| FAULTZ basso | finale spento, nuovo tentativo dopo 2 s, al massimo 3 volte; poi resta spento fino al prossimo play |

In Home Assistant compaiono anche *Guasto amplificatore*, *Amplificatore acceso*, *Temperatura
ESP32* e *Segnale Wi-Fi* (diagnostica). Il volume massimo non va limitato in software: a 100 % il
diffusore riceve 4,3 W (3,75 W nella variante 22 Ω). Se con bassi forti a volume alto il PC83-8
"sbatte", metti un passa-alto a ~80 Hz nell'equalizzatore del player in Music Assistant (§12).

| Segnale | Pin XIAO | GPIO | Note |
|---|---|---|---|
| XSMT (soft-mute del DAC) | D2 | GPIO3 | pin di strapping: la R5 da 10k verso GND lo tiene al livello di default |
| LRCK | D3 | GPIO4 | |
| MUTE (TPA3118) | D4 | GPIO5 | R15 100k verso GND |
| SDZ (TPA3118) | D7 | GPIO44 | RX della UART0: il log va sulla USB. R13 4,7k vince la pull-up interna al reset |
| FAULTZ (TPA3118) | D8 | GPIO7 | open drain, pull-up interna |
| BCK | D9 | GPIO8 | |
| DIN | D10 | GPIO9 | |

## 8. Prima accensione e collaudo al banco

1. Senza XIAO e senza diffusore, alimentatore da banco a 24 V con limite a **100 mA**: senza la
   XIAO la scheda consuma pochi mA (stima ~5–10 mA). Misura **5 V** su C4 (uscita del buck),
   ~4,7 V sul foro 5V della XIAO (dopo il diodo B5819W) e **3,3 V** su C10.
2. Monta la XIAO, carica il firmware dal PC, controlla nel log che Wi-Fi e API si colleghino.
3. Collega un diffusore (o una resistenza da 8 Ω / 10 W) e alza il limite a 0,5 A. Volume basso,
   poi sale: a 100 % devono esserci ~5,9 V efficaci ai capi del diffusore e ~280 mA a 24 V con un
   tono (variante 22 Ω: resistenza da 22 Ω, ~9,1 V e ~250 mA).
4. Lascialo suonare un'ora a volume alto in una scatola chiusa e guarda la *Temperatura ESP32* e,
   se puoi, la temperatura del TPA3118 (termometro IR o termocoppia sul chip).
5. Prova pausa e play: non devono esserci colpi nel diffusore.

## 9. Scelte del circuito

- **Un solo canale a ponte (BTL)** del TPA3118D2, modulazione BD a 400 kHz (MODSEL e AM0–AM2 a
  massa). Il canale destro non è usato: RINP e RINN sono uniti e portati a un condensatore da 1 µF,
  così stanno fermi senza componenti in più. LINP e LINN non vanno mai a massa direttamente: è il
  modo in cui il chip sceglie la modalità PBTL.
- **Mono con resistenze**: L e R del DAC passano da 470 Ω + 2,2 nF (filtro a 154 kHz) e da 22k
  ciascuno verso un nodo comune con 10k a massa. I due canali non sono mai cortocircuitati.
- **Tetto di potenza in hardware**: rete di somma × guadagno 20 dB. Con R10 4,7k la somma vale
  0,280 → 5,9 V efficaci, cioè 4,3 W su 8 Ω; con R10 10k vale 0,433 → 9,1 V, 3,75 W su 22 Ω.
  Vale anche con il volume al massimo: per questo PLIMIT è collegato a GVDD (nessun limite di
  tensione in più) e il firmware non deve limitare il volume. Su 8 Ω il tetto tiene il picco negli
  induttori a 1,41 A, il 69 % della saturazione.
- **Impedenze d'ingresso uguali**: R11 cambia con R10 perché LINP e LINN vedano la stessa
  impedenza (8 Ω: 3,31k e 3,30k; 22 Ω: 5,29k e 5,10k, entro il 10 %), così il controllo di
  tensione continua del TPA3118 non scatta per sbaglio.
- **Alimentazione**: fusibile ripristinabile 0,5 A, diodo Schottky SS34 in serie contro
  l'inversione, TVS SMBJ24A, condensatore polimerico 100 µF vicino ai pin di potenza del TPA3118.
  Il 5 V viene da un buck AP63205 (con B5819W verso la XIAO, così l'USB-C collegato non alimenta il
  resto della scheda), il 3,3 V analogico del DAC da un LDO XC6206 dedicato.
- **Filtro d'uscita** 22 µH (Sunlord SWPA6045, Isat 2,05 A) + 470 nF per lato: risonanza a
  49,5 kHz, −48 dB a 800 kHz (in modulazione BD il residuo è al doppio della frequenza di
  commutazione). A 20 kHz: −0,70 dB su 8 Ω, +1,15 dB su 22 Ω; va bene per entrambi.
- **GPIO scelti per la planarità** delle piste intorno al TPA3118; SDZ su GPIO44 con pull-down da
  4,7k perché al reset il GPIO44 ha una pull-up interna e il finale deve restare spento.

## 10. Verifiche fatte (8/12/2026)

| Verifica | Esito |
|---|---|
| `gen_amp.py`: ingombri e componenti sotto la XIAO, orientamento delle parti polarizzate rispetto al Gerber, centro e pin 1 dei THT, sbroglio completo, connettività, distanze, rame dentro il profilo | ✅ |
| `verifica_gerber.py`: circuito ricostruito dai Gerber con uno schema scritto a parte, per funzione (43 net, 186 piedini, 6 volutamente liberi), nessun corto, 171 aperture di pasta, isolamento minimo 0,16 mm, rame a ≥ 0,46 mm dal bordo, 22 vie termiche sotto il TPA3118 | ✅ |
| Prova della verifica: con U4 ruotato, D1 ruotato o due condensatori scambiati la verifica fallisce | ✅ |
| `simulazioni.py`, varianti 8 Ω e 22 Ω: guadagno, impedenze d'ingresso, filtro con 470 nF e 330 nF, correnti negli induttori, consumi, PTC, temperatura del TPA3118 (+53…+76 °C a fondo scala con sinusoide continua su 8 Ω), PC83-8 in cassa chiusa | ✅ |
| `copertura/gen_copertura.py`, versioni sottile e profonda: interferenze tra piastra, coperchio, driver, scatola 506E, linguette e viti, distanze minime, volume d'aria, stampa senza supporti | ✅ (con misure stimate di driver e linguette, §12) |
| ESPHome 2026.11.2 sulla YAML di esempio: `esphome config` e compilazione completa (ESP-IDF 5.5.6) | ✅ compila: RAM 33 %, flash 33 % (1,3 MB) |

## 11. Cosa non è verificato

- **Nessun prototipo**: nessuna misura di rumore, colpi all'accensione, temperatura reale nella
  scatola chiusa, emissioni.
- Le rotazioni dei componenti nel CPL vanno confermate sull'anteprima JLCPCB (§4).
- Sendspin in ESPHome è ancora sperimentale; il firmware compila ma non è stato caricato su una scheda vera.
- La portata del Wi-Fi dall'interno della scatola a muro dipende dalla casa.
- La massima temperatura ammessa per il termostato accanto non è nota: la scheda dissipa ~0,9 W in
  pausa e ~2 W con musica.
- **Copertura**: non stampata né provata. Sono stimati il magnete, la flangia e la sospensione del
  PC83-8, la posizione delle linguette della 506E (ricavata da una foto del catalogo) e la sua
  apertura interna. Il volume, e quindi i bassi, sono calcolati, non misurati.

## 12. Diffusore Dayton PC83-8 e copertura stampata

Il **Dayton Audio PC83-8** è un full range da 3" (8 Ω, 30 W, 83,8 dB/2,83 V, Fs 82 Hz) con telaio
quadrato da 83 mm. Va davanti alla scatola da incasso **BTicino 506E** (3+3 moduli, 108 × 118 ×
51,5 mm) del vecchio diffusore, dentro una copertura stampata che fa anche da cassa chiusa.

Ci sono due versioni, con gli stessi pezzi e lo stesso montaggio. Cambia solo quanto il driver
entra nella scatola:

| | Sottile | Profonda |
|---|---|---|
| Driver | il magnete entra nella scatola | il magnete resta davanti alla piastra |
| Sporge dal muro | **19 mm** | **65 mm** |
| Aria dietro il cono (tubi sigillati) | 0,57 L: Qtc 1,26, −3 dB a ~119 Hz | 1,26 L: Qtc 0,97, −3 dB a ~101 Hz |
| Escursione a volume 100 % (Xmax 2 mm) | 2,1 mm a 136 Hz | 2,9 mm a 86 Hz |
| Plastica (pezzi pieni) | A ~41 g, B ~80 g | A ~56 g, B ~167 g |

La sottile ha bassi meno profondi e un po' più gonfi. La profonda scende di più ma sporge di più.
Ingombro di entrambe: 124 × 134 mm (copre la scatola con 8 mm di margine).

| File in `copertura/` | Cosa contiene |
|---|---|
| `piastra_A_sottile.stl`, `piastra_A_profonda.stl` | piastra che si avvita alle 4 linguette della scatola, con 4 colonnine (già orientata: dorso sul piatto) |
| `coperchio_B_sottile.stl`, `coperchio_B_profonda.stl` | coperchio con griglia esagonale e distanziale per il driver (già orientato: faccia a vista sul piatto) |
| `anteprima_3d_*.png`, `anteprima_sezione_*.png` | viste di controllo, sezioni con muro, scatola, linguette e driver |
| `gen_copertura.py` | `python gen_copertura.py` rigenera tutto; le misure (scatola, viti, driver) sono in cima al file |

**Com'è fatta.** La 506E ha 4 linguette metalliche per le viti, due per fianco. Dalla foto del
catalogo i fori stanno a circa ±48 mm in orizzontale e ±24 mm in verticale dal centro (**stima, da
misurare**). La piastra A ha 4 finestre che coprono centri vite da 45,5 a 48,75 mm in orizzontale e da
21 a 31 mm in verticale. Ogni vite stringe con una rondella larga, e il foro centrale lascia passare il
cestello del driver. Il driver si avvita da dietro sul distanziale del coperchio B. B si fissa con
4 viti svasate negli angoli del frontale, che entrano nelle colonnine di A. Le colonnine fanno da
battuta, quindi la gommapiuma tra A e B si schiaccia sempre di 1 mm. L'aria dietro il cono è
l'interno di B più la scatola nel muro.

**Da comprare, per ogni copertura**:
- il PC83-8;
- 4 viti per scatole da incasso M3,5 × 25 con 4 rondelle larghe DIN 9021 M4 (4,3 × 12 mm), per fissare A alle linguette;
- 4 viti autofilettanti svasate 3 × 12 mm, per fissare B sulle colonnine;
- 4 viti autofilettanti a testa tonda 2,9 × 6,5 mm, per fissare il driver sul distanziale (lunghezza = spessore della flangia + 5 mm);
- ~1 m di gommapiuma adesiva a celle chiuse 9 × 3 mm;
- un po' di ovatta di poliestere;
- silicone o stucco per i tubi.

**Stampa**: PETG (il PLA si ammorbidisce già verso 55 °C), strato 0,2 mm, 3 perimetri, riempimento
20–30 %. Gli STL sono già orientati e non servono supporti (controllato dal generatore).

**Montaggio**

1. Togli il vecchio diffusore. **Sigilla i tubi** che entrano nella scatola, intorno ai fili, con
   silicone o stucco: l'aria della scatola fa parte della cassa, e se passa nei tubi sotto 80 Hz il
   cono si muove molto di più (5,9 mm calcolati contro 2 mm di Xmax).
2. Gommapiuma sul **dorso** di A lungo il bordo, nella fascia che appoggia sul bordo della scatola e
   sull'intonaco. Avvita A alle 4 linguette con viti e rondelle larghe, e stringi finché la
   gommapiuma è schiacciata, senza piegare la piastra. I fili escono dal foro centrale.
3. Gommapiuma sulla **faccia** di A lungo il bordo (fascia da 9 mm): ci appoggia il bordo di B.
4. Sul distanziale di B un giro di gommapiuma sottile o un cordone di silicone neutro, poi il driver
   con il cono verso la griglia e le 4 viti 2,9 × 6,5. Collega i fili: `SPK+` al morsetto rosso (+).
5. Un po' di ovatta nella scatola, intorno al magnete, senza toccare il retro del cono.
6. Appoggia B sulle colonnine e avvita le 4 viti svasate.

Con un tono a 50 Hz a volume medio non devono uscire soffi dai bordi.

**Volume massimo**: a 100 % con bassi forti il cono supera di poco Xmax (2,1 mm nella sottile, 2,9 mm
nella profonda). Vuol dire più distorsione, non un guasto immediato. Se lo senti, metti un passa-alto
a ~80 Hz (sottile: ~100 Hz) in Music Assistant.

**Prima di stampare**:
- **misura la scatola**: interasse orizzontale e verticale dei fori delle linguette, profondità
  dal filo del muro al fondo;
- **misura il PC83-8** quando arriva: profondità, spessore della flangia, diametro del magnete,
  sporgenza della sospensione.

Correggi i valori in cima a `gen_copertura.py` (`VITE_X`, `VITE_Y`, `SCATOLA_PROF`, `DRV_*`) e
rilancia `python gen_copertura.py`: deve finire con *tutti i controlli ok*. Nella versione sottile il
magnete resta a 4,6 mm dal fondo, calcolato su 45 mm di profondità: se la scatola è meno profonda
il controllo lo segnala.

## Fonti

- TI TPA3118D2: <https://www.ti.com/product/TPA3118D2>
- TI PCM5102A: <https://www.ti.com/product/PCM5102A>
- Diodes AP63205: <https://www.diodes.com/part/view/AP63205>
- Seeed XIAO ESP32S3: <https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/>
- Componenti JLCPCB: TPA3118D2DAPR <https://jlcpcb.com/partdetail/C46497>,
  PCM5102APWR <https://jlcpcb.com/partdetail/C107671>, AP63205WU-7 <https://jlcpcb.com/partdetail/C2071056>,
  SWPA6045S220MT <https://jlcpcb.com/partdetail/C83454>, 220 nF 0402 <https://jlcpcb.com/partdetail/C915854>
- BTicino 504E: <https://catalogue.bticino.com/BTI-504E-EN>
- BTicino 506E (dimensioni e foto con le linguette): <https://www.bticino.com/products/bt-506e>
- Dayton Audio PC83-8 (dati, parametri Thiele-Small, cassa consigliata):
  <https://www.parts-express.com/Dayton-Audio-PC83-8-3-Full-Range-Poly-Cone-Driver-295-156>
- ESPHome Sendspin: <https://esphome.io/components/sendspin/> ·
  <https://esphome.io/components/media_source/sendspin/> ·
  <https://esphome.io/components/media_player/speaker_source/> ·
  <https://esphome.io/components/speaker/i2s_audio/>

# Scatola DIN da 1 modulo — SCS-FE1 v3 + XIAO ESP32S3

> ✅ **Stampata e provata il 12/12/2026** da **Marco Capitanio ("Cap")**: la PCB SCS-FE1 v3 e la
> XIAO entrano, il coperchio chiude e la USB-C è accessibile dal fondo. Foto nella sezione
> [Foto](#foto).

| File | Cosa è |
|---|---|
| `scatola_base.stl` | corpo con i ganci per la guida DIN (già orientato per la stampa: sul fianco) |
| `scatola_coperchio.stl` | coperchio laterale (già orientato: faccia esterna sul piatto) |
| `scatola_base.step`, `scatola_coperchio.step`, `scatola.step` | gli stessi pezzi in **STEP** (solidi veri, in posizione di montaggio), da aprire in FreeCAD, Fusion, Onshape, AutoCAD… |
| `scatola.FCStd` | **modello FreeCAD modificabile** (Part Design: operazioni con nome e misure) + ingombri di PCB, connettori, XIAO e spina USB-C |
| `gen_enclosure.py` | sorgente parametrico: rigenera gli STL e controlla che niente tocchi |
| `esporta_step.py` | rigenera il modello FreeCAD e gli STEP dalle quote di `gen_enclosure.py` e li confronta |
| `anteprima_profilo.png`, `anteprima_3d.png` | viste di controllo |
| `foto_aperta.jpg`, `foto_interna.jpg`, `foto_chiusa.jpg`, `foto_profilo.jpg` | la stampa e il montaggio del 12/12/2026 |

## Foto

| Scatola chiusa | Interno: PCB v3 + XIAO |
|---|---|
| ![Scatola DIN chiusa](foto_chiusa.jpg) | ![Interno con PCB e XIAO](foto_aperta.jpg) |

| Profilo e gancio DIN | Dettaglio interno |
|---|---|
| ![Profilo e gancio DIN](foto_profilo.jpg) | ![Dettaglio interno](foto_interna.jpg) |

*Stampa e montaggio di prova del 12/12/2026, a cura di Marco Capitanio ("Cap").*

**Ingombro del corpo**: 17,8 × 90 × 56 mm (i ganci DIN aggiungono ~4 mm dietro e la linguetta di sgancio
~4 mm sotto). Il frontale è alto 44,6 mm (finestra del coperchio del quadro: 45 mm) e la spalla sta a
44 mm dalla guida, come negli interruttori automatici. Va su guida **TS35 × 7,5**.
Il frontale sporge di 12 mm oltre la spalla, meno degli automatici: lo sportello del quadro chiude.

La **USB-C è sul fondo**: la XIAO sta in basso davanti, con la presa rivolta verso il basso. La spina entra
da sotto, dentro il quadro, e il cavo scende verso la canalina. Basta un caricatore USB da 0,5–1 A con un cavo
da USB-A a USB-C. Una spina dritta sporge 3–4 cm sotto la scatola: se lo spazio sotto è poco, usa un cavo
con spina a 90°. La presa è modellata con la sporgenza reale di **1,80 ± 0,10 mm** e la finestra del fondo
è **11 × 8,9 mm** (apertura consigliata Seeed: 11 × 8 mm).

## Stampa

- **PETG o ASA**. Il PLA non va bene: nel quadro fa caldo e la molla di aggancio in PLA si crepa. La molla è spessa
  1,6 mm (`MOLLA_T`): agganciandola si piega dell'1,8 % circa, che il PETG e l'ASA reggono.
- Ugello 0,4, strati 0,2 mm, **4 perimetri** (le pareti sono da 1,6 mm), riempimento 30–40 %.
- **Senza supporti**: tutti i profili (ganci, molla, culle) sono nel piano degli strati. Unica eccezione:
  il foro del cavo bus (Ø 5,4 mm) è orizzontale rispetto agli strati; conviene stamparlo a goccia/ovale o
  aggiungere un supporto solo lì. Le due asole di scarico per lo stagno della XIAO hanno un ponte corto
  da 1,8 mm, che si stampa senza supporti.
- Viteria: **4 viti M2 × 10 a testa svasata** (DIN 965). Si filettano da sole nei fori da 1,7 mm; non stringere troppo.

## Prima di montare

- **PCB**: i pin dei connettori sotto la scheda devono sporgere al massimo **1,8 mm** (tagliali se sono più
  lunghi: il KF350 ha pin da 4,5 mm, gli header J2/J3 ~3 mm). Il morsetto J1 può essere alto al massimo
  10,5 mm (il KF350-3.5-2P è 8,8 mm).
- **J2**: i cavetti dupont non ci stanno (troppo alti per un modulo). Salda 5 fili direttamente sui pin di J2.
  Il ponticello su J3 invece ci sta.
- **XIAO**: meglio senza pin, con i fili saldati sulle piazzole. Se ha già i pin, tagliali a ~1,5 mm sotto la
  plastica e salda i fili sui monconi. Collegamenti come in `docs/11-xiao-esp32s3.md` §1
  (D0→J2.1, 3V3→J2.2, D1→J2.3, D3→J2.4, GND→J2.5), fili di ~5 cm. La culla è dimensionata sull'ingombro
  ufficiale della XIAO: scheda **1,25 mm**, altezza totale **5,0 ± 0,20 mm**, presa USB-C mid-mount che
  sporge **1,80 ± 0,10 mm**. I due bordi lunghi hanno 1,9 mm davanti e 2,1 mm dietro di scarico per lo stagno.
- **Antenna**: il connettore dell'antenna sulla XIAO resta in alto. Attacca l'antenna adesiva dentro il
  frontale, sulla parete davanti: è la parte che esce dal coperchio del quadro, quindi riceve meglio.
  Tienila lontana dalla PCB. Il quadro dev'essere di plastica (vedi `docs/11` §4).
- Il LED della XIAO non si vede da fuori: lo stato si legge da Home Assistant o dalla pagina `/hue`.

## Montaggio

1. Passa il cavo del bus dal foro in alto (Ø 5,4 mm; se il cavo guainato non entra, spella la guaina e passa i
   due fili). A coperchio aperto stringi i fili nel morsetto J1: la vite è rivolta verso di te.
2. Appoggia la PCB sui 6 piedini, componenti verso il coperchio e J1 in alto: le battute la tengono in posizione.
3. Appoggia la XIAO nella culla in basso: la presa USB-C entra nella finestra del fondo (11 mm), la scheda
   sul ripiano; la battuta sopra ha 0,4 mm di gioco e regge la spinta quando infili la spina.
4. Chiudi il coperchio: la sua linguetta passa 0,3 mm sopra l'ingombro massimo della USB-C e la blocca,
   i 6 pioli premono la PCB. Metti le 4 viti.

Dalla stessa USB-C si carica anche il firmware: stacca il caricatore e collega il PC.

## Su e giù dalla guida

- **Montarla**: aggancia prima il dente in alto dietro la guida, poi spingi la parte bassa finché scatta.
- **Toglierla**: infila un cacciavite piatto nell'asola della linguetta che sporge sotto, vicino al dorso,
  fai leva verso il basso (~3 mm) e ruota la scatola via dalla guida. Il cavo USB non dà fastidio: è più avanti.

## Modifiche

Le misure sono in cima a `gen_enclosure.py` (larghezza `W`, profondità `D`, spalla `ZS`, posizione di PCB e XIAO).
Dopo ogni modifica:

```
python gen_enclosure.py
```

Lo script rigenera STL e anteprime e controlla che PCB, connettori, XIAO, spina USB-C e coperchio non si
tocchino (serve `pip install manifold3d numpy matplotlib`). Il controllo usa le quote ufficiali Seeed
(datasheet v1.0 del 03/11/2026 + modello 3D): scheda XIAO **1,25 mm**, ingombro **5,0 ± 0,20 mm**, presa
USB-C **8,98 × 7,30 mm** che sporge **1,80 ± 0,10 mm**, apertura consigliata **11 × 8 mm**, U.FL alto
1,25 mm. Il KF350 è alto **8,8 mm**; i pin THT vanno comunque tagliati a **≤ 1,8 mm** sotto la scheda (il
controllo usa il caso già accorciato). Se la stampa di prova non va, cambia i parametri e rigenera.

### File CAD (FreeCAD e STEP)

**`scatola.FCStd` è il modello da modificare.** Si apre in FreeCAD 1.x e contiene due corpi Part Design,
"Base" e "Coperchio", fatti di operazioni con nome: *Fianco*, *Pareti*, *Gancio fisso DIN*, *Molla di
aggancio DIN* (schizzi estrusi), *Torretta vite 1–4*, *Appoggio PCB 1–6*, *Battuta PCB 1–8*, *Ripiano XIAO*,
*Battuta XIAO* (scatole e cilindri aggiunti), *Foro pilota vite*, *Foro cavo bus*, *Finestra USB-C*, *Svaso
spina USB-C*, *Asola stagno XIAO* (tolti); nel coperchio *Piastra*, *Bordino di centraggio*, *Pressore PCB*,
*Lingua sopra la USB-C*, *Dito ferma XIAO*, *Foro passante vite*, *Svasatura vite*. Il gruppo "Ingombri"
(PCB, connettori, XIAO, spina USB-C, semitrasparenti) serve solo a vedere i giochi: non va stampato.

Come si modifica:
- **una misura di una scatola o di un cilindro** (es. il foro del cavo bus): doppio clic sull'operazione
  nell'albero, oppure cambia *Length / Width / Height / Radius* nelle proprietà; la posizione è in
  *Placement*;
- **un profilo** (pareti, ganci, molla, bordino): doppio clic sullo *Schizzo …* sotto l'operazione, sposta
  i punti, chiudi lo schizzo; l'altezza dell'estrusione è nella *Length* dell'operazione;
- **una forma nuova**: seleziona una faccia, *Crea schizzo*, poi *Estrusione* o *Tasca*: va in fondo al
  corpo, dopo la molla;
- **per stampare**: seleziona il corpo → *File → Esporta* → STL (o 3MF). In FreeCAD la scatola sta in
  piedi: nell'affettatore coricala sul fianco grande (base) e capovolgi il coperchio, come gli STL del repo.

Dentro i corpi gli assi sono quelli di `gen_enclosure.py` (negli schizzi: x = profondità dal dorso,
y = altezza dal fondo; le estrusioni vanno lungo la larghezza); i corpi sono poi ruotati in piedi: nel
modello montato **X** = profondità (0 = dorso sulla guida, 56 = frontale), **Z** = altezza, **Y** =
larghezza (base da 0 a −15,8, coperchio fino a −17,8).

Gli **STEP** (`scatola_base.step`, `scatola_coperchio.step`, `scatola.step`) sono gli stessi pezzi come
solidi "muti" (senza storia delle operazioni), per altri CAD: Fusion, Onshape, SolidWorks, AutoCAD.

**Da dove vengono.** `esporta_step.py` costruisce il modello FreeCAD con le quote e i profili di
`gen_enclosure.py`, poi lo confronta con la stessa geometria ricostruita dallo script: l'8/12/2026 la
differenza era 0,0000 mm³ per entrambi i pezzi, nessun ingombro tocca la scatola e base e coperchio non
si compenetrano. Rispetto agli STL cambia solo che fori e torrette sono cilindri veri e non poligoni a 48
lati. Per rigenerarlo (serve FreeCAD 1.x): in FreeCAD *Macro → Macro… →* `esporta_step.py` *→ Esegui*,
oppure da riga di comando

```
"C:\Program Files\FreeCAD 1.1\bin\python.exe" esporta_step.py
```

Due cose da sapere:
- le modifiche fatte in FreeCAD **non tornano** in `gen_enclosure.py`: se modifichi il modello, da lì in poi
  gli STL si esportano da FreeCAD e `gen_enclosure.py` / `esporta_step.py` non vanno più rilanciati,
  altrimenti sovrascrivono `scatola.FCStd` e gli STL (fai prima una copia);
- il controllo automatico dei giochi c'è solo negli script: in FreeCAD guarda il gruppo "Ingombri", o
  seleziona un ingombro e un corpo e usa *Part → Booleana → Intersezione* (deve venire vuota).

Per le modifiche di misura (larghezze, posizioni, giochi, fori) si può anche cambiare i parametri in cima a
`gen_enclosure.py` e rilanciare i due script: restano i controlli e STL, STEP e FreeCAD si rigenerano insieme.

## Ringraziamenti

Grazie a **Marco Capitanio ("Cap")** per la stampa 3D della scatola e per il montaggio di prova
(12/12/2026).

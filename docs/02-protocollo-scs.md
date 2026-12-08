# 02 — Il protocollo del BUS SCS: cosa sappiamo (e cosa no)

Documento di lavoro. Tutto ciò che è marcato ✅ è ricavato da reverse engineering pubblico e/o
da progetti funzionanti; ciò che è marcato ⚠️ va confermato sulla tua installazione.

## 1. Livello fisico ✅ (fonti: community + progetto salviador/Biticino)

| Caratteristica | Valore |
|---|---|
| Tipo bus | 2 fili intrecciati, non schermati, **SELV**, **non polarizzato** |
| Alimentazione | **~27 Vcc** (intervallo tipico 18–27 V lato dispositivi) |
| Dati | **sovrapposti all'alimentazione**, flusso **compatibile UART: 9600 baud, 8N1** |
| Accesso al mezzo | **CSMA/CA** (si trasmette solo a bus libero; ritrasmissione in caso di collisione) |
| Livelli logici | riposo = bus "alto" (~26–28 V); bit "0" = dispositivo che **carica il bus** (tensione più bassa) |
| Verso dei livelli sul lato MCU | **idle HIGH** (come una normale UART) quando si usa un front-end come quello di `docs/01-hardware.md` |

Conseguenza pratica: chi collega un adattatore che presenta il bus come UART 9600 8N1 può leggere e
scrivere le trame del bus con un normalissimo HardwareSerial dell'ESP32. È esattamente quello che fa
la libreria pubblica `Biticino_Interfaccia` (SoftwareSerial a 9600) e quello che fa questo progetto.

## 2. Struttura delle trame ✅

Le trame **standard** sono di **7 byte**:

```
 0xA8 | B1 | B2 | B3 | B4 | CK | 0xA3
  ↑                          ↑
 delimitatore            terminatore
```

- `CK = B1 ^ B2 ^ B3 ^ B4` (XOR semplice sui 4 byte di payload, **non** include i delimitatori).
- Esistono anche **trame estese di 11 byte** (`0xA8 B1..B8 CK 0xA3`, con `CK = XOR(B1..B8)`),
  usate ad esempio per termostato e gruppi; il parser di questo progetto le riconosce e le logga,
  l'invio avviene tramite comando `raw`.

Esempi reali (verificabili con `tools/scs_tool.py`):

```
Accendi luce A=2 PL=5:   A8 25 00 12 00 37 A3
Spegni  luce A=2 PL=5:   A8 25 00 12 01 36 A3
Dimmer 50% A=2 PL=5:     A8 25 00 12 4D 7A A3
Serranda SU A=2 PL=5:    A8 25 00 12 08 3F A3
```

## 3. Indirizzamento ✅ (fonte: wiki Bus SCS + documentazione MyHome)

- Indirizzo logico **A|PL**:
  - **A** (ambiente/zona): 0–9 con configuratori fisici, 0–10 (0xA) con configurazione virtuale;
  - **PL** (punto luce/punto di carico): 1–9 fisico, 0–15 (0x0..0xF) virtuale;
  - ne segue ~**175 indirizzi** di carico per "dominio" SCS (A=0,PL=0 vietato).
- Esistono poi indirizzi di **gruppo (GR)**, di ambiente (**AMB**) e generale (**GEN**), usati per
  comandi broadcast/scenari (viaggiano su trame estese: per ora si gestiscono solo come `raw`).
- Nel byte di indirizzo usato nelle trame: `addr = (A << 4) | PL`
  (es. A=2, PL=5 → `0x25`; A=10 → nibble `0xA`).

### Come si trovano gli indirizzi del tuo impianto

1. Dal progetto **MyHome Suite** (se ce l'hai) oppure dal configuratore del tuo impianto.
2. **Con lo sniffer di questo progetto** (più comune): apri il monitor, premi un pulsante a muro
   della luce che ti interessa. Sul bus compaiono:
   - una trama di **comando** verso l'attuatore (`A8 <addr> <mitt> 12 <stato> CK A3`; `<mitt>` è
     `00` per alcuni comandi, l'indirizzo del modulo per altri: nell'impianto reale `40`, es.
     `A8 42 40 12 00 10 A3`), seguita dal riscontro `A5`, e/o
   - una trama di **stato** dall'attuatore (`A8 B8 <addr> 12 <stato> CK A3`), di solito ripetuta 3 volte.
     Gli attuatori con il **pulsante integrato** mandano solo questa: nessuna trama di comando.
   L'indirizzo `<addr>` è quello della luce (A = nibble alto, PL = nibble basso).
   Se usi l'interfaccia `web`, vedi tutto comodamente dal browser.

## 4. Comandi attuatori (luce / dimmer / serranda) ✅

Tutte le trame di comando "attuatore" osservate hanno forma:

```
A8 | (A<<4)|PL | 0x00 | 0x12 | stato | XOR | A3
```

dove `stato` vale:

| Funzione | `stato` | Note |
|---|---|---|
| **ON** | `0x00` | |
| **OFF** | `0x01` | |
| **Dimmer livello 10%…100%** | `0x0D, 0x1D, 0x2D, …, 0x8D, 0x9D` | passo del 10%; nibble basso `D` = dimming |
| **Serranda SU** | `0x08` | la libreria originale invia prima `0x0A` (stop), attende ~500 ms, poi `0x08` |
| **Serranda GIÙ** | `0x09` | come sopra, con `0x09` |
| **Serranda STOP** | `0x0A` | |

**Ripetizione e riscontro (ack):** la libreria di riferimento invia la stessa trama **fino a 8 volte**
e attende un byte **`0xA5`** entro ~300 ms; al primo `0xA5` si ferma. Questo progetto fa lo stesso
(8 invii max, stop sull'ack), con in più l'attesa "bus libero" prima di ogni invio.
In assenza di ack la trama viene ripetuta: i comandi di *impostazione* (ON/OFF/livello) sono idempotenti,
quindi le ripetizioni non creano problemi (⚠️ **non** vale per comandi di tipo "toggle": vedi §6).

## 5. Trame in arrivo dal bus (lettura) ✅

Oltre alle trame di comando, sul bus circolano le trame di stato e di altri sottosistemi.
Formati osservati (dalla libreria di riferimento e da questo firmware):

| Tipo | Forma | Significato |
|---|---|---|
| **Stato attuatore** | `A8 B8 <addr> 12 <stato> CK A3` | `<stato>` come §4 (0/1/0x0D…0x9D/0x08/09/0A). È l'eco di stato che permette alla domotica di sapere se la luce è accesa |
| **Temperatura (termosonda)** | `A8 B4 <addr> ?? <t> CK A3` | `<t>` = temperatura in decimi di °C (es. 0xD5 = 21,3 °C) |
| **Campanello / citofono** | `A8 91 <addr> 60 08 CK A3` | evento di chiamata (le varianti citofoniche possono differire ⚠️) |
| **Termostato** | trama estesa `A8 D2 …` | stato/`setting` del termostato (sniffing) |
| **Gruppi/scenari** | trama estesa `A8 EC …` | comandi di gruppo (sniffing / `raw`) |

Il firmware interpreta e pubblica su MQTT le trame `B8`, `B4` e `91`; tutte le altre vengono
comunque registrate (utili per reverse engineering e per copiarle con `raw`).

### Richieste/letture (inviabili con `raw`, dalla libreria di riferimento)

```
Temperatura (sensore all'ambiente A):     A8 99 <A> 30 00 CK A3
Termostato: stato:                        A8 99 <A> 30 11 CK A3
Termostato: temperatura di set:           A8 99 <A> 30 0E CK A3
Serratura (portoncino, ambiente A):       A8 96 A0|A 6F A4 CK A3   (bit "0xA0|A")
```

## 6. Toggle, scenari e "pulsanti intelligenti" ⚠️

- Nei sistemi MyHome i **pulsanti a muro** possono essere configurati in modo "toggle" (configuratore
  `0/1`): la decisione ON/OFF avviene nel dispositivo di comando, non necessariamente nell'attuatore.
- La libreria di riferimento **non** usa un comando "toggle" per le luci: invia sempre ON o OFF espliciti.
  Questo progetto fa lo stesso: il comando `TOGGLE` viene risolto in ON/OFF in base **all'ultimo stato noto**
  (se lo stato è sconosciuto, invia ON — comportamento documentato e prudente).
- **Attenzione al replay di trame `raw`**: se copi una trama da un pulsante configurato come *toggle*,
  ogni invio **cambierà** lo stato. Per questo il comando `raw` invia **una sola volta** per default.

## 7. Caso pratico: F421 + F412 (impianto "controllo carichi")

Nel quadro dell'utente di riferimento: 1× **F421** (centralina controllo carichi), 3× **F412**
(attuatori 1 relè per lavastoviglie, forno, cappa), alimentatore **E46x** (27 Vdc SELV). Cosa sapere:

- **F421** = centralina di **gestione/controllo carichi** (4 moduli DIN, 230 V): legge la potenza
  dal toroide TA e, in caso di sovraccarico, stacca gli elettrodomestici in ordine di priorità.
  Resta il "regista" del sistema energia anche dopo l'aggiunta del nostro dispositivo.
  **Alimenta il BUS a 27 Vcc, max 0,1 A**, se gli attuatori sono al massimo 4; con più attuatori (fino a
  16) o con il bus condiviso con l'Automazione serve l'alimentatore **E46ADCN**.
- **F412** = attuatore DIN a 1 relè (16 A, **contatti NC**: a riposo il carico è collegato) della
  **Gestione Energia**. Nel sistema F421 si configura con **un configuratore da 1 a 8 nella sede `CC`** =
  priorità di stacco (1 = primo a staccarsi). Ha un **tasto di forzatura** (riaggancia il carico) e due
  LED. Nel catalogo SCS dell'epoca compare anche tra gli attuatori dell'Automazione: con configuratori
  **A e PL** risponde ai comandi standard come un attuatore a 1 relè (*Guida MyHome comfort*, BTicino).
  Fonti: *Guida My Home Gestione Energia* e catalogo *R 9400P Sistema SCS Automazione e Gestione
  Energia* (BTicino, inizio anni 2000).

  ![Attuatore BTicino del controllo carichi con i configuratori](img/attuatore_f412.jpg)

  *Un attuatore BTicino del controllo carichi: i configuratori sono sotto lo sportellino e vanno
  letti a quadro spento. Servono a capire se, oltre a `CC`, ci sono anche `A` e `PL`.*

- **Conseguenza principale (verificata il 8/11/2026 sulle guide BTicino):** in un impianto di solo
  controllo carichi, come quello del 2003, i F412 hanno di solito **solo il configuratore `CC`**:
  **senza A/PL non rispondono ai comandi `send A PL ...`** (non hanno un indirizzo luce). Prima di
  tutto, a quadro spento, **apri lo sportellino dei configuratori dei F412** e annota cosa c'è.
  1. **A e PL presenti** → usa quei numeri: `send A PL off` = carico staccato, `on` = carico collegato
     (prova con l'elettrodomestico spento, vedi `docs/05`).
  2. **Solo `CC`** → due strade:
     - **sniffing + `raw`**: `frames clear`, poi premi il **tasto di forzatura** di un F412 oppure provoca
       uno stacco (accendi insieme forno e lavastoviglie); `frames` mostra le trame nuove della F421 e dei
       F412. Si replicano con `raw` (1 invio). La F421 resta il "regista": può ristaccare o riagganciare
       per conto suo;
     - **aggiungere A/PL**: inserire configuratori A e PL liberi (set BTicino 3501) nei F412, da fare a
       quadro spento o da un elettricista. Il configuratore `CC` resta: la F421 continua a gestire gli
       stacchi.
- Lato elettrico non ci sono differenze: il front-end preleva 0,3 mA dal bus (la F421 da sola ne dà
  100: 3 F412 × 20 mA + 10 mA della centrale = 70 mA), e trasmette a impulsi come gli altri dispositivi
  SCS. La soglia RX si tara con `thr auto` (`docs/03` Fase 2), utile qui perché senza pulsanti a muro
  il traffico sul bus è scarso.

## 8. Cosa non sappiamo (limiti dichiarati)

- Il significato completo delle **trame estese** (11 byte) e dei **gruppi** non è documentato qui.
- Il byte `0xA5` è trattato come "riscontro" (ack) come nella libreria di riferimento; il suo formato
  esatto (byte singolo o parte di trama) non è certo: il firmware accetta entrambe le possibilità.
- I **livelli elettrici esatti** dei bit dipendono dall'alimentatore e dal cablaggio: vanno misurati
  (modalità `bus`). La taratura del comparatore è parte della messa in servizio.
- Versioni firmware diverse di dispositivi BTicino possono introdurre varianti: lo sniffer è lo strumento
  per accorgersene.

## 9. Riferimenti

- [salviador/Biticino — libreria SCS-BUS per Arduino/ESP8266](https://github.com/salviador/Biticino) (struttura trame, comandi, esempi)
- [Bus SCS — Wikipedia](https://en.wikipedia.org/wiki/Bus_SCS) (fisica, indirizzamento, CSMA/CA)
- [OpenWebNet (protocollo ufficiale di alto livello)](https://www.openhab.org/addons/bindings/openwebnet) — utile per confrontare i significati logici (WHAT/WHERE) con i byte SCS
- Scheda tecnica BTicino F428 (BUS SCS 18–27 Vcc, 9 mA): MQ00283, [bticino.com/products/bt-f428](https://www.bticino.com/products/bt-f428)

# Hardware

Tutto quello che serve per costruire le schede. Licenza **CERN-OHL-P-2.0**:
[`LICENSE`](LICENSE).

| Cartella / file | Cosa contiene |
|---|---|
| [`pcb/`](pcb/) | **SCS-FE1 v3**: front-end per il bus SCS, 56 × 32 mm, schema, Gerber, BOM/CPL JLCPCB e gli script che generano tutto |
| [`enclosure/`](enclosure/) | Scatola DIN da 1 modulo per PCB v3 + XIAO ESP32S3: STL, STEP e modello FreeCAD |
| [`multiroom-amp/`](multiroom-amp/) | **AMP504**: nodo multiroom da incasso per la filodiffusione BTicino (XIAO ESP32-S3 + PCM5102A + TPA3118D2) |
| [`BOM.md`](BOM.md) | Distinta completa dell'hardware, costi indicativi e alternative |

## La scheda in breve

La **SCS-FE1 v3** è un front-end per il bus SCS a 2 fili (~27 Vcc, non polarizzato):

- ponte raddrizzatore e protezioni (TVS, diodi);
- ricevitore con **LM393** e soglia regolata via PWM dal firmware (`thr`);
- trasmettitore a **MOSFET** che carica il bus con 100 Ω per ~34 µs per ogni bit "0";
- connettore J2 a 5 fili verso l'ESP32: THR, 3V3, RX, TX, GND.

La scheda non alimenta l'ESP32: serve un alimentatore separato (USB 5 V per la XIAO, 12 V per la
KC868-A6). Tutti i dettagli elettrici e la taratura sono in
[`docs/01-hardware.md`](../docs/01-hardware.md).

## Foto

| PCB SCS-FE1 v3 montata da JLCPCB | PCB con i fili di J2 |
|---|---|
| ![PCB SCS-FE1 v3 reale](pcb/foto_scs-fe1_v3.jpg) | ![PCB con i fili di J2](pcb/foto_scs-fe1_v3_collegata.jpg) |

Altre foto dell'installazione: [`docs/12`](../docs/12-xiao-esp32s3.md),
[`docs/10`](../docs/10-alexa.md) e [`docs/04`](../docs/04-home-assistant.md).

## Come ordinarla

Guida passo passo per JLCPCB (Gerber, BOM, CPL, controllo dell'anteprima, strada A/B per i THT):
[`pcb/README_JLCPCB.md`](pcb/README_JLCPCB.md).

File pronti:

- `pcb/SCS-FE1_jlcpcb_gerbers.zip`
- `pcb/jlc_bom.csv` + `pcb/jlc_cpl.csv` (36 SMD)
- `pcb/jlc_bom_tht.csv` + `pcb/jlc_cpl_tht.csv` (3 connettori THT)
- `pcb/jlc_bom_full.csv` + `pcb/jlc_cpl_full.csv` (tutto montato)

## Verifiche automatiche

I file di produzione non si modificano a mano: si rigenerano dagli script e si controllano.

```bash
cd hardware/pcb
python gen_board.py          # Gerber, BOM, CPL, controlli di sbroglio
python verifica_gerber.py    # ricostruisce il circuito dai soli Gerber
python simula_frontend.py    # simulazione di ricezione, trasmissione e guasti
python gen_schematic.py      # schema elettrico confrontato con la netlist
```

Per la scatola: `python hardware/enclosure/gen_enclosure.py`.
Per l'AMP504: `python hardware/multiroom-amp/gen_amp.py`.

## Stato

La PCB v3 è **prodotta e provata** su un impianto reale del 2003 con KinCony KC868-A6 e Seeed XIAO
ESP32S3. La scatola DIN e l'AMP504 sono disegnati e verificati al calcolo, ma **non ancora stampati o
provati**. Dettagli e date: [`docs/13-prove-effettuate.md`](../docs/13-prove-effettuate.md).

# 07 — Revisione finale (bus, elettronica, microcontrollore, PCB, Home Assistant)

Revisione eseguita **rileggendo le fonti primarie** (schematici originali KinCony, datasheet/guida tecnica
BTicino, libreria di riferimento del protocollo) e **ripetendo i controlli automatici** sul progetto PCB.

---

## 1. BUS SCS — cosa conferma la documentazione BTicino

| Parametro | Valore (fonte: MyHOME Technical Guide / Guida MyHome) |
|---|---|
| Tensione di alimentazione | **27 Vdc** (alimentatori E49/E56: 600 mA o 1,2 A) |
| Cablaggio | 2 conduttori intrecciati, **non polarizzato** (i dispositivi accettano entrambe le polarità) |
| Lunghezza massima | **1000 m** di cavo BUS (max 300 m per tratta) |
| Limite dispositivi | dipende dalla **corrente disponibile** e dalla lunghezza del cavo |
| Accesso al mezzo | CSMA/CA |
| Dati | livello logico 1 = bus in quiete (27 V), 0 = bus "caricato" (tensione inferiore) |

**Implicazioni di progetto (verificate)**
- Il front-end **non deve mai pilotare il bus in modo passivo**: pilotiamo con un *current sink* (Q1),
  i ricevitori guardano la tensione → corretto.
- La nostra interfaccia assorbe ~24 mA **solo durante le trasmissioni** (rarefatte) → trascurabile
  rispetto ai 600 mA dell'alimentatore.
- Il circuito è alimentato dal **3,3 V della A6**, non dal bus: nessun carico permanente sul BUS.
- **Da misurare sul campo (1 multimetro)**: tensione a riposo del bus. Atteso 26–28 V. Se fosse > 29 V
  il margine del comparatore si riduce (vedi §2.2).

## 2. Elettronica del front-end — verifica dei margini

### 2.1 RX (comparatore LM393 a 3,3 V)
- Partitore: 1M + 1M (alto) / 100k (basso) → `Vx = 0,0476 × VBUS`:
  **27 V → 1,29 V** · 30 V → 1,43 V · (limite LM393 in common-mode a VCC=3,3 V: **1,8 V**) → margine **0,37 V** ✔
- Uscita open-collector con pull-up 10 kΩ a 3,3 V → **livelli 3,3 V, sicuri per l'ESP32** ✔
- Isteresi 4,7 MΩ → ≈ 0,07 V su Vx (≈ 1,4 V sul bus): elimina il "chattering" ✔
- C 100 pF: filtro anti-spike, RC ≈ 10 µs (trascurabile a 9600 baud) ✔
- **Se il bus a riposo risultasse > 29 V**: alimentare il comparatore a 5 V (pull-up uscita **a 3,3 V**) oppure
  usare un comparatore rail-to-rail (TLV1701/MCP6541). Nessuna modifica necessaria con 27 V.

### 2.2 TX (current sink)
- Q1 (BC337) con emitter a resistenza: `I ≈ (3,1 V − 0,75 V) / 100 Ω ≈ 24 mA` (modificabile a 34/50 mA
  con 68/47 Ω, in caso di livello "0" non sufficientemente marcato).
- La corrente è limitata **a sorgente** dal resistore di emettitore: nessun rischio per il bus anche in
  caso di guasto ✔
- Duty cycle: una trama dura ~7 ms ⇒ dissipazione media di Q1 ≈ 0,5 W per un istante, trascurabile in TO-92 ✔
- D2 (1N4148) in serie: protegge da inversione di polarità ✔
- **Verifica sul campo (oscilloscopio o multimetro)**: durante l'invio il bus deve scendere nettamente.
  Se non scende: aumentare la corrente (Re 68 Ω / 47 Ω) oppure il livello del bus è "1" anche in ricezione
  (vedi §2.1).

### 2.3 Protezioni
- Ponte a 4× 1N4148: corrente nominale 200 mA (impulso) → regge i 24 mA + margine ✔
- TVS SMBJ33A unidirezionale: **catodo verso VBUS+** (nel PCB è D6, pad 1 = K) ✔
- C1 100 nF dopo il ponte: assorbe i transitori veloci ✔

## 3. Microcontrollore: audit dei pin della KC868-A6 v1.4SP (dallo schema originale)

| GPIO | Impiego sulla A6 | Uso per noi |
|---|---|---|
| **32 / 33** | Porte 1-Wire "TEM./HUMI. 1/2": pull-up 4,7 kΩ a 3,3 V + resistenza 100 Ω verso il connettore | ✅ **RX = GPIO32, TX = GPIO33** (nessun driver onboard: sono GPIO "puliti") |
| 16 / 17 | RS232 (SP3232E): **uscita a livelli RS232 su GPIO16** | ❌ non usare (rischio per l'ESP32) |
| 4 / 15 | I²C dei PCF8574 (ingressi + **relè**) | ❌ non usare |
| 14 / 27 | RS485 (MAX13487) | ❌ |
| 5 / 18 / 19 / 23 / 21 / 2 / 22 | SPI/LoRa/nRF24 | ❌ |
| 36 / 39 / 34 / 35 | ingressi analogici (con op-amp) | ❌ |
| 25 / 26 | uscite DAC (bufferizzate) | ❌ |
| 12 | header P17, **pull-down 10 kΩ** | ⚠️ solo come RX (mai TX: a boot la linea starebbe a massa → Q1 attivo → bus in corto) |
| 13 | header P17, pull-up 10 kΩ | ⚠️ usabile come TX, ma non è su connettore "pulito" |
| 0 | tasto PROG (strapping) | ❌ |

**Esito**: la scelta **RX=GPIO32 / TX=GPIO33** (già nel firmware, `BOARD_PROFILE 2`) è corretta e sicura;
ogni porta fornisce anche 3,3 V e GND per alimentare il front-end. Verificato direttamente su schema.

## 4. Firmware / protocollo — riverificato sulla libreria di riferimento

- Trama comando: `A8 <addr> 00 12 <stato> <XOR(addr,00,12,stato)> A3` ✔ identica al nostro generatore
- `addr = (A<<4) | PL` ✔
- Stati: `0x00` = ON, `0x01` = OFF, `0x0A` = stop/toggle, `0x08/0x09` = su/giù serranda,
  dimmer `0x0D…0x9D` = 10…100 % ✔ identico alla nostra mappa
- **Riscontro**: byte `0xA5` entro 300 ms → il nostro firmware lo usa come "ack" ✔
- **Ripetizione**: la libreria reinvia la stessa trama **fino a 8 volte** → il nostro firmware replica
  (8 invii, stop su ack) ✔
- Limite noto (reverse engineering, non documentato ufficialmente): se in campo l'ack non arrivasse, il
  comando verrebbe comunque eseguito, ma con 8 invii (più lento, innocuo).

## 5. PCB "SCS-FE1" — stato dei controlli

- Connettività net: **0 errori** (verifica grafica su 17 net)
- Distanze/incroci: **0 violazioni** (piste-piste, piste-pad, pad-pad, vie, bordi)
- Gerber riletti da un parser indipendente: **tutti OK** (7 tavole + foratura)
- **Profilo scheda**: verificato geometricamente (area 1146,56 mm² vs 1146,57 attesa). I 4 angoli
  arrotondati erano inizialmente scritti col verso di rotazione sbagliato (arco da 270° invece di
  90° → "problema di forma" segnalato dai tool CAM): **corretto** e protetto da due controlli
  automatici (PROFILO SCHEDA: rame entro 0,30 mm dal contorno reale · SELFTEST Edge.Cuts:
  rilettura del file generato + area)
- **Orientamento componenti**: i footprint della libreria JLC (generati con `jlc install <LCSC>`) sono
  **ruotati rispetto a quelli KiCad** (SOIC-8: 270°, SOT-23: 180°). Senza compensazione nel CPL
  l'LM393 sarebbe stato montato ruotato di 90° e i 2 transistor con base/emitter scambiati.
  Corretto: CPL con `U1=90°`, `Q1=180°`, `Q2=0°` (diodi e TVS invariati) + controllo automatico
  "ORIENTAMENTO CPL" (confronto pad JLC vs pad Gerber, il generatore si ferma se il pin 1 non coincide)
- BOM: 15 righe SMD (27 pezzi) + 2 THT, con codici LCSC verificati (12 Basic + 2 Extended)
- **Variante "zero saldature"**: i 2 pezzi THT hanno codici LCSC propri verificati e con stock alto
  (J1 = C474892 morsettiera a vite 3,5 mm · J2 = C225480 header 1×5 2,54 mm) e sono listati in
  `hardware/pcb/jlc_bom_tht.csv`: con il servizio THT ("hand soldering") di JLCPCB la scheda arriva
  montata al 100% senza saldatore (vedi `hardware/pcb/README_JLCPCB.md` §0 e §3)
- **v2 (PCB + firmware)**: **trimmer eliminato**. La soglia del comparatore è generata dal firmware
  (PWM 4 kHz su GPIO13 → partitore R13/R14 10k/10k → filtro C5 1 µF → IN1−): si tarature a runtime
  con `thr <0..100>`, dallo slider web o dall'entità "number" di Home Assistant. La v1 (con trimmer)
  continua a funzionare: senza `thr` la soglia resta quella hardware.
- Serigrafia: rifatta in formato standard (testi 0,8–1,2 mm)
- **Rischio residuo**: nessuna produzione fisica effettuata → il primo lotto è un prototipo.
  Verificare sempre l'anteprima Gerber in JLCPCB prima di pagare.

## 6. Home Assistant: livelli di integrazione disponibili

### Livello 1 — Già pronto, senza gateway (il nostro firmware)
Il firmware pubblica in **MQTT con auto-discovery**:
- un'entità `light` per ogni carico configurato, con **stato reale** letto dalle trame `B8` del bus
  (non ottimistico);
- brightness per i dimmer, topic per temperatura (`B4`), citofono (`91`), eventi di comando;
- **REST API** (`/api/send`, `/api/state`, `/api/raw`) e pagina web di controllo.
→ In Home Assistant basta indicare il broker MQTT: **le entità compaiono da sole**.

### Livello 2 — Estensioni del Livello 1 (sempre senza gateway)
Aggiungere: entità `sensor` per le termosonde, `binary_sensor` per il citofono, `button`/`scene` per gli
scenari e le trame "raw" (comandi di gruppo), dashboard con i consumi, automazioni (accendi al tramonto,
spegni all'uscita, blocco elettrodomestici con F421).

### Livello 3 — Integrazione "ufficiale" del sistema MyHOME (con gateway)
Esiste oggi un'integrazione community matura: **OpenWebNet-HA/MyHOME** (async, nativa) che parla
OpenWebNet con un gateway IP (F454 / MH202 / F461) o seriale. Copre **scenari, gestione energia
(F421/F412), clima, tapparelle** — cioè tutto il MyHOME, non solo l'illuminazione.
→ È la via da scegliere se in futuro vuoi **controllare anche la gestione carichi e gli scenari**,
  e ti costa un gateway (usato 50–120 €). **Le due vie convivono**: la nostra PCB fa da "ponte
  SCS→MQTT" per l'illuminazione, il gateway per il resto.

### Livello 4 — Senza reverse engineering (piano B)
Interfaccia contatti **BTicino F428/3477** + relè: l'attuatore riceve comandi "ufficiali" e non serve
più la nostra PCB per il controllo (ma per l'integrazione MQTT/HA serve comunque un piccolo bridge).

**Risposta breve**: sì, l'integrazione in Home Assistant è **già possibile oggi** con la sola PCB + firmware
(Livello 1) senza comprare nulla; per la gestione completa del MyHOME (scenari, clima, controllo carichi)
serve un gateway OpenWebNet (Livello 3), che può convivere con il nostro ponte.

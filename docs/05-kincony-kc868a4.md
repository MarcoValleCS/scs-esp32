# 05 — Uso con KinCony KC868-A4 (ESP32) + il tuo impianto F421/F412

> ℹ️ **Se hai la KC868-A6 v1.4SP** (la scheda con 6 relè della foto): usa
> **`docs/06-kincony-kc868a6.md`** — pin e collegamenti sono diversi (porte "TEM./HUMI. 1/2" = GPIO32/33).

Questa guida adatta il progetto alla **KinCony KC868-A4** (ESP32-WROOM-32, 4 relè, ingressi ottici,
RS232/RS485, DAC, socket radio) e al tuo quadro SCS:

```
E46x (alimentatore 27 Vdc SELV)  ── BUS SCS ──  F421 (centralina controllo carichi)
                                                 F412 ×3 (lavastoviglie, forno, cappa)
```

Il front-end analogico resta **quello di `docs/01-hardware.md`** (ponte + LM393 + BC337): la A4 sostituisce
solo il "cervello". Della A4 servono soltanto: **alimentazione, 2 GPIO, 3V3 e GND**; relè, ingressi ottici,
RS232/RS485 e DAC non vengono usati (restano liberi per altri usi).

---

## 1. Pinout ufficiale KC868-A4 (KinCony)

| Funzione | GPIO | | Funzione | GPIO |
|---|---|---|---|---|
| Relè 1–4 | **2, 15, 5, 4** | | Ingressi digitali 1–4 (opto) | 36, 39, 27, 14 |
| Ingressi analogici A1–A4 | 34, 35, 32, 33 | | Uscite analogiche (DAC) | 25, 26 |
| RS232 RX / TX | 16 / 17 | | 1-Wire (DS18B20) | 13 |
| **433 MHz ricevitore** | **19** | | **433 MHz trasmettitore** | **21** |
| IR ricevitore / trasmettitore | 23 / 22 | | Buzzer | 18 |
| Tasto S2 (download) | 0 | | Serial USB (CH340C) | 1 / 3 |

Fonti: [thread ufficiale KinCony](https://www.kincony.com/forum/showthread.php?tid=282),
[scheda ESPHome devices](https://devices.esphome.io/devices/kincony-kc868-a4),
[schema elettrico](https://www.kincony.com/download/KC868-A4-schematic.pdf).

### Scelta dei pin per il BUS SCS (già impostata nel firmware)

| Segnale | GPIO A4 | Dove collegarsi fisicamente |
|---|---|---|
| **RX** (bus → ESP32) | **19** | pin DATA del **socket 433 "ricevitore"** (il segnale passa da un buffer 74LVC1G125, non invertente) |
| **TX** (ESP32 → bus) | **21** | pin DATA del **socket 433 "trasmettitore"** |
| 3,3 V | — | pin 3V3 di uno dei due socket (o di un header con 3V3) |
| GND | — | pin GND dello stesso socket |

`config.h` contiene già il profilo `BOARD_PROFILE 1` con questi pin. Se sulla tua revisione i socket 433
non fossero presenti (o vuoi provare altri punti), usa i **socket IR** (RX→GPIO23, TX→GPIO22) e cambia:

- in `config.h`: `PIN_SCS_RX 23` / `PIN_SCS_TX 22`, **oppure**
- senza ricompilare, da seriale: `pins 23 22` (l'impostazione vale fino al riavvio).

> ⚠️ Non usare MAI come pin SCS: **GPIO 2 / 15 / 5 / 4** (sono i relè: farebbero "clic" a ogni trama!),
> 36/39/27/14 (ingressi ottici), 32/33/34/35 (ingressi analogici condizionati), 25/26 (DAC), 18 (buzzer),
> 16/17 (RS232), 13 (1-Wire con pull-up), 0 (tasto), 12 (strapping di boot), 1/3 (console USB).

### Perché questi pin sono adatti

- GPIO19 e GPIO21 sono pin "normali" (nessun boot-strap), liberi se non usi i moduli radio 433.
- Il percorso GPIO19 è protetto dal buffer 74LVC1G125 (ingresso dedicato ai segnali dei moduli RX).
- Il percorso GPIO21 è pensato per pilotare il DATA di un modulino TX: perfetto per portare il segnale
  al front-end (il cui ingresso ha già il pull-up a 3,3 V che garantisce lo stato "non carico" del bus).

---

## 2. Collegamenti front-end ↔ KC868-A4 (4 fili)

```
        FRONT-END SCS (docs/01)                    KinCony KC868-A4
   ┌──────────────────────────┐            ┌─────────────────────────────┐
   │ RX OUT (comparatore) ────┼────────────┼─ DATA socket 433 "RX" (GPIO19)
   │ TX IN  (inverter Q2)  ◄──┼────────────┼─ DATA socket 433 "TX" (GPIO21)
   │ Vcc 3,3 V             ◄──┼────────────┼─ 3V3 del socket (verifica col tester!)
   │ GND                   ◄──┼────────────┼─ GND del socket
   └──────────────────────────┘            └─────────────────────────────┘
              │
              └── morsettiera BUS → 2 fili del BUS SCS (polarità indifferente)
```

1. Con un **multimetro** verifica: tra VCC e GND del socket 433 ci devono essere **3,3 V** quando la A4 è
   alimentata. Se trovi 5 V, prendi il 3,3 V da un altro header 3V3 (es. socket IR / 1-Wire) e lascia
   perdere il pin VCC del socket.
2. Collega **prima solo RX** (come da `docs/03`): alimentazione front-end + RX.
3. Tieni i fili corti; GND comune obbligatorio.

---

## 3. Alimentazione e programmazione della A4

- **Alimentazione in servizio**: ingresso **12 V DC** (morsetto J9 "12VIN"; la scheda genera internamente
  3,3 V per logica ed ESP32; i relè usano i 12 V — non ci servono). Un piccolo alimentatore DIN 12 V 0,5–1 A
  è perfetto. ❗ Con **solo USB** molte revisioni non alimentano la logica a 3,3 V: per lavorare in modo
  affidabile collega anche il 12 V (o usa la A4 solo per prove brevi se la tua revisione si accende da USB).
- **Programmazione/monitor**: cavo USB → chip **CH340C** (driver CH34x su Windows) → in PlatformIO
  seleziona la porta `COM` e usa `board = esp32dev` (già impostato).
- Se l'upload non parte: tieni premuto **S2** mentre colleghi l'USB (download mode), oppure premi S2 e poi
  S1; rilascia dopo l'inizio dell'upload.
- Monitor seriale a **115200** (CLI del firmware SCS-ESP32).

```
pio run -t upload
pio device monitor -b 115200
```

---

## 4. Verifica rapida (5 minuti)

1. Alimenta la A4 (12 V + USB) e apri il monitor: deve apparire il banner e l'help.
2. Comando `stat` → controlla `RX=GPIO19 TX=GPIO21`.
3. `mon on` → premi un pulsante a muro del tuo impianto SCS → devono comparire righe `FRAME ...`.
4. Se non compare nulla:
   - prova i socket alternativi: `pins 23 22` (IR) oppure scambia RX/TX;
   - verifica la soglia del front-end (v2: `thr 50`; v1: trimmer) (`docs/01` §5);
   - verifica il 3,3 V al socket.
5. Solo dopo, completa il front-end con la sezione TX e prova `send A PL on` (vedi `docs/03`).

---

## 5. Il tuo caso: F421 + F412 (controllo carichi)

Cosa sono (dalla documentazione BTicino):

- **F421** — centralina di **controllo carichi** (4 moduli DIN): gestisce il distacco automatico degli
  elettrodomestici in caso di sovraccarico, in base a priorità configurabili (con toroide di lettura 3523).
  È il "regista" del sistema energia: continuerà a fare il suo lavoro anche dopo l'aggiunta del nostro
  dispositivo (i suoi automatismi hanno sempre l'ultima parola).
- **F412** — attuatore DIN a 1 relè previsto per la **Gestione Energia** (relè a contatti **NC**).
  Se vengono configurate le posizioni **A e PL**, il dispositivo si comporta come un **normale attuatore
  a 1 relè** (equivalente a L4671/1). Fonte: *Guida MyHome comfort*, BTicino.

> **Aggiornamento 8/11/2026** (guida BTicino *My Home Gestione Energia*): nel sistema F421 i F412 si
> configurano con un numero 1–8 nella sede **`CC`** (priorità di stacco). Un impianto di solo controllo
> carichi come il tuo (2003) di solito **non ha A/PL** sui F412: in quel caso `send A PL` non li
> raggiunge. Controlla lo sportellino dei configuratori e segui `docs/02` §7 (sniffing con `frames` +
> `raw`, oppure configuratori A/PL aggiuntivi).

Quindi:

1. Una volta noti gli indirizzi A/PL dei 3 F412, prova i nostri comandi standard:
   `send A PL on` / `send A PL off` (trama `A8 <addr> 00 12 00/01 CK A3`).
2. Se non reagissero (dipende dalla modalità di configurazione), **sniffa** le trame che la F421 invia
   durante uno stacco (es. accendendo più carichi) e replicale con `raw` (⚠️ `raw` invia **una volta**:
   attento ai comandi "toggle").
3. La F421 può ridistaccare/riagganciare i carichi per progetto: è il comportamento previsto del sistema.

### Come trovare gli indirizzi A/PL dei F412

- dal progetto **MyHome Suite** (se disponibile);
- **configuratori fisici** sul frontale dei moduli: se l'installazione usa la configurazione fisica, i
  valori dei configuratori *sono* l'indirizzo (A e PL);
- **sniffing** del bus durante uno stacco reale o premendo il tasto di forzatura di un F412
  (`frames clear`, poi `frames`);
- **prova guidata** (con prudenza): invia `send A PL on` su indirizzi candidati e **ascolta il "clic" del
  relè** nel quadro.
  ⚠️ Fallo con gli **elettrodomestici spenti e i loro interruttori in OFF**. Mai inviare OFF/ON su un
  elettrodomestico in funzione (lavastoviglie in ciclo, forno acceso…).

### Nota importante sui test

I relè dei F412 comandano **linee 230 V di elettrodomestici**: il comando "ON" ri-alimenta l'apparecchio
(se il suo interruttore è lasciato inserito, potrebbe avviarsi!). Fai le prove di identificazione a quadro
aperto ma con apparecchi staccati/sicuri. Gli indirizzi si imparano da soli quando l'attuatore risponde
(firmware 0.13.0): poi dai un nome a ognuno con `name <A.PL> <nome>` (es. `name 1.2 Forno`).

---

## 6. Riferimenti

- Pin define ufficiale KC868-A4: <https://www.kincony.com/forum/showthread.php?tid=282>
- ESPHome devices — KC868-A4: <https://devices.esphome.io/devices/kincony-kc868-a4>
- Schema elettrico KC868-A4: <https://www.kincony.com/download/KC868-A4-schematic.pdf>
- Guida MyHome comfort BTicino (atto F412 in Gestione Energia): archivio PDF BTicino
- Scheda F428 (percorso B senza reverse engineering): <https://www.bticino.com/products/bt-f428>

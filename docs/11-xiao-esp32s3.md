# 11 — Uso con Seeed XIAO ESP32S3

La XIAO ESP32S3 (21 × 17,8 mm) sostituisce la KinCony KC868-A6: al front-end SCS-FE1 v3 servono
solo 3 GPIO, 3V3 e GND. Firmware ≥ **0.17.0** (profilo 3).

**Provata il 5/12/2026** sull'impianto (firmware 0.17.1, PCB v3): `thr auto` ha trovato il bus a riposo a
~27,3 V e messo la soglia al 74% (come sulla A6), i dispositivi si imparano dal bus e `bustest` dà ricezione
e trasmissione ok. Il comando `stat` mostra anche da quanto è accesa e il motivo dell'ultimo riavvio.

## 1. Collegamenti XIAO ↔ SCS-FE1 v3

```
                 USB-C
          ┌───────────────┐
 THR ◄─ D0│ GPIO1      5V │
  RX ◄─ D1│ GPIO2     GND │─► GND (J2.5)
      ( D2│ GPIO3)    3V3 │─► 3V3 (J2.2)
  TX ◄─ D3│ GPIO4     D10 │
        D4│ GPIO5      D9 │
        D5│ GPIO6      D8 │
       (D6│ GPIO43)   (D7)│
          └───────────────┘
     vista dal lato componenti, USB in alto
```

| XIAO | GPIO | → | SCS-FE1 v3, J2 | Funzione |
|---|---|---|---|---|
| **D0** | 1 | → | pin **1** (THR) | PWM della soglia RX |
| **3V3** | — | → | pin **2** (3V3) | alimenta il front-end (~5 mA) |
| **D1** | 2 | → | pin **3** (RX) | uscita del comparatore |
| **D3** | 4 | → | pin **4** (TX) | impulsi verso il bus |
| **GND** | — | → | pin **5** (GND) | massa comune |

- Nessuna resistenza esterna: la PCB v3 ha già il pull-up del TX (R9), quello del RX (R19) e tiene THR
  a massa (R13/R14). Il TX passa da C7, quindi anche un pin bloccato basso carica il bus al massimo ~1,2 ms.
- **Non usare** D6/D7 (GPIO43/44: UART0, il bootloader ci scrive all'accensione → impulsi spuri sul bus se
  fosse il TX), D2 (GPIO3, pin di strapping). GPIO21 è il LED giallo.
- Il LED giallo lampeggia lento con il WiFi collegato, veloce senza rete.
- Il pin THR si può cambiare da seriale (`thr pin <n>` + `save`); sulla XIAO sono accettati D0–D5 e D8–D10.

![PCB SCS-FE1 v3 con i fili di J2](../hardware/pcb/foto_scs-fe1_v3_collegata.jpg)

*La PCB v3 con i cinque fili di J2, pronta per la XIAO (foto dell'impianto di prova).*

## 2. Firmware

Il profilo si sceglie da solo: compilando per la scheda **XIAO_ESP32S3** il firmware usa il profilo 3,
per qualsiasi altra scheda il 2 (A6).

**Arduino IDE** (core esp32 ≥ 3.x):
- Strumenti > Scheda > esp32 > **XIAO_ESP32S3**
- USB CDC On Boot: **Enabled** (è già il default; con Disabled il monitor seriale resta muto)
- Partition Scheme: **Default with spiffs (3MB APP/1.5MB SPIFFS)** (è il default)
- Porta: la COM della XIAO (USB nativa, VID 303A; non serve il driver CH340)

Aprire il monitor seriale **riavvia la XIAO** (il PC la resetta via USB: `stat` dice "USB (reset dal PC)"):
è normale, e il primo comando scritto subito dopo può andare perso.

**Lasciata collegata a un PC Windows**, la XIAO può riavviarsi da sola ogni ~30 s: basta un programma che
apre di continuo le porte COM per cercare i suoi dispositivi (provato il 5/12/2026). Alexa allora risponde
solo a tratti e in Home Assistant le luci passano a "non disponibile" ogni mezzo minuto. Come accorgersene:
la pagina `http://<ip>/hue` (firmware ≥ 0.17.5) mostra in alto da quanti minuti è accesa e il motivo
dell'ultimo riavvio. Rimedi:
- alimentarla da un caricatore USB o dall'alimentatore DIN, non dal PC (è il montaggio definitivo);
- oppure tenere aperta la porta con un monitor seriale: finché è aperta, gli altri programmi non possono
  aprirla.

Dal firmware 0.17.5, se nessuno legge la seriale, le scritte non fermano più il programma: le righe in
più si perdono.

Se l'upload non parte: tieni premuto **BOOT**, premi e rilascia **RESET** (o ricollega l'USB), rilascia BOOT,
poi ricarica. Dopo il caricamento premi RESET.

**arduino-cli** (quello incluso nell'IDE):
```
arduino-cli compile --fqbn esp32:esp32:XIAO_ESP32S3 firmware_arduino_ide/SCS_ESP32
arduino-cli upload  --fqbn esp32:esp32:XIAO_ESP32S3 -p COM9 firmware_arduino_ide/SCS_ESP32
```

**PlatformIO**: `pio run -e xiao_esp32s3 -t upload` (compila con PlatformIO 6.13.0 dall'8/12/2026;
non ancora caricato su hardware).

## 3. Passaggio dalla A6

La configurazione resta nella memoria della vecchia scheda: sulla XIAO va rifatta.
1. `wifi <rete> [password]` e `mqtt <host> [porta] [utente] [pass]` (si salvano da soli; `wifipass` /
   `mqttpass` per le password con spazi), poi `id <nome>` → `save`.
2. Con il front-end collegato al bus: `thr auto` → `save`.
3. Dispositivi: **si ripristinano da soli** (firmware ≥ 0.17.2). Alla prima connessione MQTT, prima di
   pubblicare la propria discovery, la scheda legge per 5 s quella "retained" lasciata sul broker dalla scheda
   vecchia (stesso `id`) e ricrea indirizzi, tipi e nomi. Nel monitor: `[MQTT] ripristino dal broker: …`.
   Attenzione: se la scheda nuova è collegata al bus con un firmware più vecchio, i dispositivi che impara
   ripubblicano il nome automatico ("SCS 1.9") sopra quello vecchio, che va poi rimesso con `name`.
4. Il Bluetooth sulla XIAO non c'è (`BLE_ENABLED 0` nel profilo 3): il WiFi resta sempre senza risparmio
   energetico, come con `ble off` sulla A6. Il comando `ble` risponde "non compilato".
5. **Alexa**: il bridge Hue e le sue luci prendono l'identificativo dal MAC della scheda. Per non avere luci
   doppie, dai alla scheda nuova l'identità di quella vecchia (firmware ≥ 0.17.3):
   `hue mac aa:bb:cc:dd:ee:ff` con il MAC della A6 (si legge nell'elenco dei dispositivi del router; si salva da solo, `hue mac auto` per tornare indietro).
   Poi "Alexa, rileva i dispositivi": l'Echo ritrova lo stesso bridge al nuovo IP, con le stesse luci,
   routine e gruppi. La A6 non va più accesa sulla stessa rete, perché avrebbe la stessa identità.
6. **IP**: con il MAC nuovo il router assegna un altro indirizzo; prenotalo nel DHCP del router.
7. Home Assistant: le entità MQTT dipendono da `id`; con lo stesso `id` restano le stesse.

### Rete e Alexa

Alexa comanda il bridge in rete locale: **Echo e scheda devono stare nella stessa sottorete** (stesso
192.168.x.*). Se in casa ci sono due router con lo stesso nome WiFi ma sottoreti diverse, la scheda può finire
su quella sbagliata: Home Assistant continua a funzionare (l'MQTT passa dal router), Alexa dice "il dispositivo
non risponde". La soluzione vera è una rete sola: il secondo router va messo in modalità Access Point.

Dal firmware 0.17.4, se il broker MQTT resta irraggiungibile per 2 minuti con il WiFi collegato, la scheda
ricollega il WiFi e chiede un indirizzo nuovo (succede quando il router cambia sottorete mentre la scheda è
collegata). Se il broker è solo spento, i tentativi si diradano fino a uno ogni 30 minuti.

## 4. Antenna

La XIAO ESP32S3 usa l'antenna esterna con connettore U.FL inclusa nella confezione: montala sempre. In un quadro
metallico porta l'antenna fuori dal metallo (o usa un quadro in plastica).

![XIAO ESP32S3 con antenna esterna](img/xiao_esp32s3_antenna.jpg)

*La XIAO con l'antenna esterna collegata al connettore U.FL.*

## 5. Alimentazione

- **USB-C** a 5 V: la più semplice, anche durante le prove.

  ![Caricatore USB in un vano BTicino](img/xiao_installazione.jpg)

  *Alimentazione da caricatore USB in un vano BTicino (installazione di prova).*
- **Pin 5V**: è collegato direttamente al 5 V dell'USB. Come ingresso va usato solo con un diodo Schottky in serie
  (SS14 / 1N5819: anodo verso l'alimentatore, catodo sul pin 5V), così collegando il PC le due alimentazioni non
  si scontrano.
- **Su guida DIN**: la scatola da **1 modulo** per PCB v3 + XIAO è **stampata e provata** il
  12/12/2026 (Marco Capitanio "Cap"): la USB-C è sul fondo e si alimenta con un caricatore USB da
  0,5–1 A e un cavo da USB-A a USB-C che entra da sotto, dentro il quadro. La culla usa l'ingombro
  ufficiale della XIAO (**5,0 ± 0,20 mm**) e la presa USB-C **mid-mount** che sporge
  **1,80 ± 0,10 mm**; l'apertura del fondo è 11 mm. Foto e dettagli:
  [`hardware/enclosure/`](../hardware/enclosure/README.md).
- Con un alimentatore a 230 V: 5 V da 1 modulo (es. Mean Well HDR-15-5) + diodo. Oppure, se nel quadro c'è già
  un 12 V, un piccolo step-down 12 → 5 V.
- **Senza alimentatore a 230 V** ci sono due strade, nessuna ancora provata:
  1. **dal bus SCS**, come i dispositivi BTicino, ma non con uno step-down attaccato direttamente: prima serve un
     generatore di corrente costante (~35 mA) che carica un condensatore di riserva tenuto sotto ~20 V. Così il
     bus vede un carico costante anche durante i bit "0" (sull'impianto scendono solo di ~2 V) e non vede i
     condensatori. Dal condensatore, step-down 5 V con avvio a soglia. Potenza disponibile ~0,6 W: basta appena
     per la XIAO con il WiFi sempre acceso. Serve una schedina apposta.
  2. **dai morsetti 1-2 dell'E46ADCN** (27 Vcc, oltre ai morsetti BUS) con un convertitore **isolato**
     18–36 V → 5 V da 2 W (es. Traco TMR 2-2411), così la massa della PCB v3 non si collega al bus. Prima va
     verificato che 1-2 si possa usare insieme al BUS: la scheda dell'E46ADCN non lo dice, mentre per l'E56, che
     lo sostituisce, BTicino scrive di usare le due uscite "alternativamente e NON contemporaneamente".
- Consumo: ~100 mA con il WiFi acceso, con picchi più alti; un 5 V da 0,5 A basta.
- Da evitare: uno step-down attaccato direttamente al bus SCS (i condensatori d'ingresso schiacciano i segnali),
  i moduli step-down economici MP1584 / Mini-360 (reggono 23–28 V in ingresso, troppo vicino ai 27 V) e i
  moduli 230 V montati su schede fatte in casa.

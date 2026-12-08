# 08 — Accendere le luci dal telefono Android via Bluetooth (BLE)

Dal firmware **0.10.0** l'ESP32 espone un servizio **Bluetooth Low Energy** con cui puoi comandare
le luci dal telefono **anche senza WiFi, MQTT o Home Assistant**. Il Bluetooth sostituisce solo il
"telecomando": i comandi passano comunque dal front-end sul BUS SCS, quindi valgono le stesse
condizioni di funzionamento di `send` da seriale (vedi `docs/03` e `docs/09`).

Non serve scrivere un'app: il firmware usa il servizio standard **Nordic UART (NUS)**, che parlano
già molte app gratuite. La più comoda è **Serial Bluetooth Terminal** (autore Kai Morich, Play Store),
perché ha i **pulsanti rapidi** (macro) programmabili.

---

## 1. Prima di caricare il firmware

In `firmware/include/config.h`:

| Voce | Cosa fare |
|---|---|
| `BLE_ENABLED 1` | già attivo (metti `0` per togliere il Bluetooth) |
| `BLE_NAME "SCS-ESP32"` | il nome che vedrai sul telefono |
| `BLE_PASSKEY 123456` | **cambialo** con un PIN tuo a 6 cifre: chi lo conosce può comandare le luci |
| `DEVICES[]` | facoltativo: dal 0.13.0 i dispositivi si imparano da soli premendo i pulsanti a muro, poi li rinomini con `name 1.2 Forno` e dal telefono scrivi `on Forno` invece di `on 1.2` |

**Schema di partizione**: con il Bluetooth il firmware è più grande della partizione di default.
- PlatformIO: già impostato (`board_build.partitions = huge_app.csv` in `platformio.ini`).
- Arduino IDE: **Strumenti → Partition Scheme → "Huge APP (3MB No OTA/1MB SPIFFS)"**.
  Se lo dimentichi la compilazione si ferma con *"Sketch too big"*.
  La configurazione salvata (WiFi, MQTT, soglia) **non si perde** cambiando schema.

Al boot, sul monitor seriale compare `[BLE] pronto: nome "SCS-ESP32"`.

## 2. Primo collegamento (accoppiamento con PIN)

1. Installa **Serial Bluetooth Terminal** e aprila.
2. Menu ☰ → **Devices** → scheda **Bluetooth LE** → **Scan** → tocca **SCS-ESP32**.
3. Android chiede di **accoppiare** il dispositivo: inserisci il PIN (`BLE_PASSKEY`).
4. In alto compare *Connected*. Scrivi `help` e premi invio: l'ESP32 risponde con l'elenco comandi.

Dalle volte successive il telefono è già accoppiato: si collega senza chiedere il PIN.
Un solo telefono alla volta può essere collegato.

## 3. Comandi

Una riga per comando (l'app manda già il fine riga). `<dest>` è l'indirizzo **A.PL** (es. `1.2`)
oppure il **nome** del dispositivo (dato con `name` o scritto in `DEVICES[]`; maiuscole/minuscole
indifferenti).

| Comando | Esempio | Effetto |
|---|---|---|
| `on <dest>` / `accendi <dest>` | `on Forno` · `on 1.2` | accende |
| `off <dest>` / `spegni <dest>` | `spegni 1.2` | spegne |
| `toggle <dest>` | `toggle Cappa` | inverte, in base all'ultimo stato noto (se sconosciuto → ON) |
| `dim <dest> <10..100>` | `dim 3.1 40` | dimmer al 40 % (solo dimmer SCS) |
| `su` / `giu` / `stop <dest>` | `giu Sala` | tapparelle |
| `name <A.PL> <nome>` | `name 2.5 Cucina` | rinomina un dispositivo imparato |
| `type <A.PL> <tipo>` | `type 3.1 dimmer` | `luce`, `dimmer` o `tapparella`, se riconosciuto male |
| `list` / `stato` | `list` | elenco dei dispositivi (imparati e di `DEVICES[]`) con lo stato noto |
| `send <A> <PL> on\|off\|toggle\|dim [n]` | `send 1 2 on` | come il comando della seriale |
| `help` | | promemoria comandi |

Risposte dell'ESP32:

| Riga | Significato |
|---|---|
| `CMD 1.2 Forno ON ok (invii 1)` | comando inviato e **riscontrato** dal bus |
| `CMD 1.2 Forno ON senza riscontro (invii 8)` | inviato 8 volte senza ack: la luce può essersi accesa lo stesso, fa fede la riga `STATO` |
| `STATO 1.2 Forno ON` | stato **letto dal bus** (arriva anche quando premi un pulsante a muro) |
| `ERR ...` | comando non valido / destinazione sconosciuta / coda piena |

Per sicurezza dal Bluetooth **non** si possono cambiare WiFi, MQTT, pin o inviare trame `raw`:
quei comandi restano sulla seriale USB.

## 4. Pulsanti rapidi (un tocco = una luce)

In basso nella schermata del terminale ci sono i pulsanti **M1, M2, …**: **tieni premuto** un
pulsante per modificarlo e scrivi:

| Nome (etichetta) | Valore (comando inviato) |
|---|---|
| `Forno ON` | `on Forno` |
| `Forno OFF` | `off Forno` |
| `Cappa ⇄` | `toggle Cappa` |
| `Stato` | `list` |

Da lì in poi basta un tocco. Nelle impostazioni dell'app puoi aggiungere altre righe di pulsanti.

## 5. Note

- **Portata**: tipicamente 5–15 m in casa (muri e quadro metallico la riducono). La KC868-A6 ha
  l'antenna dell'ESP32 a bordo: non chiuderla in una scatola metallica.
- **WiFi + Bluetooth insieme** funzionano (la radio è condivisa): con il BLE attivo il firmware
  lascia il WiFi in *modem-sleep*, come richiesto dall'ESP32 per la coesistenza.
- I comandi da telefono, web, MQTT e seriale finiscono nella **stessa coda** (4 posti) e vengono
  eseguiti uno alla volta.
- Se cambi `BLE_PASSKEY`, sul telefono **dimentica** il dispositivo (Impostazioni → Bluetooth →
  SCS-ESP32 → Dissocia) e rifai l'accoppiamento.

## 6. Se qualcosa non va

| Sintomo | Cosa fare |
|---|---|
| `SCS-ESP32` non compare nella scansione | un altro telefono è già collegato; oppure riavvia l'ESP32 (`reboot`). Controlla che al boot compaia `[BLE] pronto` |
| Il PIN viene rifiutato / si scollega subito | dissocia il dispositivo sul telefono e riprova; verifica il PIN in `config.h` |
| Compilazione: *Sketch too big* | schema di partizione "Huge APP" (§1) |
| `CMD ... ok` ma la luce non cambia | indirizzo A/PL sbagliato: usa `mon on` sulla seriale e premi il pulsante a muro (`docs/03` Fase 3) |
| Sempre `senza riscontro` e nessuna riga `STATO` | il front-end non riceve o non pilota il bus: vedi `docs/09` (verifica hardware) |

## 7. Per chi vuole scrivere un'app dedicata

Servizio Nordic UART, testo ASCII terminato da `\n` (o una scrittura = un comando):

| | UUID | Proprietà |
|---|---|---|
| Servizio | `6E400001-B5A3-F393-E0A9-E50E24DCCA9E` | |
| RX (telefono → ESP32) | `6E400002-B5A3-F393-E0A9-E50E24DCCA9E` | write / write without response, cifrato + autenticato |
| TX (ESP32 → telefono) | `6E400003-B5A3-F393-E0A9-E50E24DCCA9E` | notify, cifrato + autenticato |

Accoppiamento: LE Secure Connections, passkey statica (`BLE_PASSKEY`), bonding. Le notifiche
sono spezzate secondo l'MTU negoziato (minimo 20 byte): l'app deve riassemblare fino al `\n`.
Vanno bene MIT App Inventor (estensione BluetoothLE), Flutter (`flutter_blue_plus`) o Kotlin.

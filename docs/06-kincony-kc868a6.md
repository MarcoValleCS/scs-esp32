# 06 — Uso con KinCony KC868-A6 v1.4SP

La KC868-A6 è un controller ESP32 (WROOM-32) con 6 relè, 6 ingressi, 4 analogici, 2 DAC, RS232/RS485,
I²C, porte 1-Wire e socket per moduli LoRa/nRF24. **Per il nostro front-end serve pochissimo**:
2 pin, 3,3 V e GND.

> Attenzione: sulla A6 **quasi tutti i GPIO sono già impegnati** (vedi audit in `docs/07` §3).
> I due pin scelti sono le porte 1-Wire, libere e pulite.

---

## 1. I due pin usati (verificati sullo schema originale)

| Segnale | GPIO | Porta sulla A6 | Caratteristiche |
|---|---|---|---|
| **RX** (bus → ESP32) | **32** | "TEM./HUMI. 1" (JST 3 pin: 3V, DATA, GND) | pull-up 4,7 kΩ a 3,3 V + 100 Ω in serie; GPIO "pulito" |
| **TX** (ESP32 → bus) | **33** | "TEM./HUMI. 2" (JST 3 pin) | idem |
| **THR** (soglia RX, v2 e v3) | **13** | header **P17** ("IO12 / IO13 / 3V / GND") | pull-up 10 kΩ; usato come uscita PWM |

Non usare: 16/17 (RS232, con uscita a ±5 V!), 4/15 (I²C dei relè), 14/27 (RS485), 5/18/19/23/21/2/22
(SPI/LoRa/nRF), 36/39/34/35 (analogici), 25/26 (DAC), 0 (tasto PROG).
**GPIO13** è libero (header P17) e nel firmware v2 genera il PWM della soglia: è un’uscita, quindi
il pull-up 10 kΩ non disturba.

**THR su un altro pin.** L'unica alternativa sulla A6 è **GPIO12**, sullo stesso header P17
(accanto a IO13). È un pin di avvio (deve essere basso all'accensione), ma il front-end lo tiene a
massa con R13 + R14, quindi va bene. Sposta il filo e scrivi:
```
thr pin 12
thr auto
save
```
Dal firmware **0.13.1** il pin viene ricordato anche dopo il riavvio (`thr pin 13` + `save` per tornare
al pin di default). Il firmware rifiuta i pin che non possono fare da uscita (1, 3, 6–11, 34–39) e
quelli già usati per RX/TX.

## 2. Cablaggio A6 ↔ scheda "SCS-FE1"

**PCB v3 (5 fili)** — il connettore J2 è un header 1×5 (2,54 mm), montato da JLCPCB.
⚠️ Ordine **diverso dalla v2**: segui le scritte stampate accanto ai pin (pin 1 = pad quadrato, in alto).

| A6 | → | SCS-FE1 | Note |
|---|---|---|---|
| header **P17**: **IO13** (GPIO13) | → | J2 pin **1** (THR) | PWM della soglia RX |
| header **P17**: **3V** | → | J2 pin **2** (3V3) | alimenta il front-end (~5 mA) |
| "TEM./HUMI. 1" **DATA** (GPIO32) | → | J2 pin **3** (RX) | |
| "TEM./HUMI. 2" **DATA** (GPIO33) | → | J2 pin **4** (TX) | |
| header **P17**: **GND** | → | J2 pin **5** (GND) | |
| — | | **J1** | ai 2 fili del BUS SCS (polarità indifferente) |

> Tutti i GND della A6 sono in comune: la massa del front-end deve essere la stessa.
> Nelle due porte 1-Wire **non collegare anche un sensore DHT/DS18B20**.

*(v1/v2, storiche: J2 pin 1 = GND, 2 = RX, 3 = 3V3, 4 = TX, 5 = THR.)*

- La A6 va alimentata a **12 V** (morsetto 12VIN) + USB per programma/monitor.

## 3. Firmware

Già pronto: `firmware/include/config.h` → `BOARD_PROFILE 2` (RX=32, TX=33, 9600 8N1).
Sketch pronto per Arduino IDE in `firmware_arduino_ide/SCS_ESP32/`.

Comandi utili sul monitor seriale (115200):
- `stat` → pin, livello RX, contatori
- `mon on` → mostra ogni trama del bus
- `send <A> <PL> on|off|toggle|dim <n>` → invia un comando
- `pins <rx> <tx>` → cambia pin a runtime (prove)

## 4. Sequenza di collaudo

1. **Loopback**: dal firmware 0.11 il TX genera impulsi SCS da 34 µs, che una UART collegata con un semplice filo
   non decodifica: il vecchio test "ponticello tra i due DATA" **non vale più**. Il test equivalente è con la
   PCB v3 collegata al bus: `send A PL on` → nel monitor deve comparire l'eco (`stat`: `echo` > 0).
2. **RX sul bus** (front-end montato, TX lasciato scollegato): collega THR (GPIO13), 3V, RX (GPIO32) e
   GND → `thr auto` (stampa la tensione di riposo stimata: 24–29 V attesi) → `save` → `mon on` → premi un
   pulsante a muro **oppure il tasto di forzatura di un F412** → deve comparire `FRAME A8 …`
   (`frames` le elenca). Se non compare: regola la soglia a mano (prova 60–72: deve restare **sotto** il
   livello di riposo del bus, vedi `hardware/pcb/README_JLCPCB.md` §6).
3. **TX**: collega TX (GPIO33) → `send A PL on` → verifica il relè/attuatore.

## 5. Documenti correlati

- `docs/01-hardware.md` — schema elettrico del front-end (§0, PCB v3)
- `docs/03-messa-in-servizio.md` — procedura di messa in servizio
- `docs/07-revisione-finale.md` — revisione finale (bus, margini, audit pin A6, PCB, Home Assistant)
- `hardware/pcb/README_JLCPCB.md` — ordine della PCB

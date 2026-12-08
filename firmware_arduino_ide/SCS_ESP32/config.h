// ============================================================================
//  SCS-ESP32 — configurazione
//  Modifica qui PIN, credenziali e l'elenco dei tuoi dispositivi SCS.
//  I parametri WIFI/MQTT possono essere sovrascritti a runtime dai comandi
//  CLI (wifi / mqtt / id) e salvati in NVS con `save`.
// ============================================================================
#pragma once

#define FW_NAME     "SCS-ESP32"
#define FW_VERSION  "0.17.5"

// ===========================================================================
//  PROFILO SCHEDA
//   0 = ESP32 generico (DevKitC / WROOM)
//   1 = KinCony KC868-A4   (vedi docs/05-kincony-kc868a4.md)
//   2 = KinCony KC868-A6 v1.4SP (vedi docs/06-kincony-kc868a6.md)
//   3 = Seeed XIAO ESP32S3 (vedi docs/11-xiao-esp32s3.md)
//  Scelto da solo: compilando per la scheda "XIAO_ESP32S3" si usa il 3,
//  altrimenti il 2 (A6). Per forzarne un altro: -DBOARD_PROFILE=n o un #define qui.
// ===========================================================================
#ifndef BOARD_PROFILE
  #if defined(ARDUINO_XIAO_ESP32S3)
    #define BOARD_PROFILE 3
  #else
    #define BOARD_PROFILE 2
  #endif
#endif

#if BOARD_PROFILE == 3
  // ---------------------- Seeed XIAO ESP32S3 -------------------------------
  // Pin sul lato sinistro della XIAO (USB in alto, componenti verso di te):
  //   D0 = GPIO1 -> THR (J2 pin 1)   D1 = GPIO2 -> RX (J2 pin 3)   D3 = GPIO4 -> TX (J2 pin 4)
  //   3V3 e GND (lato destro) -> J2 pin 2 e 5.
  // Il front-end v3 ha i suoi pull-up (R9 su TX, R19 su RX) e tiene THR a massa
  // (R13/R14): non servono resistenze esterne.
  // NON usare: D6/D7 = GPIO43/44 (UART0: il bootloader ci scrive all'accensione),
  // D2 = GPIO3 (strapping), GPIO21 (LED giallo), GPIO19/20 (USB).
  #define PIN_SCS_RX       2
  #define PIN_SCS_TX       4
  #define PIN_SCS_THR      1
  #define PIN_LED          21     // LED giallo della XIAO: lento = WiFi ok, veloce = rete ko
  #define SCS_ADC_ENABLED  0
  #define PIN_ADC_BUS      -1
#elif BOARD_PROFILE == 2
  // ------------------ KinCony KC868-A6 v1.4SP -----------------------------
  // Porte "TEM./HUMI. 1" e "TEM./HUMI. 2" (net HT1/HT2, pull-up 4.7k + 100R):
  //   IO-1 = GPIO32 = DATA porta 1  -> RX (uscita comparatore del front-end)
  //   IO-2 = GPIO33 = DATA porta 2  -> TX (ingresso inverter del front-end)
  // 3V e GND del front-end: dalla porta 2 (o dal connettore I2C "P3").
  #define PIN_SCS_RX       32
  #define PIN_SCS_TX       33
  // v2: soglia del comparatore pilotata in PWM (niente trimmer).
  // GPIO13 = "IO13" dell'header P17 (IO12/IO13/3V/GND) della A6.
  #define PIN_SCS_THR      13
  // Alternative (CLI: `pins <rx> <tx>`), es. `pins 13 32` usando IO13 di
  // "Header 4"/P17 (porta seriale estesa: IO12/IO13/3V/GND).
  // NON usare: 4/15 (I2C PCF8574 = ingressi e RELÈ!), 5/18/19/23/22/21/2
  // (socket LoRa/nRF), 14/27 (RS485), 16/17 (RS232), 36/39/34/35 (input-only),
  // 25/26 (DAC bufferati), 12 (strapping con pull-down R49: il front-end lo
  // tirerebbe in alto al boot), 0 (tasto S2).
  #define PIN_LED          -1     // nessun LED libero sulla A6
  #define SCS_ADC_ENABLED  0
  #define PIN_ADC_BUS      -1
#elif BOARD_PROFILE == 1
  // --------------------- KinCony KC868-A4 ---------------------------------
  // Si usano i socket per i moduli radio (liberi, con 3V3+GND+DATA):
  //   RX -> socket 433 "ricevitore"  (segnale verso GPIO19, dietro buffer)
  //   TX -> socket 433 "trasmettitore" (segnale da GPIO21)
  #define PIN_SCS_RX       19
  #define PIN_SCS_TX       21

  // ATTENZIONE (A4): non usare GPIO 2/15/5/4 (relè!), 36/39/27/14 (ingressi
  // ottici), 32/33/34/35 (ingressi analogici condizionati), 25/26 (DAC),
  // 18 (buzzer), 16/17 (RS232), 13 (1-Wire), 0 (tasto S2), 12 (strapping).
  // Se i socket 433 non fossero presenti sulla tua revisione, usa i socket
  // IR (GPIO23 in / GPIO22 out) e imposta qui sotto (o da CLI: `pins 23 22`).
  #define PIN_LED          -1     // nessun LED libero sulla A4
  #define SCS_ADC_ENABLED  0      // ingressi analogici condizionati: usa il multimetro
  #define PIN_ADC_BUS      -1
  #define PIN_SCS_THR      -1     // v2: soglia PWM non usata su A4
#else
  // ---------------------- ESP32 DevKit generico ---------------------------
  #define PIN_SCS_RX       16     // RX dal front-end (OUT comparatore, via 1k)
  #define PIN_SCS_TX       17     // TX verso il front-end (inverter -> BC337)
  #define PIN_LED          2      // LED di stato sulla dev board (opzionale)
  #define SCS_ADC_ENABLED  1      // partitore Vx per misura livelli bus
  #define PIN_ADC_BUS      34     // (opzionale) solo su profilo DevKit
  #define PIN_SCS_THR      25     // v2: GPIO libero per il PWM della soglia
#endif

// ---------- v2: soglia del comparatore regolata via PWM (0..100%) ----------
// Il front-end v2 non ha trimmer: l'ESP32 genera un PWM che, partito 10k/10k
// e filtrato (1uF), imposta la soglia di confronto col segnale del bus.
// 0% = soglia ~0 V (massima sensibilita'), 100% = ~1,65 V.
#define SCS_THR_ENABLED      1
#define SCS_THR_PWM_HZ       4000
#define SCS_THR_PWM_BITS     10
// 70 % = soglia ~1,16 V = bus a ~25 V (vedi docs/01 §0.1). Il valore giusto dipende
// dall'impianto: usa `thr auto` (taratura automatica dal livello di riposo) e `save`.
#define SCS_THR_DEFAULT_PCT  70

// ---------- TX a impulsi (front-end v3) ----------
// Sul BUS SCS un bit "0" NON e' un bit UART pieno: e' un impulso di ~34 us
// all'inizio dei 104 us del bit (misure pubbliche e driver del gateway SCSGate).
// Il firmware genera gli impulsi sul pin TX; la UART serve solo a ricevere
// (il front-end v3 "allunga" gli impulsi ricevuti per renderli leggibili alla UART).
#define SCS_TX_PULSE_US      34

#define SCS_TX_ENABLED  1       // metti 0 per modalita' "solo ricezione"
#define SCS_RX_INVERT   0       // metti 1 se il tuo front-end inverte RX (idle LOW)

// ----------------------------- BUS SCS -------------------------------------
#define SCS_BAUD                9600    // deve restare 9600
#define SCS_IDLE_BEFORE_TX_MS   10      // bus libero da X ms prima di trasmettere
#define SCS_MAX_WAIT_IDLE_MS    2000    // attesa massima per il bus libero
#define SCS_ACK_TIMEOUT_MS      300     // attesa riscontro 0xA5 dopo ogni invio
#define SCS_TX_REPEATS          8       // invii max per comando (stop su ack)
#define SCS_RETRY_GAP_MS        50      // pausa tra un invio e il successivo

// ------------------------------ RETE ---------------------------------------
#define WIFI_SSID_DEFAULT   "LA_TUA_WIFI"
#define WIFI_PASS_DEFAULT   "LA_TUA_PASSWORD"

#define MQTT_HOST_DEFAULT   "192.168.1.50"
#define MQTT_PORT_DEFAULT   1883
#define MQTT_USER_DEFAULT   ""
#define MQTT_PASS_DEFAULT   ""
#define MQTT_ID_DEFAULT     "scscasa"

#define MQTT_DISCOVERY       1   // 1 = auto-discovery Home Assistant
#define MQTT_PUBLISH_FRAMES  0   // 1 = pubblica TUTTE le trame su scs/<id>/frame

// --------------------------- BLUETOOTH (BLE) --------------------------------
// Comando luci dal telefono Android via Bluetooth, anche senza WiFi/MQTT.
// Servizio "Nordic UART": usa un'app come "Serial Bluetooth Terminal"
// (vedi docs/08-bluetooth-android.md). Comandi: on/off/toggle/dim/list/help.
// ⚠️ Con il BLE il firmware non entra nella partizione di default: serve lo
// schema "Huge APP (3MB No OTA)" (gia' impostato in platformio.ini; in
// Arduino IDE: Strumenti > Partition Scheme). Metti 0 per togliere il BLE.
// XIAO ESP32S3 (profilo 3): Bluetooth tolto, WiFi sempre senza risparmio energetico.
// (Con 1 si compila lo stack NimBLE dell'S3: codice presente ma mai provato.)
#if BOARD_PROFILE == 3
  #define BLE_ENABLED   0
#else
  #define BLE_ENABLED   1
#endif
#define BLE_NAME        "SCS-ESP32"   // nome visibile dal telefono
#define BLE_PASSKEY     123456        // PIN di accoppiamento (6 cifre): CAMBIALO!

// ------------------------------ ALEXA ----------------------------------------
// La scheda si presenta ad Alexa come un bridge Philips Hue (solo rete locale,
// niente cloud ne' account). Con un Echo nella stessa rete WiFi: "Alexa, rileva i
// dispositivi" -> compaiono luci e dimmer con i nomi dati con `name`.
// Usa la porta 80 (gia' quella della pagina web). Metti 0 per toglierlo.
#define HUE_ENABLED     1

// ----------------------- DISPOSITIVI: APPRENDIMENTO --------------------------
// Il firmware IMPARA da solo luci, dimmer e tapparelle: quando premi un pulsante
// a muro vede l'indirizzo A/PL sul bus, lo aggiunge all'elenco e lo salva.
// Nome e tipo si cambiano da seriale, Bluetooth o web: `name 2.5 Cucina`,
// `type 2.5 dimmer`; `list` mostra tutto, `learn off` ferma l'apprendimento.
#define SCS_LEARN_DEFAULT    1   // 1 = apprendimento attivo alla prima accensione

// Pressioni dei pulsanti a muro come eventi per Home Assistant (on/off/dim/
// up/down/stop, piu' "double" se lo stesso indirizzo viene premuto due volte
// entro SCS_BTN_DOUBLE_MS). Trame identiche entro SCS_BTN_REPEAT_MS sono
// ritrasmissioni della stessa pressione e vengono ignorate.
#define SCS_BTN_REPEAT_MS    250
#define SCS_BTN_DOUBLE_MS    800
// Attuatori con pulsante integrato: sul bus mandano solo il nuovo stato. Un cambio di
// stato senza comandi nei SCS_LOCAL_WINDOW_MS precedenti diventa una pressione "locale".
// Misurato: la risposta a un comando arriva entro ~0,1 s; con 2 s si perdeva un tasto
// locale premuto subito dopo un comando a muro sulla stessa luce.
// Dopo un comando di gruppo/generale rispondono molti attuatori in fila: la finestra
// SCS_GROUP_WINDOW_MS riparte a ogni risposta, finche' il bus non resta calmo.
#define SCS_LOCAL_WINDOW_MS  700
#define SCS_GROUP_WINDOW_MS  1500

// -------------------- DISPOSITIVI FISSI (facoltativi) ------------------------
// Qui si possono scrivere a mano dispositivi da avere sempre in elenco (anche
// prima di averli visti sul bus). Con l'apprendimento di solito non serve.
// Attenzione: nel solo controllo carichi (F421) i F412 hanno di solito solo il
// configuratore CC (priorita') e NESSUN A/PL: allora i comandi non li
// raggiungono. Vedi docs/02 §7 "Caso pratico: F421 + F412".
// type: 0 = luce on/off, 1 = dimmer, 2 = tapparella
struct ScsDeviceCfg {
  const char* name;
  uint8_t A;
  uint8_t PL;
  uint8_t type;
};

static const ScsDeviceCfg DEVICES[] = {
  // { "Cucina",  2, 5, 0 },      // esempio: togli le // e metti A/PL veri
  { nullptr, 0, 0, 0 }            // fine elenco: lasciare sempre per ultima
};
#define DEVICES_COUNT (sizeof(DEVICES) / sizeof(DEVICES[0]) - 1)

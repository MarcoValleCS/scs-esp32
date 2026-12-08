// ============================================================================
//  SCS-ESP32 — firmware principale
//  Ponte tra il BUS SCS (BTicino/Legrand MyHOME) e WiFi: MQTT + REST + CLI.
//
//  Uso rapido:
//   1. compila con PlatformIO (vedi platformio.ini)
//   2. apri il monitor seriale a 115200: comandi `help`, `mon on`, `bus`, `send`
//   3. configura rete e broker: `wifi <ssid> <pass>`, `mqtt <host>`, `save`
//
//  AVVERTENZA: progetto amatoriale, protocollo reverse-engineered, nessuna
//  garanzia. Prima di abilitare il pilotaggio (TX) leggi docs/03.
// ============================================================================
#include <Arduino.h>
#include <string.h>
#include <strings.h>
#include <WiFi.h>
#include <WebServer.h>
#include <PubSubClient.h>
#include <Preferences.h>

#include "config.h"
#include "scs.h"
#include "ble_uart.h"
#include "devices.h"
#if HUE_ENABLED
#include "hue.h"
#endif

// ----------------------------- oggetti globali ------------------------------
static ScsBus         scs;
static WebServer      server(80);
static WiFiClient     wifiClient;
static PubSubClient   mqtt(wifiClient);
static Preferences    prefs;

// Stato noto per indirizzo (indice = (A&0xF)*16 + (PL&0xF)).
// 256 voci: le trame dal bus possono portare qualunque nibble A (0..15).
static volatile uint8_t g_stateKnown[256];  // 0=sconosciuto, 1=OFF, 2=ON
static volatile uint8_t g_level[256];       // 0..100 (dimmer)
static uint8_t  g_cover[256];               // tapparelle: 0=?, 1=in salita, 2=in discesa, 3=ferma
static uint32_t g_btnMs[256];               // ultima pressione di un pulsante a muro (per il doppio click)
static uint8_t  g_btnState[256];            // codice dell'ultima pressione
static uint8_t  g_lastStat[256];            // ultimo codice di stato visto (0xFF = mai): cambi = tasto locale
static uint32_t g_cmdMs[256];               // ultimo comando per l'indirizzo (pulsante a muro o ESP32)
static uint32_t g_groupMs = 0;              // ultimo comando di gruppo/ambiente/generale

// Configurazione (NVS o default da config.h)
static char     cfg_ssid[33]     = WIFI_SSID_DEFAULT;
static char     cfg_pass[65]     = WIFI_PASS_DEFAULT;
static char     cfg_mqttHost[64] = MQTT_HOST_DEFAULT;
static uint16_t cfg_mqttPort     = MQTT_PORT_DEFAULT;
static char     cfg_mqttUser[33] = MQTT_USER_DEFAULT;
static char     cfg_mqttPass[65] = MQTT_PASS_DEFAULT;
static char     cfg_id[33]       = MQTT_ID_DEFAULT;
static char     cfg_hueMac[18]   = "";      // identita' del bridge Hue ("" = MAC della scheda)

// Monitor
static bool  serialMon = false;             // stampa trame su seriale (`mon on`)
// Bluetooth acceso? (comando `ble on|off`, salvato). Con il BLE acceso il WiFi DEVE stare
// in risparmio energetico: misurato ping medio 580-730 ms con 10-13% di pacchetti persi,
// troppo per Alexa (risposte lente) e MQTT (timeout). Spento: WiFi senza risparmio.
static bool  g_bleOn = BLE_ENABLED;
static bool  webStarted = false;            // server web avviato (dopo il WiFi)
static String monRing[8];
static uint8_t monIdx = 0;

static uint32_t lastWifiTry = 0;
static uint32_t lastMqttTry = 0;
static int      g_mqttLastRc = 999;          // ultimo errore MQTT mostrato (999 = nessuno ancora)
// ripristino di dispositivi e nomi dalla discovery "retained" (es. dopo un cambio di scheda)
static uint8_t  g_restoreState = 0;          // 0 da fare, 1 in ascolto, 2 fatto
static uint32_t g_restoreUntil = 0;
static uint8_t  g_restoreSeen = 0, g_restoreAdded = 0, g_restoreUpdated = 0;
#if PIN_LED >= 0
static uint32_t lastLed     = 0;
#endif

// ------------------------------ richieste comando ---------------------------
struct CmdReq {
  uint8_t kind;      // 0 = azione (A/PL), 1 = trama grezza
  uint8_t act;       // kind 0: 0=ON 1=OFF 2=TOGGLE 3=DIM 4=SU 5=GIU' 6=STOP (tapparelle)
  uint8_t A, PL;
  uint8_t level;     // DIM: 10..100 | raw: ripetizioni
  uint8_t len;
  uint8_t frame[11];
};

// ------------------------------- utilita' -----------------------------------
static uint8_t idxOf(uint8_t A, uint8_t PL) { return (uint8_t)(((A & 0x0F) << 4) | (PL & 0x0F)); }

// un comando e' partito/arrivato per quell'indirizzo: lo stato che segue e' la sua risposta
static void markCmd(uint8_t i) { uint32_t n = millis(); g_cmdMs[i] = n ? n : 1; }

static const char* ACT_NAMES[7] = { "ON", "OFF", "TOGGLE", "DIM", "SU", "GIU", "STOP" };

// azione da testo (seriale, Bluetooth, web): -1 se sconosciuta
static int parseAct(const char* s) {
  if (!s) return -1;
  if (!strcasecmp(s, "on") || !strcasecmp(s, "accendi"))                          return 0;
  if (!strcasecmp(s, "off") || !strcasecmp(s, "spegni"))                          return 1;
  if (!strcasecmp(s, "toggle"))                                                   return 2;
  if (!strcasecmp(s, "dim"))                                                      return 3;
  if (!strcasecmp(s, "up") || !strcasecmp(s, "su") || !strcasecmp(s, "apri"))     return 4;
  if (!strcasecmp(s, "down") || !strcasecmp(s, "giu") || !strcasecmp(s, "chiudi")) return 5;
  if (!strcasecmp(s, "stop"))                                                     return 6;
  return -1;
}

static const char* stateText(uint8_t A, uint8_t PL, uint8_t type) {
  uint8_t i = idxOf(A, PL);
  if (type == DEV_TAPPARELLA) {
    static const char* cv[4] = { "?", "SU", "GIU", "FERMA" };
    return cv[g_cover[i] & 3];
  }
  return (g_stateKnown[i] == 0) ? "?" : (g_stateKnown[i] == 2 ? "ON" : "OFF");
}

static bool parseAddrStr(const char* s, uint8_t& A, uint8_t& PL) {
  if (!s) return false;
  int a = -1, p = -1;
  if (sscanf(s, "%d.%d", &a, &p) != 2) return false;
  if (a < 0 || a > 10 || p < 0 || p > 15) return false;
  if (a == 0 && p == 0) return false;
  A = (uint8_t)a; PL = (uint8_t)p;
  return true;
}

static int parseHexBytes(const char* s, uint8_t* out, int maxn) {
  int n = 0;
  while (*s && n < maxn) {
    while (*s == ' ' || *s == ',') s++;
    if (!*s) break;
    int hi = -1, lo = -1;
    auto hexval = [](char c) -> int {
      if (c >= '0' && c <= '9') return c - '0';
      if (c >= 'a' && c <= 'f') return c - 'a' + 10;
      if (c >= 'A' && c <= 'F') return c - 'A' + 10;
      return -1;
    };
    hi = hexval(*s++); if (hi < 0) return -1;
    lo = hexval(*s++); if (lo < 0) return -1;
    out[n++] = (uint8_t)((hi << 4) | lo);
  }
  return n;
}

static void frameToHex(const uint8_t* f, uint8_t len, char* out, size_t outSize) {
  size_t p = 0;
  out[0] = 0;
  for (uint8_t i = 0; i < len && p + 3 < outSize; i++) {
    p += snprintf(out + p, outSize - p, "%02X%s", f[i], (i + 1 < len) ? " " : "");
  }
}

static void monPush(const String& line) {
  monRing[monIdx] = line;
  monIdx = (uint8_t)((monIdx + 1) % 8);
}

// ------------- tabella delle trame viste (per scoprire i codici) -------------
// Con `frames` si vedono le trame DIVERSE comparse sul bus, quante volte e quando.
// Serve negli impianti senza pulsanti a muro (es. F421 + F412 del controllo
// carichi): premi il tasto di forzatura di un F412 o provoca uno stacco, poi
// `frames` mostra le trame nuove da studiare o da replicare con `raw`.
#define SEEN_MAX 16
struct SeenFrame { uint8_t len; uint8_t f[11]; uint16_t count; uint32_t lastMs; };
static SeenFrame g_seen[SEEN_MAX];
static uint8_t   g_seenN = 0;

static void seenAdd(const uint8_t* f, uint8_t len) {
  if (len > sizeof(g_seen[0].f)) len = sizeof(g_seen[0].f);
  const uint32_t now = millis();
  for (uint8_t i = 0; i < g_seenN; i++) {
    if (g_seen[i].len == len && memcmp(g_seen[i].f, f, len) == 0) {
      if (g_seen[i].count < 65535) g_seen[i].count++;
      g_seen[i].lastMs = now;
      return;
    }
  }
  uint8_t k = g_seenN;
  if (g_seenN < SEEN_MAX) {
    g_seenN++;
  } else {                                     // piena: sostituisce la meno recente
    k = 0;
    for (uint8_t i = 1; i < SEEN_MAX; i++) {
      if ((now - g_seen[i].lastMs) > (now - g_seen[k].lastMs)) k = i;
    }
  }
  g_seen[k].len = len;
  memcpy(g_seen[k].f, f, len);
  g_seen[k].count = 1;
  g_seen[k].lastMs = now;
}

// ------------------ SOGLIA COMPARATORE via PWM (v2, senza trimmer) ---------
// Il PWM (0..3,3 V) passa dal partitore 10k/10k + filtro 1uF verso l'ingresso
// invertente del LM393: 0% -> soglia ~0 V, 100% -> soglia ~1,65 V.
#if SCS_THR_ENABLED && (PIN_SCS_THR >= 0)
  #define THR_PWM_CH 7
static uint8_t thrPin = PIN_SCS_THR;
static uint8_t thrPct = SCS_THR_DEFAULT_PCT;

static void thrApply(uint8_t pct) {
  if (pct > 100) pct = 100;
  uint32_t duty = ((uint32_t)pct * ((1UL << SCS_THR_PWM_BITS) - 1)) / 100;
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(thrPin, duty);
#else
  ledcWrite(THR_PWM_CH, duty);
#endif
  thrPct = pct;
}

#if CONFIG_IDF_TARGET_ESP32S3
// ESP32-S3: no 0/45/46 (strapping), 19/20 (USB), 22..25 (non esistono), 26..37 (flash e
// PSRAM), 43/44 (UART0, messaggi del bootloader). GPIO3 e' strapping ma solo per il JTAG.
static bool thrPinValid(int pin) {
  if (pin < 1 || pin > 48) return false;
  if (pin == 19 || pin == 20) return false;
  if (pin >= 22 && pin <= 37) return false;
  if (pin == 43 || pin == 44 || pin == 45 || pin == 46) return false;
  return true;
}
#define THR_PIN_HELP "1..18, 21, 38..42, 47, 48"
#else
// pin utilizzabile come uscita PWM della soglia: no flash (6..11), no seriale USB (1, 3),
// no pin solo-ingresso (34..39). GPIO12 va bene: il front-end lo tiene a massa al boot.
static bool thrPinValid(int pin) {
  if (pin < 0 || pin > 33) return false;
  if (pin >= 6 && pin <= 11) return false;
  if (pin == 1 || pin == 3) return false;
  return true;
}
#define THR_PIN_HELP "0..33, esclusi 1, 3 e 6..11"
#endif

static bool thrAttached = false;

static void thrAttach(uint8_t pin) {
  if (thrAttached && pin != thrPin) {          // il pin precedente torna un ingresso
#if ESP_ARDUINO_VERSION_MAJOR >= 3
    ledcDetach(thrPin);
#else
    ledcDetachPin(thrPin);
#endif
    pinMode(thrPin, INPUT);
  }
  // safe state: livello basso (soglia ~0) finche' il PWM non parte
  pinMode(pin, OUTPUT);
  digitalWrite(pin, LOW);
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttach(pin, SCS_THR_PWM_HZ, SCS_THR_PWM_BITS);
#else
  ledcSetup(THR_PWM_CH, SCS_THR_PWM_HZ, SCS_THR_PWM_BITS);
  ledcAttachPin(pin, THR_PWM_CH);
#endif
  thrPin = pin;
  thrAttached = true;
  thrApply(thrPct);
}

// ---- taratura automatica della soglia (senza oscilloscopio e senza traffico) ----
// Alza la soglia a passi dell'1 % finche' l'uscita RX resta bassa: quel punto
// corrisponde al livello di RIPOSO del bus (+ l'isteresi di R7). Poi la riporta
// giu' di `margin` punti; 1 punto = ~0,35 V sul bus.
// Misure sull'impianto reale (25/11/2026, bus 27 V): i bit "0" scendono di soli ~2 V
// e l'isteresi effettiva e' ~0,9 V (a 2 punti dal riposo il comparatore resta basso,
// a 3 punti sbaglia qualche bit, da 4 in giu' tutto pulito; a 7 punti non riceveva
// nulla). Con 4 punti scatta ~1,4 V sotto il riposo e rilascia ~0,5 V sotto.
static const int THR_AUTO_MARGIN = 4;
static const float THR_HYST_BUS_V = 0.9f;
static bool rxMostlyLow(uint16_t ms) {
  uint32_t t0 = millis(), n = 0, low = 0;
  while ((millis() - t0) < ms) {
    n++;
    if (digitalRead(scs.rxPin()) == LOW) low++;
    delayMicroseconds(200);
  }
  return n > 0 && low * 10 >= n * 9;          // basso per almeno il 90 % del tempo
}

static void thrAuto(int margin) {
  const uint8_t old = thrPct;
  Serial.println(F("[THR] taratura automatica (bus collegato e a riposo, ~4 s)..."));
  thrApply(40);
  delay(80);
  if (rxMostlyLow(40)) {
    thrApply(old); delay(30); scs.flushRx();
    Serial.println(F("[THR] ERRORE: RX basso gia' al 40% -> bus spento o J1 scollegato, front-end"
                     " senza 3,3 V, oppure filo RX sbagliato. Soglia lasciata com'era."));
    return;
  }
  int flip = -1;
  for (int p = 41; p <= 100; p++) {
    thrApply((uint8_t)p);
    delay(30);                                 // filtro R13/R14/C5: tau 5 ms
    if (rxMostlyLow(30) && rxMostlyLow(60)) { flip = p; break; }   // conferma: no falsi da traffico
  }
  if (flip < 0) {
    thrApply(old); delay(30); scs.flushRx();
    Serial.printf("[THR] ERRORE: RX mai basso fino al 100%% -> filo THR (J2 pin 1 <-> GPIO%u)"
                  " scollegato? Soglia lasciata com'era.\n", (unsigned)thrPin);
    return;
  }
  int np = flip - margin;
  if (np < 1) np = 1;
  thrApply((uint8_t)np);
  delay(60);
  scs.flushRx();
  const float vxIdle  = 0.0165f * flip - 0.044f;   // al cambio: Vth = VX riposo + isteresi R7
  const float busIdle = vxIdle * 21.0f + 1.2f;     // partitore /21 + caduta del ponte M7
  Serial.printf("[THR] riposo trovato a thr %d -> bus a riposo ~%.1f V (+/-0,5 V)\n", flip, (double)busIdle);
  Serial.printf("[THR] soglia impostata a %d%% (%d punti sotto): scatta a ~%.1f V, rilascia a ~%.1f V\n",
                np, margin, (double)(busIdle - 0.3465f * margin),
                (double)(busIdle + THR_HYST_BUS_V - 0.3465f * margin));
  if (busIdle < 20.0f || busIdle > 30.5f)
    Serial.println(F("[THR] ATTENZIONE: riposo fuori dal normale (atteso 24..29 V): controlla i collegamenti"));
  Serial.println(F("[THR] controlla con 'mon on' o 'frames' (trame con checksum OK), poi 'save'"));
}
#else
static uint8_t thrPct = 0;
#endif

// ------------------------------ MQTT ----------------------------------------
static void pub(const char* topic, const char* payload, bool retain) {
  if (mqtt.connected()) mqtt.publish(topic, payload, retain);
}

static void publishState(uint8_t A, uint8_t PL) {
  uint8_t i = idxOf(A, PL);
  if (g_stateKnown[i] == 0) return;
  char t[80], pl[16];
  bool on = (g_stateKnown[i] == 2);

  snprintf(t, sizeof(t), "scs/%s/state/%u.%u", cfg_id, (unsigned)A, (unsigned)PL);
  pub(t, on ? "ON" : "OFF", true);

  // luminosita' (0..255) - utile ai dimmer, innocua per le luci on/off
  uint8_t lvl = g_level[i];
  if (lvl > 100) lvl = 100;
  int bri = on ? (int)((lvl * 255) / 100) : 0;
  snprintf(pl, sizeof(pl), "%d", bri);
  snprintf(t, sizeof(t), "scs/%s/brightness/%u.%u", cfg_id, (unsigned)A, (unsigned)PL);
  pub(t, pl, true);
}

// tapparella: scs/<id>/shutter/<A>.<PL> = opening | closing | stopped
static void publishCover(uint8_t A, uint8_t PL) {
  static const char* cv[4] = { nullptr, "opening", "closing", "stopped" };
  uint8_t c = g_cover[idxOf(A, PL)] & 3;
  if (!c) return;
  char t[80];
  snprintf(t, sizeof(t), "scs/%s/shutter/%u.%u", cfg_id, (unsigned)A, (unsigned)PL);
  pub(t, cv[c], true);
}

// pressione di un pulsante a muro: scs/<id>/button/<A>.<PL> = {"event_type":"on"}
static void publishButton(uint8_t A, uint8_t PL, const char* ev) {
  char t[80], p[40];
  snprintf(t, sizeof(t), "scs/%s/button/%u.%u", cfg_id, (unsigned)A, (unsigned)PL);
  snprintf(p, sizeof(p), "{\"event_type\":\"%s\"}", ev);
  pub(t, p, false);
}

// toglie da Home Assistant le entita' di un indirizzo (payload vuoto retained)
static void removeDevDiscovery(uint8_t A, uint8_t PL) {
#if MQTT_DISCOVERY
  static const char* plat[3] = { "light", "cover", "event" };
  char topic[110];
  for (uint8_t k = 0; k < 3; k++) {
    snprintf(topic, sizeof(topic), "homeassistant/%s/%s_%u%u%s/config", plat[k], cfg_id,
             (unsigned)A, (unsigned)PL, k == 2 ? "_btn" : "");
    pub(topic, "", true);
  }
#endif
}

// entita' Home Assistant di un dispositivo: luce (con luminosita' se dimmer) o
// tapparella, piu' un'entita' "event" con le pressioni del pulsante a muro
static void publishDevDiscovery(const DevEntry& d) {
#if MQTT_DISCOVERY
  char topic[110];
  char payload[900];
  char devj[100], avty[110];
  const unsigned A = d.A, PL = d.PL;
  snprintf(devj, sizeof(devj), "\"dev\":{\"ids\":[\"%s\"],\"name\":\"SCS Bridge\",\"mf\":\"DIY\"}", cfg_id);
  snprintf(avty, sizeof(avty), "\"avty_t\":\"scs/%s/online\",\"pl_avail\":\"online\",\"pl_not_avail\":\"offline\"", cfg_id);

  // se il tipo e' cambiato, l'entita' vecchia sta su un'altra piattaforma: va tolta
  snprintf(topic, sizeof(topic), "homeassistant/%s/%s_%u%u/config",
           d.type == DEV_TAPPARELLA ? "light" : "cover", cfg_id, A, PL);
  pub(topic, "", true);

  if (d.type == DEV_TAPPARELLA) {
    snprintf(topic, sizeof(topic), "homeassistant/cover/%s_%u%u/config", cfg_id, A, PL);
    snprintf(payload, sizeof(payload),
      "{\"name\":\"%s\",\"uniq_id\":\"%s_%u%u\","
      "\"cmd_t\":\"scs/%s/cover/%u.%u\",\"stat_t\":\"scs/%s/shutter/%u.%u\","
      "\"payload_open\":\"OPEN\",\"payload_close\":\"CLOSE\",\"payload_stop\":\"STOP\","
      "\"state_opening\":\"opening\",\"state_closing\":\"closing\",\"state_stopped\":\"stopped\","
      "%s,%s}",
      d.name, cfg_id, A, PL, cfg_id, A, PL, cfg_id, A, PL, avty, devj);
  } else if (d.type == DEV_DIMMER) {
    snprintf(topic, sizeof(topic), "homeassistant/light/%s_%u%u/config", cfg_id, A, PL);
    snprintf(payload, sizeof(payload),
      "{\"name\":\"%s\",\"uniq_id\":\"%s_%u%u\","
      "\"stat_t\":\"scs/%s/state/%u.%u\",\"cmd_t\":\"scs/%s/set/%u.%u\","
      "\"bri_stat_t\":\"scs/%s/brightness/%u.%u\",\"bri_cmd_t\":\"scs/%s/dim/%u.%u\","
      "\"on_cmd_type\":\"brightness\",%s,%s}",
      d.name, cfg_id, A, PL, cfg_id, A, PL, cfg_id, A, PL, cfg_id, A, PL, cfg_id, A, PL, avty, devj);
  } else {
    snprintf(topic, sizeof(topic), "homeassistant/light/%s_%u%u/config", cfg_id, A, PL);
    snprintf(payload, sizeof(payload),
      "{\"name\":\"%s\",\"uniq_id\":\"%s_%u%u\","
      "\"stat_t\":\"scs/%s/state/%u.%u\",\"cmd_t\":\"scs/%s/set/%u.%u\",%s,%s}",
      d.name, cfg_id, A, PL, cfg_id, A, PL, cfg_id, A, PL, avty, devj);
  }
  pub(topic, payload, true);

  snprintf(topic, sizeof(topic), "homeassistant/event/%s_%u%u_btn/config", cfg_id, A, PL);
  snprintf(payload, sizeof(payload),
    "{\"name\":\"%s pulsante\",\"uniq_id\":\"%s_%u%u_btn\",\"stat_t\":\"scs/%s/button/%u.%u\","
    "\"event_types\":[\"on\",\"off\",\"dim\",\"up\",\"down\",\"stop\",\"double\"],"
    "\"icon\":\"mdi:gesture-tap-button\",%s,%s}",
    d.name, cfg_id, A, PL, cfg_id, A, PL, avty, devj);
  pub(topic, payload, true);
#else
  (void)d;
#endif
}

// ------------------------ salute del collegamento col bus ---------------------
// Un filo jumper staccato tra A6 e scheda (successo davvero il 30/11/2026) rende la
// scheda "sorda": niente stati dal bus, comandi che non arrivano, luci segnate accese.
// Due controlli:
//  - RICEZIONE, ogni minuto a bus fermo, SENZA trasmettere nulla: soglia al massimo
//    per ~0,1 s -> l'uscita RX deve andare bassa (front-end alimentato e collegato);
//    con la soglia normale, a bus fermo, deve stare alta (bus con tensione).
//  - TRASMISSIONE, a ogni comando: la scheda deve sentire la propria trama (eco).
enum { BUS_UNKNOWN = 0, BUS_OK, BUS_RX_FAULT, BUS_NO_POWER, BUS_TX_FAULT };
static uint8_t  g_busHealth    = BUS_UNKNOWN;
static uint8_t  g_busRxFails   = 0;     // controlli di ricezione falliti di fila
static uint8_t  g_busRxLast    = 0;     // ultimo esito: 0 ok, 1 ricezione muta, 2 bus senza tensione
static uint8_t  g_busTxFails   = 0;     // invii di fila senza eco
static uint32_t g_busLastCheck = 0;
static uint32_t g_busLastTxTest = 0;

static const char* busHealthText(uint8_t h) {
  switch (h) {
    case BUS_OK:       return "ok";
    case BUS_RX_FAULT: return "la scheda non riceve il bus: controlla i fili 3V3, GND, THR e RX tra ESP32 e front-end";
    case BUS_NO_POWER: return "bus senza tensione: controlla J1 e l'alimentatore del bus";
    case BUS_TX_FAULT: return "i comandi non arrivano sul bus: controlla il filo TX (J2 pin 4, vedi 'stat')";
    default:           return "controllo in corso";
  }
}

static void busPublish() {
  if (g_busHealth == BUS_UNKNOWN) return;
  char t[64];
  snprintf(t, sizeof(t), "scs/%s/bus", cfg_id);
  pub(t, g_busHealth == BUS_OK ? "ON" : "OFF", true);
  snprintf(t, sizeof(t), "scs/%s/bus/diagnosi", cfg_id);
  pub(t, busHealthText(g_busHealth), true);
}

static void busSetHealth() {
  uint8_t h = BUS_OK;
  if (g_busRxFails >= 2)      h = (g_busRxLast == 2) ? BUS_NO_POWER : BUS_RX_FAULT;   // la ricezione viene prima
  else if (g_busTxFails >= 2) h = BUS_TX_FAULT;
  else if (g_busRxFails > 0)  return;                                    // un solo esito storto: aspetta conferma
  if (h == g_busHealth) return;
  const bool wasBad = (g_busHealth != BUS_UNKNOWN && g_busHealth != BUS_OK);
  g_busHealth = h;
  char b[180];
  if (h == BUS_OK) snprintf(b, sizeof(b), "[BUS] collegamento col bus ok%s", wasBad ? " (problema risolto)" : "");
  else             snprintf(b, sizeof(b), "[BUS] PROBLEMA: %s", busHealthText(h));
  Serial.println(b);
  monPush(String(b));
  strlcat(b, "\n", sizeof(b));
  bleSend(b);
  busPublish();
}

// esito di un invio: ha sentito la propria trama?
static void busNoteSend(bool echoed) {
  if (echoed) g_busTxFails = 0;
  else if (g_busTxFails < 250) g_busTxFails++;
  busSetHealth();
}

#if SCS_THR_ENABLED && (PIN_SCS_THR >= 0)
// 0 = ok, 1 = la ricezione non risponde, 2 = bus senza tensione. Niente trasmissioni.
static uint8_t busRxCheck() {
  if (rxMostlyLow(30)) return 2;              // a soglia normale e bus fermo RX deve essere alto
  const uint8_t keep = thrPct;
  thrApply(100);
  delay(40);                                  // filtro della soglia: tau 5 ms
  const bool low = rxMostlyLow(25);
  thrApply(keep);
  delay(40);
  scs.flushRx();                              // byte spuri della prova
  return low ? 0 : 1;
}
#endif

static void publishDiscovery() {
#if MQTT_DISCOVERY
  for (uint8_t k = 0; k < devCount(); k++) {
    const DevEntry* d = devAt(k);
    publishDevDiscovery(*d);
    publishState(d->A, d->PL);
    publishCover(d->A, d->PL);
    mqtt.loop();                                 // 30+ dispositivi: tiene viva la connessione
  }
#if MQTT_DISCOVERY && SCS_THR_ENABLED && (PIN_SCS_THR >= 0)
  // entita' "number" per la soglia del comparatore (regolabile da HA)
  {
    char topic[110];
    char payload[420];
    snprintf(topic, sizeof(topic), "homeassistant/number/%s_thr/config", cfg_id);
    snprintf(payload, sizeof(payload),
      "{\"name\":\"Soglia bus RX\",\"uniq_id\":\"%s_thr\","
      "\"stat_t\":\"scs/%s/thr\",\"cmd_t\":\"scs/%s/thr/set\","
      "\"min\":0,\"max\":100,\"step\":1,\"mode\":\"slider\","
      "\"icon\":\"mdi:tune\",\"entity_category\":\"config\","
      "\"dev\":{\"ids\":[\"%s\"],\"name\":\"SCS Bridge\",\"mf\":\"DIY\"}}",
      cfg_id, cfg_id, cfg_id, cfg_id);
    pub(topic, payload, true);
  }
#endif
#if MQTT_DISCOVERY
  // salute del collegamento col bus: "Bus SCS" (connesso / problema) + diagnosi a parole
  {
    char topic[110];
    char payload[420];
    snprintf(topic, sizeof(topic), "homeassistant/binary_sensor/%s_bus/config", cfg_id);
    snprintf(payload, sizeof(payload),
      "{\"name\":\"Bus SCS\",\"uniq_id\":\"%s_bus\",\"stat_t\":\"scs/%s/bus\","
      "\"dev_cla\":\"connectivity\",\"entity_category\":\"diagnostic\","
      "\"dev\":{\"ids\":[\"%s\"],\"name\":\"SCS Bridge\",\"mf\":\"DIY\"}}",
      cfg_id, cfg_id, cfg_id);
    pub(topic, payload, true);
    snprintf(topic, sizeof(topic), "homeassistant/sensor/%s_bus_diag/config", cfg_id);
    snprintf(payload, sizeof(payload),
      "{\"name\":\"Bus SCS diagnosi\",\"uniq_id\":\"%s_bus_diag\",\"stat_t\":\"scs/%s/bus/diagnosi\","
      "\"icon\":\"mdi:lan-check\",\"entity_category\":\"diagnostic\","
      "\"dev\":{\"ids\":[\"%s\"],\"name\":\"SCS Bridge\",\"mf\":\"DIY\"}}",
      cfg_id, cfg_id, cfg_id);
    pub(topic, payload, true);
    busPublish();
  }
#endif
#endif
}

static void mqttEnsure();   // forward

// comandi in attesa di esecuzione (eseguiti nel loop uno alla volta, niente
// task RTOS). Piccola coda: HA (ON + luminosita'), web, MQTT e BLE possono
// arrivare nello stesso giro di loop.
#define CMD_QUEUE_LEN 24          // "Alexa, spegni tutte le luci" ne manda uno per luce, tutti insieme
static CmdReq  cmdQueue[CMD_QUEUE_LEN];
static uint8_t cmdHead = 0, cmdCount = 0;

static bool cmdPush(const CmdReq& r) {
  if (cmdCount >= CMD_QUEUE_LEN) { Serial.println(F("[CMD] coda piena, comando ignorato")); return false; }
  cmdQueue[(cmdHead + cmdCount) % CMD_QUEUE_LEN] = r;
  cmdCount++;
  return true;
}

static bool enqueueAction(uint8_t A, uint8_t PL, uint8_t act, uint8_t level) {
  CmdReq r;
  memset(&r, 0, sizeof(r));
  r.kind = 0; r.A = A; r.PL = PL;
  r.act = act; r.level = level;
  return cmdPush(r);
}

static bool enqueueRaw(const uint8_t* f, uint8_t len, uint8_t repeats) {
  CmdReq r;
  memset(&r, 0, sizeof(r));
  r.kind = 1;
  r.level = repeats;               // per kind 1: numero invii (default 1 per i toggle!)
  r.len = len;
  memcpy(r.frame, f, len);
  return cmdPush(r);
}

// Una configurazione di discovery "retained" trovata sul broker:
//   topic   homeassistant/light|cover/<id>_<A><PL>/config
//   payload {"name":"Cucina",...,"cmd_t":"scs/<id>/set/2.5",...}  (scritto da publishDevDiscovery)
// Serve quando si cambia scheda: la nuova ritrova luci, tipi e nomi della vecchia.
static void restoreFromDiscovery(const char* topic, const byte* payload, unsigned int length) {
  if (length == 0 || length > 1000) return;                 // vuoto = entita' tolta
  char pfx[48];
  snprintf(pfx, sizeof(pfx), "/%s_", cfg_id);
  if (!strstr(topic, pfx)) return;                          // non e' di questo id
  static char js[1024];
  memcpy(js, payload, length);
  js[length] = 0;

  char key[64];
  snprintf(key, sizeof(key), "\"cmd_t\":\"scs/%s/", cfg_id);
  const char* c = strstr(js, key);
  if (!c) return;
  c = strchr(c + strlen(key), '/');                         // .../set/A.PL o .../cover/A.PL
  unsigned A, PL;
  if (!c || sscanf(c + 1, "%u.%u", &A, &PL) != 2 || A > 15 || PL > 15) return;

  const uint8_t type = strstr(topic, "homeassistant/cover/") ? DEV_TAPPARELLA
                     : strstr(js, "\"bri_cmd_t\"") ? DEV_DIMMER : DEV_LUCE;
  char name[DEV_NAME_LEN + 8] = "";
  const char* n = strstr(js, "\"name\":\"");                // il primo "name" e' quello dell'entita'
  if (n) {
    n += 8;
    size_t k = 0;
    while (n[k] && n[k] != '"' && k < sizeof(name) - 1) { name[k] = n[k]; k++; }
    name[k] = 0;
  }
  if (g_restoreSeen < 255) g_restoreSeen++;
  const int r = devImport((uint8_t)A, (uint8_t)PL, type, name);
  if (r == DEV_IMP_ADDED)   { if (g_restoreAdded < 255) g_restoreAdded++; }
  if (r == DEV_IMP_UPDATED) { if (g_restoreUpdated < 255) g_restoreUpdated++; }
  if (r != DEV_IMP_NONE)
    Serial.printf("[MQTT] dal broker: %u.%u %s (%s)\n", A, PL, name, devTypeName(type));
}

static void mqttCallback(char* topic, byte* payload, unsigned int length) {
  if (!strncmp(topic, "homeassistant/", 14)) {
    if (g_restoreState == 1) restoreFromDiscovery(topic, payload, length);
    return;
  }
  char msg[64];
  unsigned int n = length < sizeof(msg) - 1 ? length : sizeof(msg) - 1;
  memcpy(msg, payload, n);
  msg[n] = 0;

  // argomento dopo l'ultima '/'
  const char* arg = strrchr(topic, '/');
  if (!arg) return;
  arg++;

  if (strstr(topic, "/raw/set")) {
    uint8_t f[11];
    int len = parseHexBytes(msg, f, sizeof(f));
    if (len >= 7) enqueueRaw(f, (uint8_t)len, 1);                  // 1 invio: attenzione ai toggle!
  } else if (strstr(topic, "/thr")) {
    // scs/<id>/thr/set  ->  soglia comparatore 0..100 (%)
#if SCS_THR_ENABLED && (PIN_SCS_THR >= 0)
    int p = atoi(msg);
    if (p < 0) p = 0;
    if (p > 100) p = 100;
    thrApply((uint8_t)p);
    char t[64];
    snprintf(t, sizeof(t), "scs/%s/thr", cfg_id);
    pub(t, msg, true);
    Serial.printf("[THR] soglia = %u%%\n", thrPct);
#endif
  } else if (strstr(topic, "/cover/")) {
    // scs/<id>/cover/<A>.<PL>  ->  OPEN | CLOSE | STOP (tapparelle)
    uint8_t A, PL;
    if (!parseAddrStr(arg, A, PL)) return;
    if (!strcasecmp(msg, "OPEN"))       enqueueAction(A, PL, 4, 0);
    else if (!strcasecmp(msg, "CLOSE")) enqueueAction(A, PL, 5, 0);
    else if (!strcasecmp(msg, "STOP"))  enqueueAction(A, PL, 6, 0);
  } else if (strstr(topic, "/set/")) {
    // scs/<id>/set/<A>.<PL>
    uint8_t A, PL;
    if (!parseAddrStr(arg, A, PL)) return;
    if (!strcasecmp(msg, "ON"))          enqueueAction(A, PL, 0, 0);
    else if (!strcasecmp(msg, "OFF"))    enqueueAction(A, PL, 1, 0);
    else if (!strcasecmp(msg, "TOGGLE")) enqueueAction(A, PL, 2, 0);
  } else if (strstr(topic, "/dim/")) {
    uint8_t A, PL;
    if (!parseAddrStr(arg, A, PL)) return;
    int bri = atoi(msg);
    if (bri <= 0) { enqueueAction(A, PL, 1, 0); return; }          // 0 -> OFF
    if (bri > 255) bri = 255;
    int pct = (bri * 100 + 127) / 255;
    if (pct < 10) pct = 10;
    if (pct > 100) pct = 100;
    enqueueAction(A, PL, 3, (uint8_t)pct);
  }
}

// ---------------- esecuzione comandi (nel loop, niente task) -----------------
static void executePending() {
  if (cmdCount == 0) return;
  CmdReq r = cmdQueue[cmdHead];
  cmdHead = (uint8_t)((cmdHead + 1) % CMD_QUEUE_LEN);
  cmdCount--;

  char t[48], p[64], b[80];

  if (r.kind == 1) {                                   // trama grezza
    if (r.len == 7 && r.frame[0] == 0xA8 && r.frame[3] == 0x12) {
      if ((r.frame[1] >> 4) <= 0x0A) markCmd(r.frame[1]);
      else { uint32_t n = millis(); g_groupMs = n ? n : 1; }
    }
    bool ok = scs.send(r.frame, r.len, r.level ? r.level : 1, SCS_ACK_TIMEOUT_MS);
    if (scs.lastAttempts() > 0) busNoteSend(scs.lastSendEchoed());
    snprintf(p, sizeof(p), "RAW ok=%d invii=%d", ok ? 1 : 0, scs.lastAttempts());
    snprintf(t, sizeof(t), "scs/%s/event/cmd", cfg_id);
    pub(t, p, false);
    Serial.printf("[CMD] %s\n", p);
    snprintf(b, sizeof(b), "CMD %s\n", p);
    bleSend(b);
    return;
  }

  uint8_t stato = 0x00;
  switch (r.act) {
    case 0: stato = 0x00; break;                                  // ON
    case 1: stato = 0x01; break;                                  // OFF
    case 2: {                                                     // TOGGLE
      uint8_t known = g_stateKnown[idxOf(r.A, r.PL)];
      stato = (known == 2) ? 0x01 : 0x00;                         // sconosciuto -> ON
    } break;
    case 3: stato = ScsBus::levelToCode(r.level); break;          // DIM
    case 4: stato = 0x08; break;                                  // tapparella SU
    case 5: stato = 0x09; break;                                  // tapparella GIU'
    case 6: stato = 0x0A; break;                                  // tapparella STOP
  }
  uint8_t f[7];
  markCmd(idxOf(r.A, r.PL));
  if (r.act == 4 || r.act == 5) {
    // come la libreria di riferimento: prima STOP, poi (dopo 0,5 s) la direzione,
    // cosi' il motore non inverte il verso di colpo
    ScsBus::buildActuator(r.A, r.PL, 0x0A, f);
    scs.send(f, 7, SCS_TX_REPEATS, SCS_ACK_TIMEOUT_MS);
    delay(500);
  }
  ScsBus::buildActuator(r.A, r.PL, stato, f);
  markCmd(idxOf(r.A, r.PL));
  bool ok = scs.send(f, 7, SCS_TX_REPEATS, SCS_ACK_TIMEOUT_MS);
  if (scs.lastAttempts() > 0) busNoteSend(scs.lastSendEchoed());
  markCmd(idxOf(r.A, r.PL));                            // la finestra parte dalla fine dei tentativi

  const char* an = ACT_NAMES[r.act < 7 ? r.act : 0];
  snprintf(p, sizeof(p), "A=%u PL=%u %s ok=%d invii=%d",
           (unsigned)r.A, (unsigned)r.PL, an, ok ? 1 : 0, scs.lastAttempts());
  snprintf(t, sizeof(t), "scs/%s/event/cmd", cfg_id);
  pub(t, p, false);
  Serial.printf("[CMD] %s\n", p);

  // al telefono: ok=1 -> riscontro ricevuto; ok=0 -> inviato senza riscontro
  // (la luce puo' essersi accesa lo stesso: fa fede la riga STATO che segue)
  const char* nm = devNameOf(r.A, r.PL);
  snprintf(b, sizeof(b), "CMD %u.%u%s%s %s %s (invii %d)\n",
           (unsigned)r.A, (unsigned)r.PL, nm ? " " : "", nm ? nm : "",
           an, ok ? "ok" : "senza riscontro", scs.lastAttempts());
  bleSend(b);
}

// un dispositivo e' stato imparato ora o ha cambiato tipo: avvisa e crea le entita'
static void onLearned(int idx, int what) {
  const DevEntry* d = devAt((uint8_t)idx);
  if (!d) return;
  char b[80];
  snprintf(b, sizeof(b), "%s %u.%u %s (%s)", what == DEV_OBS_NEW ? "IMPARATO" : "TIPO",
           (unsigned)d->A, (unsigned)d->PL, d->name, devTypeName(d->type));
  Serial.printf("[DEV] %s\n", b);
  monPush(String("[DEV] ") + b);
  strlcat(b, "\n", sizeof(b));
  bleSend(b);
  publishDevDiscovery(*d);
}

static const char* pressName(uint8_t stato) {
  if (stato == 0x00)               return "on";
  if (stato == 0x01)               return "off";
  if ((stato & 0x0F) == 0x0D)      return "dim";
  if (stato == 0x08)               return "up";
  if (stato == 0x09)               return "down";
  if (stato == 0x0A)               return "stop";
  return nullptr;
}

// Una pressione di pulsante: evento per Home Assistant e Bluetooth, doppio click.
// local = pulsante integrato nell'attuatore: sul bus si vede solo il nuovo stato.
static void emitPress(uint8_t A, uint8_t PL, uint8_t stato, bool local) {
  const uint8_t i = idxOf(A, PL);
  const char* ev = pressName(stato);
  if (!ev) return;

  const uint32_t now = millis();
  const uint32_t dt  = now - g_btnMs[i];
  const bool seenBefore = (g_btnMs[i] != 0);
  if (seenBefore && dt < SCS_BTN_REPEAT_MS && g_btnState[i] == stato) return;   // stessa trama ripetuta
  // tenendo premuto un dimmer arrivano tanti livelli in fila: un solo evento "dim" al secondo,
  // e niente doppio click (non sono "doppie pressioni")
  const bool dimNow  = (stato & 0x0F) == 0x0D;
  const bool dimPrev = (g_btnState[i] & 0x0F) == 0x0D;
  if (dimNow && dimPrev && seenBefore && dt < 1000) { g_btnState[i] = stato; return; }
  const bool dbl = seenBefore && dt < SCS_BTN_DOUBLE_MS && !dimNow && !dimPrev;
  g_btnMs[i] = now ? now : 1;
  g_btnState[i] = stato;

  if (devFind(A, PL) < 0) return;        // eventi solo per i dispositivi in elenco
  publishButton(A, PL, ev);
  if (dbl) publishButton(A, PL, "double");
  const char* nm = devNameOf(A, PL);
  if (serialMon)
    Serial.printf("[EVENTO] %u.%u %s: %s%s%s\n", (unsigned)A, (unsigned)PL, nm ? nm : "",
                  ev, dbl ? " + double" : "", local ? " (tasto locale)" : "");
  char b[72];
  snprintf(b, sizeof(b), "PULSANTE %u.%u %s %s%s%s\n", (unsigned)A, (unsigned)PL, nm ? nm : "",
           ev, dbl ? " (doppio)" : "", local ? " (locale)" : "");
  bleSend(b);
}

// trama di comando di un pulsante a muro (A8 <addr> <mitt> 12 <stato>):
// apprendimento dell'indirizzo + evento
static void handleButton(uint8_t A, uint8_t PL, uint8_t stato, String& line) {
  const char* ev = pressName(stato);
  line += " [PULSANTE A=" + String(A) + " PL=" + String(PL) + " " + String(ev ? ev : "?") + "]";
  markCmd(idxOf(A, PL));                 // lo stato che segue e' la risposta, non un tasto locale

  int di;
  int r = devObserve(A, PL, stato, 1, &di);
  if (r != DEV_OBS_NONE) onLearned(di, r);
  emitPress(A, PL, stato, false);
}

// ---------------------------- gestione eventi --------------------------------
static void handleFrame(const uint8_t* f, uint8_t len) {
  char hex[48];
  frameToHex(f, len, hex, sizeof(hex));
  seenAdd(f, len);

  uint8_t addr, state, bellAddr;
  int deciC;

  String line = "FRAME ";
  line += hex;

  if (ScsBus::interpretStatus(f, len, addr, state)) {
    uint8_t A = (addr >> 4) & 0x0F, PL = addr & 0x0F;
    uint8_t i = idxOf(A, PL);
    int lvl = ScsBus::codeToLevel(state);
    const bool cover = (state == 0x08 || state == 0x09 || state == 0x0A);
    if (state == 0x00)            { g_stateKnown[i] = 2; g_level[i] = 100; line += " [STATO A=" + String(A) + " PL=" + String(PL) + " ON]"; }
    else if (state == 0x01)       { g_stateKnown[i] = 1; g_level[i] = 0;   line += " [STATO A=" + String(A) + " PL=" + String(PL) + " OFF]"; }
    else if (lvl >= 10)           { g_stateKnown[i] = 2; g_level[i] = (uint8_t)lvl; line += " [STATO A=" + String(A) + " PL=" + String(PL) + " DIM " + String(lvl) + "%]"; }
    else if (cover)               { g_cover[i] = (state == 0x08) ? 1 : (state == 0x09) ? 2 : 3;
                                    line += " [STATO A=" + String(A) + " PL=" + String(PL) + " TAPPARELLA " + String(stateText(A, PL, DEV_TAPPARELLA)) + "]"; }
    else                          { line += " [STATO A=" + String(A) + " PL=" + String(PL) + " code=0x" + String(state, HEX) + "]"; }
    int di;
    int r = devObserve(A, PL, state, 2, &di);   // l'attuatore ha risposto: indirizzo confermato
    if (r != DEV_OBS_NONE) onLearned(di, r);

    // Tasto LOCALE: molti attuatori da incasso hanno il pulsante integrato e, quando lo premi,
    // sul bus mandano solo il nuovo stato (nessuna trama di comando). Se lo stato cambia senza
    // un comando recente (pulsante a muro, ESP32, gruppo/generale) e' una pressione locale.
    // Tapparelle: solo su/giu' (lo "stop" arriva anche da solo a fine corsa).
    {
      const uint32_t now = millis();
      const bool recentCmd   = g_cmdMs[i] && (now - g_cmdMs[i]) < SCS_LOCAL_WINDOW_MS;
      const bool recentGroup = g_groupMs && (now - g_groupMs) < SCS_GROUP_WINDOW_MS;
      if (recentGroup) g_groupMs = now ? now : 1;    // cascata di risposte: la finestra si allunga
      if (g_lastStat[i] != state && !recentCmd && !recentGroup && state != 0x0A) {
        line += " [TASTO LOCALE]";
        emitPress(A, PL, state, true);
      }
      g_lastStat[i] = state;
    }
    publishState(A, PL);
    publishCover(A, PL);
    if (state == 0x00 || state == 0x01 || lvl >= 10 || cover) {
      const char* nm = devNameOf(A, PL);
      char b[64];
      if (lvl >= 10)  snprintf(b, sizeof(b), "STATO %u.%u%s%s DIM %d%%\n", (unsigned)A, (unsigned)PL, nm ? " " : "", nm ? nm : "", lvl);
      else if (cover) snprintf(b, sizeof(b), "STATO %u.%u%s%s %s\n", (unsigned)A, (unsigned)PL, nm ? " " : "", nm ? nm : "", stateText(A, PL, DEV_TAPPARELLA));
      else            snprintf(b, sizeof(b), "STATO %u.%u%s%s %s\n", (unsigned)A, (unsigned)PL, nm ? " " : "", nm ? nm : "", state == 0x00 ? "ON" : "OFF");
      bleSend(b);
    }
  } else if (ScsBus::interpretCommand(f, len, addr, state)) {
    handleButton((addr >> 4) & 0x0F, addr & 0x0F, state, line);
  } else if (len == 7 && f[0] == 0xA8 && f[3] == 0x12 && (f[1] >> 4) > 0x0A) {
    // comando di gruppo / ambiente / generale: gli stati che seguono non sono tasti locali
    uint32_t n = millis();
    g_groupMs = n ? n : 1;
    line += " [GRUPPO/GENERALE]";
  } else if (ScsBus::interpretTemp(f, len, addr, deciC)) {
    uint8_t A = (addr >> 4) & 0x0F, PL = addr & 0x0F;
    char t[48], p[32];
    snprintf(p, sizeof(p), "A=%u %d.%dC", (unsigned)A, deciC / 10, abs(deciC % 10));
    snprintf(t, sizeof(t), "scs/%s/event/temperatura", cfg_id);
    pub(t, p, false);
    line += " [TEMP " + String(p) + "]";
  } else if (ScsBus::interpretBell(f, len, bellAddr)) {
    uint8_t A = (bellAddr >> 4) & 0x0F, PL = bellAddr & 0x0F;
    char t[48], p[32];
    snprintf(p, sizeof(p), "A=%u PL=%u", (unsigned)A, (unsigned)PL);
    snprintf(t, sizeof(t), "scs/%s/event/campanello", cfg_id);
    pub(t, p, false);
    line += " [CAMPANELLO " + String(p) + "]";
  }

  monPush(line);
  if (serialMon) Serial.println(line);

#if MQTT_PUBLISH_FRAMES
  {
    char t[48];
    snprintf(t, sizeof(t), "scs/%s/frame", cfg_id);
    pub(t, hex, false);
  }
#endif
}

// autotest della trasmissione: trama con checksum sbagliato (gli attuatori la ignorano),
// la scheda deve sentirla. Usato da `bustest` e, se la trasmissione risulta guasta,
// ogni 5 minuti per accorgersi da sola che e' stata riparata.
static bool busTxSelfTest() {
  static const uint8_t f[7] = { 0xA8, 0x99, 0x00, 0x12, 0x00, 0x00, 0xA3 };
  scs.send(f, 7, 1, SCS_ACK_TIMEOUT_MS);
  const bool ok = scs.lastSendEchoed();
  if (scs.lastAttempts() > 0) busNoteSend(ok);
  return ok;
}

static void busService() {
  const uint32_t now = millis();
#if SCS_THR_ENABLED && (PIN_SCS_THR >= 0)
  // ogni minuto (ogni 10 s se qualcosa non va), solo a bus fermo da 2 s e senza comandi in coda
  const uint32_t every = (g_busRxFails > 0) ? 10000UL : 60000UL;
  if (now > 15000 && (now - g_busLastCheck) > every && cmdCount == 0 && (now - scs.lastRxMs()) > 2000) {
    g_busLastCheck = now;
    g_busRxLast = busRxCheck();
    if (g_busRxLast == 0) g_busRxFails = 0;
    else if (g_busRxFails < 250) g_busRxFails++;
    busSetHealth();
  }
#endif
  if (g_busHealth == BUS_TX_FAULT && (now - g_busLastTxTest) > 300000UL && cmdCount == 0) {
    g_busLastTxTest = now;
    busTxSelfTest();
  }
}

static void scsService() {
  uint8_t f[12];
  uint8_t n;
  while (scs.pollFrame(f, n)) handleFrame(f, n);
  if (scs.tapOn()) {                              // `mon raw`: byte grezzi, anche quelli scartati
    uint8_t tb[48];
    uint8_t tn = scs.takeTap(tb, sizeof(tb));
    if (tn) {
      char hx[48 * 3 + 1];
      size_t k = 0;
      for (uint8_t i = 0; i < tn; i++) k += snprintf(hx + k, sizeof(hx) - k, "%02X ", tb[i]);
      Serial.printf("RAW (%u) %s\n", (unsigned)tn, hx);
    }
  }
}

// ------------------------- elenco dispositivi --------------------------------
static void printDeviceList() {
  Serial.printf("[DEV] %u dispositivi (%u imparati), apprendimento %s\n", (unsigned)devCount(),
                (unsigned)devLearnedCount(), devLearning() ? "attivo" : "fermo");
  for (uint8_t k = 0; k < devCount(); k++) {
    const DevEntry* d = devAt(k);
    const uint8_t i = idxOf(d->A, d->PL);
    char st[16];
    if (d->type == DEV_DIMMER && g_stateKnown[i] == 2) snprintf(st, sizeof(st), "ON %u%%", (unsigned)g_level[i]);
    else strlcpy(st, stateText(d->A, d->PL, d->type), sizeof(st));
    Serial.printf("  %2u.%-2u  %-10s %-7s %s%s\n", (unsigned)d->A, (unsigned)d->PL, devTypeName(d->type),
                  st, d->name, d->learned ? "" : "  (config.h)");
  }
  if (devCount() == 0) Serial.println(F("  (vuoto: con il bus collegato premi i pulsanti a muro uno alla volta)"));
}

// name / type / forget su un indirizzo: stessa logica per seriale, Bluetooth e web
static bool devEditCmd(const char* cmd, const char* addrStr, char* rest, char* msg, size_t msgSize) {
  uint8_t A, PL;
  if (!addrStr || !parseAddrStr(addrStr, A, PL)) { snprintf(msg, msgSize, "ERR indirizzo A.PL non valido (es. 2.5)"); return false; }
  int i = devFind(A, PL);
  if (i < 0) { snprintf(msg, msgSize, "ERR %u.%u non e' in elenco ('list')", (unsigned)A, (unsigned)PL); return false; }
  if (!devAt(i)->learned) { snprintf(msg, msgSize, "ERR %u.%u e' scritto in config.h: si cambia li'", (unsigned)A, (unsigned)PL); return false; }
  if (!strcasecmp(cmd, "forget")) {
    removeDevDiscovery(A, PL);
    devForget(i);
    snprintf(msg, msgSize, "OK %u.%u dimenticato (torna alla prossima pressione)", (unsigned)A, (unsigned)PL);
    return true;
  }
  char arg[40] = "";
  if (rest) {
    while (*rest == ' ' || *rest == '\t') rest++;
    strlcpy(arg, rest, sizeof(arg));
    size_t n = strlen(arg);
    while (n > 0 && (arg[n - 1] == ' ' || arg[n - 1] == '\t' || arg[n - 1] == '\r')) arg[--n] = 0;
  }
  if (!arg[0]) { snprintf(msg, msgSize, "ERR uso: %s <A.PL> %s", cmd, !strcasecmp(cmd, "name") ? "<nome>" : "luce|dimmer|tapparella"); return false; }
  if (!strcasecmp(cmd, "name")) {
    if (!devRename(i, arg)) { snprintf(msg, msgSize, "ERR nome non valido o gia' usato da un altro dispositivo"); return false; }
  } else {
    int t = devParseType(arg);
    if (t < 0) { snprintf(msg, msgSize, "ERR tipo: luce | dimmer | tapparella"); return false; }
    devSetType(i, (uint8_t)t);
  }
  const DevEntry* d = devAt(i);
  publishDevDiscovery(*d);
  snprintf(msg, msgSize, "OK %u.%u %s (%s)", (unsigned)A, (unsigned)PL, d->name, devTypeName(d->type));
  return true;
}

// "aa:bb:cc:dd:ee:ff" (anche con '-') -> 6 byte
static bool parseMac(const char* s, uint8_t* m) {
  unsigned v[6];
  if (!s || (sscanf(s, "%x:%x:%x:%x:%x:%x", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5]) != 6 &&
             sscanf(s, "%x-%x-%x-%x-%x-%x", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5]) != 6)) return false;
  for (int k = 0; k < 6; k++) { if (v[k] > 255) return false; m[k] = (uint8_t)v[k]; }
  return true;
}

// identita' del bridge Hue: MAC salvato con 'hue mac' oppure quello della scheda
static void hueApplyIdentity() {
#if HUE_ENABLED
  uint8_t m[6];
  hueSetIdentity(cfg_hueMac[0] && parseMac(cfg_hueMac, m) ? m : nullptr);
#endif
}

// motivo dell'ultimo riavvio, per capire se la scheda si riavvia da sola
const char* resetReasonText() {         // usata anche dalla pagina /hue
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON:  return "accensione";
    case ESP_RST_EXT:      return "pin di reset";
    case ESP_RST_SW:       return "da software (reboot/aggiornamento)";
    case ESP_RST_PANIC:    return "CRASH (eccezione)";
    case ESP_RST_INT_WDT:  return "CRASH (watchdog interrupt)";
    case ESP_RST_TASK_WDT: return "CRASH (watchdog task)";
    case ESP_RST_WDT:      return "CRASH (altro watchdog)";
    case ESP_RST_BROWNOUT: return "TENSIONE BASSA (brownout)";
    case ESP_RST_DEEPSLEEP: return "risveglio";
#if ESP_IDF_VERSION >= ESP_IDF_VERSION_VAL(5, 1, 0)
    case ESP_RST_USB:      return "USB (reset dal PC)";
    case ESP_RST_JTAG:     return "JTAG";
#endif
    default:               return "sconosciuto";
  }
}

// --------------------------------- CLI ---------------------------------------
static void saveCfg();

static void printHelp() {
  Serial.println(F("---- SCS-ESP32 ------------------------------------------"));
  Serial.println(F("  list                                  dispositivi (imparati + config.h) e stato"));
  Serial.println(F("  name <A.PL> <nome>                    rinomina un dispositivo imparato"));
  Serial.println(F("  type <A.PL> luce|dimmer|tapparella    cambia tipo (Home Assistant si aggiorna)"));
  Serial.println(F("  forget <A.PL> | forget all            dimentica dispositivi imparati"));
  Serial.println(F("  learn [on|off]                        apprendimento automatico dal bus"));
  Serial.println(F("  send <A> <PL> on|off|toggle|dim [n]|su|giu|stop   comando"));
  Serial.println(F("  raw <HEX...>                          trama grezza (1 invio)"));
  Serial.println(F("  mon on|off|raw                        mostra trame sul monitor (raw: anche i byte grezzi)"));
  Serial.println(F("  frames [clear]                        trame diverse viste sul bus (con conteggio)"));
  Serial.println(F("  pins <rx> <tx>                        cambia pin UART SCS (prove)"));
  Serial.println(F("  thr [<0..100> | auto [m] | pin <gpio>] soglia comparatore (PWM); auto = taratura"));
  Serial.println(F("  readpins                              livelli dei pin candidati (diagnostica)"));
  Serial.println(F("  bus                                   misura livelli bus (ADC)"));
  Serial.println(F("  stat                                  contatori e diagnosi"));
  Serial.println(F("  wifi scan                             reti WiFi visibili (solo 2,4 GHz)"));
  Serial.println(F("  wifi <rete> [password]                WiFi: salva e si collega (\"rete con spazi\")"));
  Serial.println(F("  wifipass <password>                   solo la password WiFi (anche con spazi)"));
  Serial.println(F("  mqtt <host> [porta] [utente] [pass]   broker MQTT: salva e si collega"));
  Serial.println(F("  mqttpass <password>                   solo la password MQTT"));
  Serial.println(F("  hue                                   Alexa: stato del bridge Hue e luci esposte"));
  Serial.println(F("  hue mac <aa:bb:..> | auto             Alexa: identita' del bridge (MAC di una scheda sostituita)"));
  Serial.println(F("  ble [on|off]                          Bluetooth (spento = WiFi piu' veloce e stabile)"));
  Serial.println(F("  bustest                               controlla subito ricezione e trasmissione col bus"));
  Serial.println(F("  id <nome>                             identificativo MQTT"));
  Serial.println(F("  save | reboot                         salva / riavvia"));
  Serial.println(F("---------------------------------------------------------"));
}

static void cmdBusMeasure() {
#if SCS_ADC_ENABLED && (PIN_ADC_BUS >= 0)
  pinMode(PIN_ADC_BUS, INPUT);
  analogSetPinAttenuation(PIN_ADC_BUS, ADC_11db);
  uint32_t t0 = millis(), mn = 99999, mx = 0;
  Serial.println(F("[BUS] misuro per 2 s... (premi un pulsante durante la misura)"));
  while (millis() - t0 < 2000) {
    uint32_t mv = analogReadMilliVolts(PIN_ADC_BUS);
    if (mv < mn) mn = mv;
    if (mv > mx) mx = mv;
    delay(1);
  }
  float vmin = mn * 21.0f / 1000.0f, vmax = mx * 21.0f / 1000.0f;
  Serial.printf("[BUS] ADC %u..%u mV -> bus stimato %.1f..%.1f V (partitore x21)\n",
                (unsigned)mn, (unsigned)mx, (double)vmin, (double)vmax);
  Serial.println(F("[BUS] riposo = valore massimo; bit '0' = minimo."));
#else
  Serial.println(F("[BUS] ADC disabilitato in config.h"));
#endif
}

static void wifiScan();
static void wifiApply();
static void mqttApply();
#if HUE_ENABLED
static uint8_t hueListCb(HueLight* out, uint8_t max);
#endif

// argomento successivo, con virgolette opzionali ("rete di casa"); avanza il puntatore
static char* nextArg(char*& p) {
  while (*p == ' ' || *p == '\t') p++;
  if (!*p) return nullptr;
  char* start;
  if (*p == '"') {
    start = ++p;
    while (*p && *p != '"') p++;
  } else {
    start = p;
    while (*p && *p != ' ' && *p != '\t') p++;
  }
  if (*p) *p++ = 0;
  return start;
}

// resto della riga senza spazi all'inizio e alla fine (password con spazi in mezzo)
static char* trimArg(char* p) {
  if (!p) return nullptr;
  while (*p == ' ' || *p == '\t') p++;
  size_t n = strlen(p);
  while (n > 0 && (p[n - 1] == ' ' || p[n - 1] == '\t')) p[--n] = 0;
  return p;
}

static void cliExec(char* line) {
  char* tok = strtok(line, " \t");
  if (!tok) return;

  if (!strcasecmp(tok, "help")) {
    printHelp();
  } else if (!strcasecmp(tok, "state") || !strcasecmp(tok, "list")) {
    printDeviceList();
  } else if (!strcasecmp(tok, "name") || !strcasecmp(tok, "type") || !strcasecmp(tok, "forget")) {
    char* a    = strtok(nullptr, " \t");
    char* rest = strtok(nullptr, "");                 // nome con spazi / tipo
    const bool isForget = !strcasecmp(tok, "forget");
    if (isForget && a && !strcasecmp(a, "all")) {
      for (uint8_t k = 0; k < devCount(); k++)
        if (devAt(k)->learned) removeDevDiscovery(devAt(k)->A, devAt(k)->PL);
      Serial.printf("[DEV] dimenticati %u dispositivi imparati\n", (unsigned)devForgetAll());
      return;
    }
    char msg[80];
    devEditCmd(tok, a, rest, msg, sizeof(msg));
    Serial.println(msg);
  } else if (!strcasecmp(tok, "learn")) {
    char* v = strtok(nullptr, " \t");
    if (v) devSetLearning(!strcasecmp(v, "on"));
    Serial.printf("[DEV] apprendimento %s, %u dispositivi imparati (max %u)\n",
                  devLearning() ? "ATTIVO" : "fermo", (unsigned)devLearnedCount(), (unsigned)DEV_LEARN_MAX);
  } else if (!strcasecmp(tok, "send")) {
    char* a  = strtok(nullptr, " \t");
    char* pl = strtok(nullptr, " \t");
    char* ac = strtok(nullptr, " \t");
    char* lv = strtok(nullptr, " \t");
    if (!a || !pl || !ac) { Serial.println(F("uso: send <A> <PL> on|off|toggle|dim [n]|su|giu|stop")); return; }
    uint8_t A = (uint8_t)atoi(a), PL = (uint8_t)atoi(pl);
    int act = parseAct(ac);
    if (act < 0) { Serial.println(F("azione sconosciuta")); return; }
    uint8_t l = (act == 3) ? (lv ? (uint8_t)atoi(lv) : 100) : 0;
    enqueueAction(A, PL, (uint8_t)act, l);
    Serial.println(F("[CMD] accodato"));
  } else if (!strcasecmp(tok, "raw")) {
    char hexbuf[128];
    hexbuf[0] = 0;
    char* part;
    while ((part = strtok(nullptr, " \t")) != nullptr) {
      if (strlen(hexbuf) + strlen(part) + 2 < sizeof(hexbuf)) { strcat(hexbuf, part); strcat(hexbuf, " "); }
    }
    uint8_t f[11];
    int n = parseHexBytes(hexbuf, f, sizeof(f));
    if (n < 7) { Serial.println(F("trama non valida (servono almeno 7 byte)")); return; }
    enqueueRaw(f, (uint8_t)n, 1);
    Serial.println(F("[CMD] trama accodata"));
  } else if (!strcasecmp(tok, "mon")) {
    char* v = strtok(nullptr, " \t");
    const bool raw = v && !strcasecmp(v, "raw");
    serialMon = raw || (v && !strcasecmp(v, "on"));
    scs.setTap(raw);
    Serial.printf("[MON] %s\n", raw ? "on + byte grezzi (RAW)" : serialMon ? "on" : "off");
  } else if (!strcasecmp(tok, "frames")) {
    char* v = strtok(nullptr, " \t");
    if (v && !strcasecmp(v, "clear")) { g_seenN = 0; Serial.println(F("[FRAMES] tabella svuotata")); return; }
    Serial.printf("[FRAMES] %u trame diverse (max %u; le piu' vecchie vengono sostituite)\n",
                  (unsigned)g_seenN, (unsigned)SEEN_MAX);
    const uint32_t now = millis();
    for (uint8_t i = 0; i < g_seenN; i++) {
      char hx[48];
      frameToHex(g_seen[i].f, g_seen[i].len, hx, sizeof(hx));
      Serial.printf("  %-32s  x%-5u  %lu s fa\n", hx, (unsigned)g_seen[i].count,
                    (unsigned long)((now - g_seen[i].lastMs) / 1000UL));
    }
  } else if (!strcasecmp(tok, "pins")) {
    char* r = strtok(nullptr, " \t");
    char* t = strtok(nullptr, " \t");
    if (!r || !t) { Serial.println(F("uso: pins <rx> <tx>  (es. pins 23 22)")); return; }
    scs.rebind(atoi(r), atoi(t));
    Serial.printf("[PIN] ora RX=GPIO%d TX=GPIO%d (non salvato)\n", scs.rxPin(), scs.txPin());
  } else if (!strcasecmp(tok, "readpins")) {
    // legge (solo in ingresso) i pin candidati: serve a identificare i contatti
    // dei connettori giocando con un filo verso GND o 3V.
#if CONFIG_IDF_TARGET_ESP32S3
    static const uint8_t cand[] = { 1, 2, 3, 4, 5, 6, 43, 44, 7, 8, 9 };   // D0..D10 della XIAO
#else
    static const uint8_t cand[] = { 32, 33, 13, 12, 25, 26, 36, 39, 34, 35,
                                    14, 27, 16, 17, 5, 18, 19, 23, 22, 21, 2 };
#endif
    Serial.print(F("[PIN] "));
    for (uint8_t i = 0; i < sizeof(cand); i++) {
      Serial.printf("IO%u=%d ", (unsigned)cand[i], digitalRead(cand[i]));
    }
    Serial.println();
  } else if (!strcasecmp(tok, "thr")) {
#if SCS_THR_ENABLED && (PIN_SCS_THR >= 0)
    char* v = strtok(nullptr, " \t");
    if (!v) {
      Serial.printf("[THR] soglia = %u%%  (PWM su GPIO%u)\n", thrPct, thrPin);
      Serial.println(F("[THR] 0 = massima sensibilita' | 100 = soglia massima (~1,65V)"));
      Serial.println(F("[THR] 'thr auto' tara la soglia da solo (bus a riposo); 'thr pin <gpio>' cambia il pin"));
    } else if (!strcasecmp(v, "auto")) {
      char* m = strtok(nullptr, " \t");
      int margin = m ? atoi(m) : THR_AUTO_MARGIN;
      if (margin < 3 || margin > 15) { Serial.println(F("uso: thr auto [3..15]  (punti sotto il riposo, default 4)")); return; }
      thrAuto(margin);
    } else if (!strcasecmp(v, "pin")) {
      char* p = strtok(nullptr, " \t");
      if (!p) { Serial.printf("[THR] pin attuale GPIO%u\n", thrPin); return; }
      int np = atoi(p);
      if (!thrPinValid(np)) {
        Serial.println(F("[THR] pin non utilizzabile: serve un'uscita (" THR_PIN_HELP ")"));
        return;
      }
      if (np == scs.rxPin() || np == scs.txPin()) {
        Serial.println(F("[THR] quel pin e' gia' usato per RX/TX del bus"));
        return;
      }
      thrAttach((uint8_t)np);
      Serial.printf("[THR] PWM ora su GPIO%d: prova con 'thr auto', poi 'save' per ricordarlo\n", np);
    } else {
      int p = atoi(v);
      if (p < 0 || p > 100) { Serial.println(F("uso: thr <0..100>  |  thr pin <gpio>")); return; }
      thrApply((uint8_t)p);
      Serial.printf("[THR] soglia = %u%%\n", thrPct);
    }
#else
    Serial.println(F("[THR] soglia PWM non abilitata in config.h"));
#endif
  } else if (!strcasecmp(tok, "bus")) {
    cmdBusMeasure();
  } else if (!strcasecmp(tok, "stat")) {
    Serial.printf("[STAT] RX=GPIO%d(liv=%d) TX=GPIO%d echo=%u garbage=%u ip=%s mqtt=%s thr=%u%% ble=%s\n",
                  scs.rxPin(), digitalRead(scs.rxPin()), scs.txPin(),
                  (unsigned)scs.echoCount(), (unsigned)scs.garbageCount(),
                  WiFi.localIP().toString().c_str(), mqtt.connected() ? "ok" : "ko",
                  (unsigned)thrPct, bleConnected() ? "collegato" : "-");
    Serial.printf("[STAT] wifi \"%s\" (password %s): %s, %d dBm | mqtt %s:%u utente \"%s\" (password %s)\n",
                  cfg_ssid, cfg_pass[0] ? "impostata" : "vuota",
                  WiFi.status() == WL_CONNECTED ? "collegato" : "non collegato", (int)WiFi.RSSI(),
                  cfg_mqttHost, (unsigned)cfg_mqttPort, cfg_mqttUser, cfg_mqttPass[0] ? "impostata" : "vuota");
    Serial.printf("[STAT] bus: %s\n", busHealthText(g_busHealth));
    Serial.printf("[STAT] acceso da %lu min, ultimo riavvio: %s, memoria libera %u byte (minimo %u)\n",
                  (unsigned long)(millis() / 60000UL), resetReasonText(),
                  (unsigned)ESP.getFreeHeap(), (unsigned)ESP.getMinFreeHeap());
  } else if (!strcasecmp(tok, "wifi")) {
    char* rest = strtok(nullptr, "");
    char* s = rest ? nextArg(rest) : nullptr;
    if (!s) { Serial.println(F("uso: wifi scan  |  wifi <rete> [password]  (rete con spazi: tra virgolette)")); return; }
    if (!strcasecmp(s, "scan")) { wifiScan(); return; }
    char* pw = rest ? nextArg(rest) : nullptr;
    strlcpy(cfg_ssid, s, sizeof(cfg_ssid));
    if (pw) strlcpy(cfg_pass, pw, sizeof(cfg_pass));
    wifiApply();
  } else if (!strcasecmp(tok, "bustest")) {
#if SCS_THR_ENABLED && (PIN_SCS_THR >= 0)
    g_busRxLast = busRxCheck();
    g_busRxFails = g_busRxLast ? 2 : 0;                  // esito immediato, senza attendere conferma
    Serial.printf("[BUS] ricezione: %s\n", g_busRxLast == 0 ? "ok"
                  : g_busRxLast == 1 ? "NON risponde (fili 3V3, GND, THR o RX?)" : "bus senza tensione (J1?)");
#endif
    const bool tx = busTxSelfTest();
    g_busTxFails = tx ? 0 : 2;
    Serial.printf("[BUS] trasmissione: %s\n", tx ? "ok (la scheda sente la propria trama)"
                  : "NESSUNA eco (filo TX? oppure la ricezione non funziona)");
    busSetHealth();
    Serial.printf("[BUS] stato: %s\n", busHealthText(g_busHealth));
  } else if (!strcasecmp(tok, "ble")) {
#if BLE_ENABLED
    char* v = strtok(nullptr, " \t");
    if (!v) {
      Serial.printf("[BLE] %s | WiFi %s risparmio energetico. 'ble on' / 'ble off' (si riavvia)\n",
                    g_bleOn ? "acceso" : "spento", g_bleOn ? "con" : "senza");
      return;
    }
    const bool on = !strcasecmp(v, "on");
    if (!on && strcasecmp(v, "off")) { Serial.println(F("uso: ble on|off")); return; }
    prefs.begin("scs", false);
    prefs.putBool("ble", on);
    prefs.end();
    Serial.printf("[BLE] %s salvato: riavvio...\n", on ? "on" : "off");
    delay(300);
    ESP.restart();
#else
    Serial.println(F("[BLE] non compilato (BLE_ENABLED 0 in config.h)"));
#endif
  } else if (!strcasecmp(tok, "hue") || !strcasecmp(tok, "alexa")) {
#if HUE_ENABLED
    char* sub = strtok(nullptr, " \t");
    if (sub && !strcasecmp(sub, "mac")) {
      // con il MAC della scheda sostituita Alexa ritrova lo stesso bridge e le stesse luci
      char* v = strtok(nullptr, " \t");
      if (v) {
        uint8_t m[6];
        if (!strcasecmp(v, "auto")) cfg_hueMac[0] = 0;
        else if (parseMac(v, m))
          snprintf(cfg_hueMac, sizeof(cfg_hueMac), "%02x:%02x:%02x:%02x:%02x:%02x", m[0], m[1], m[2], m[3], m[4], m[5]);
        else { Serial.println(F("uso: hue mac <aa:bb:cc:dd:ee:ff> | hue mac auto")); return; }
        saveCfg();
        hueApplyIdentity();
      }
      Serial.printf("[HUE] identita' del bridge: %s\n", cfg_hueMac[0] ? cfg_hueMac : "MAC della scheda (auto)");
      return;
    }
    Serial.printf("[HUE] bridge per Alexa: %s | IP %s | ricerche Alexa con risposta: %u | richieste: %u\n",
                  hueActive() ? "attivo" : "spento (serve il WiFi)", WiFi.localIP().toString().c_str(),
                  (unsigned)hueSearches(), (unsigned)hueRequests());
    static HueLight hl[80];
    const uint8_t n = hueListCb(hl, 80);
    Serial.printf("[HUE] %u luci esposte (le tapparelle no):\n", (unsigned)n);
    for (uint8_t k = 0; k < n; k++)
      Serial.printf("  id %3u  %2u.%-2u  %-24s %s\n", (unsigned)hueIdOf(hl[k].A, hl[k].PL), (unsigned)hl[k].A,
                    (unsigned)hl[k].PL, hl[k].name, hl[k].dimmable ? "dimmer" : "");
    Serial.println(F("[HUE] di' \"Alexa, rileva i dispositivi\" (Echo nella stessa rete WiFi)"));
    Serial.println(F("[HUE] registro (anche su http://<ip>/hue):"));
    {
      String lg;
      hueLogDump(lg);
      Serial.print(lg);
    }
#else
    Serial.println(F("[HUE] disattivato in config.h (HUE_ENABLED 0)"));
#endif
  } else if (!strcasecmp(tok, "wifipass")) {
    char* pw = trimArg(strtok(nullptr, ""));             // tutta la riga: anche con spazi
    if (!pw || !*pw) { Serial.println(F("uso: wifipass <password della rete WiFi>")); return; }
    strlcpy(cfg_pass, pw, sizeof(cfg_pass));
    wifiApply();
  } else if (!strcasecmp(tok, "mqtt")) {
    char* rest = strtok(nullptr, "");
    char* h = rest ? nextArg(rest) : nullptr;
    char* p = rest ? nextArg(rest) : nullptr;
    char* u = rest ? nextArg(rest) : nullptr;
    char* w = rest ? nextArg(rest) : nullptr;
    if (!h) { Serial.println(F("uso: mqtt <host> [porta] [utente] [password]")); return; }
    strlcpy(cfg_mqttHost, h, sizeof(cfg_mqttHost));
    if (p) cfg_mqttPort = (uint16_t)atoi(p);
    if (u) strlcpy(cfg_mqttUser, u, sizeof(cfg_mqttUser));
    if (w) strlcpy(cfg_mqttPass, w, sizeof(cfg_mqttPass));
    mqttApply();
  } else if (!strcasecmp(tok, "mqttpass")) {
    char* pw = trimArg(strtok(nullptr, ""));
    if (!pw || !*pw) { Serial.println(F("uso: mqttpass <password dell'utente MQTT>")); return; }
    strlcpy(cfg_mqttPass, pw, sizeof(cfg_mqttPass));
    mqttApply();
  } else if (!strcasecmp(tok, "id")) {
    char* v = strtok(nullptr, " \t");
    if (!v) { Serial.println(F("uso: id <nome>")); return; }
    strlcpy(cfg_id, v, sizeof(cfg_id));
    saveCfg();
    Serial.println(F("[CFG] id salvato: 'reboot' per applicarlo"));
  } else if (!strcasecmp(tok, "save")) {
    saveCfg();
  } else if (!strcasecmp(tok, "reboot")) {
    Serial.println(F("[SYS] riavvio..."));
    delay(200);
    ESP.restart();
  } else {
    Serial.println(F("comando sconosciuto: help"));
  }
}

static void cliPoll() {
  static char buf[160];
  static size_t pos = 0;
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      buf[pos] = 0;
      if (pos > 0) cliExec(buf);
      pos = 0;
    } else if (pos < sizeof(buf) - 1) {
      buf[pos++] = c;
    }
  }
}

// ------------------------- COMANDI DA BLUETOOTH ------------------------------
// Righe di testo dal telefono (una per comando). Comandi luce/tapparella, stato
// e nomi; la configurazione (wifi/mqtt/pins/raw/save...) resta sulla seriale USB.
//   on|accendi <dest>   off|spegni <dest>   toggle <dest>   dim <dest> <10..100>
//   su|giu|stop <dest>  list|stato   help   name <A.PL> <nome>   type <A.PL> <tipo>
//   send <A> <PL> on|off|toggle|dim [n]|su|giu|stop   (come da seriale)
// <dest> = indirizzo "A.PL" (es. 1.2) oppure il nome del dispositivo (es. Cucina).
static bool bleFindDest(const char* s, uint8_t& A, uint8_t& PL) {
  if (!s || !*s) return false;
  if (parseAddrStr(s, A, PL)) return true;
  int i = devFindByName(s);
  if (i < 0) return false;
  A = devAt(i)->A; PL = devAt(i)->PL;
  return true;
}

static void bleList() {
  char b[80];
  if (devCount() == 0) { bleSend("elenco vuoto: premi i pulsanti a muro\n"); return; }
  for (uint8_t k = 0; k < devCount(); k++) {
    const DevEntry* d = devAt(k);
    const uint8_t idx = idxOf(d->A, d->PL);
    if (d->type == DEV_DIMMER && g_stateKnown[idx] == 2)
      snprintf(b, sizeof(b), "%u.%u %s ON %u%%\n", (unsigned)d->A, (unsigned)d->PL, d->name, (unsigned)g_level[idx]);
    else
      snprintf(b, sizeof(b), "%u.%u %s %s\n", (unsigned)d->A, (unsigned)d->PL, d->name, stateText(d->A, d->PL, d->type));
    bleSend(b);
  }
}

static void bleExec(char* line) {
  Serial.printf("[BLE] <- %s\n", line);
  char* tok = strtok(line, " \t");
  if (!tok) return;

  uint8_t A = 0, PL = 0;
  int act = -1;                                   // 0=ON 1=OFF 2=TOGGLE 3=DIM
  int level = 0;
  char* dest = nullptr;

  if (!strcasecmp(tok, "help") || !strcmp(tok, "?")) {
    bleSend("on|off|toggle <A.PL o nome>\ndim <A.PL o nome> <10..100>\nsu|giu|stop <A.PL o nome>\n"
            "list\nname <A.PL> <nome>\ntype <A.PL> luce|dimmer|tapparella\n");
    return;
  } else if (!strcasecmp(tok, "list") || !strcasecmp(tok, "stato") || !strcasecmp(tok, "state")) {
    bleList();
    return;
  } else if (!strcasecmp(tok, "name") || !strcasecmp(tok, "type")) {
    char* a    = strtok(nullptr, " \t");
    char* rest = strtok(nullptr, "");
    char msg[80];
    devEditCmd(tok, a, rest, msg, sizeof(msg) - 1);
    strlcat(msg, "\n", sizeof(msg));
    bleSend(msg);
    return;
  } else if (!strcasecmp(tok, "send")) {          // send <A> <PL> on|off|toggle|dim [n]|su|giu|stop
    char* a  = strtok(nullptr, " \t");
    char* pl = strtok(nullptr, " \t");
    char* ac = strtok(nullptr, " \t");
    char* lv = strtok(nullptr, " \t");
    char addr[8];
    if (!a || !pl || !ac) { bleSend("ERR uso: send <A> <PL> on|off|toggle|dim [n]|su|giu|stop\n"); return; }
    snprintf(addr, sizeof(addr), "%s.%s", a, pl);
    if (!parseAddrStr(addr, A, PL)) { bleSend("ERR indirizzo non valido\n"); return; }
    act = parseAct(ac);
    if (act < 0) { bleSend("ERR azione sconosciuta\n"); return; }
    if (act == 3) level = lv ? atoi(lv) : 100;
  } else {
    act = parseAct(tok);
    if (act < 0) { bleSend("ERR comando sconosciuto: help\n"); return; }

    dest = strtok(nullptr, "");                  // resto della riga (il nome puo' avere spazi)
    while (dest && (*dest == ' ' || *dest == '\t')) dest++;
    if (dest) {                                  // toglie spazi finali
      size_t n = strlen(dest);
      while (n > 0 && (dest[n - 1] == ' ' || dest[n - 1] == '\t')) dest[--n] = 0;
    }
    if (act == 3 && dest) {                      // dim: il livello e' l'ultima parola
      char* sp = strrchr(dest, ' ');
      if (!sp) { bleSend("ERR uso: dim <A.PL o nome> <10..100>\n"); return; }
      level = atoi(sp + 1);
      *sp = 0;
      size_t n = strlen(dest);
      while (n > 0 && (dest[n - 1] == ' ' || dest[n - 1] == '\t')) dest[--n] = 0;
    }
    if (!bleFindDest(dest, A, PL)) { bleSend("ERR destinazione sconosciuta (A.PL o nome)\n"); return; }
  }

  if (act == 3 && (level < 10 || level > 100)) { bleSend("ERR livello 10..100\n"); return; }
  if (!enqueueAction(A, PL, (uint8_t)act, (uint8_t)level)) { bleSend("ERR occupato, riprova\n"); return; }
}

// ------------------------------ WEB ------------------------------------------
static const char PAGE_HTML[] PROGMEM = R"HTML(<!doctype html><html><head><meta charset="utf-8">
<title>SCS-ESP32</title><style>
body{font-family:system-ui,sans-serif;margin:16px;max-width:860px}
button{margin:2px;padding:6px 10px}pre{background:#111;color:#0f0;padding:10px;height:240px;overflow:auto;font-size:12px}
input{padding:4px}.dev{margin-bottom:8px}</style></head><body>
<h2>SCS-ESP32</h2><div id="dev"></div>
<h3>Soglia comparatore RX</h3>
<input id="thr" type="range" min="0" max="100" value="50" onchange="setThr(this.value)">
<span id="thrv">50</span> %
<h3>Comando trama grezza</h3>
<input id="raw" size="40" placeholder="A8 25 00 12 00 37 A3">
<button onclick="sendRaw()">Invia</button>
<h3>Monitor bus</h3><pre id="mon"></pre>
<script>
function bt(a,act,t){return '<button onclick="send(\''+a+'\',\''+act+'\')">'+t+'</button>';}
async function refresh(){const ae=document.activeElement;if(ae&&ae.id&&ae.id.startsWith('b_'))return;
const keep={};document.querySelectorAll('#dev input').forEach(e=>{keep[e.id]=e.value;});
const j=await (await fetch('/api/state')).json();let h='';
for(const d of j){const a=d.addr;
h+='<div class="dev"><b>'+d.name+'</b> ['+a+'] <i>'+d.tname+'</i> '+d.state+(d.type==1?' '+d.level+'%':'')+' ';
if(d.type==2){h+=bt(a,'SU','&#9650; su')+bt(a,'STOP','&#9632; stop')+bt(a,'GIU','&#9660; giu');}
else{h+=bt(a,'ON','ON')+bt(a,'OFF','OFF')+bt(a,'TOGGLE','TOGGLE');
if(d.type==1){h+='<input id="b_'+a+'" size="3" placeholder="%"><button onclick="send(\''+a+'\',\'DIM\')">DIM</button>';}}
if(d.learned){h+=' <button onclick="ren(\''+a+'\')">rinomina</button>';}
h+='</div>';}
if(!j.length)h='<p>Nessun dispositivo ancora: con il bus collegato premi i pulsanti a muro, compaiono qui da soli.</p>';
document.getElementById('dev').innerHTML=h;
for(const k in keep){const e=document.getElementById(k);if(e)e.value=keep[k];}}
async function send(a,act){let q='';const el=document.getElementById('b_'+a);if(act=='DIM'&&el&&el.value)q='&level='+encodeURIComponent(el.value);
await fetch('/api/send?addr='+a+'&act='+act+q);refresh();}
async function ren(a){const n=prompt('Nuovo nome per '+a);if(!n)return;
const r=await fetch('/api/name?addr='+a+'&name='+encodeURIComponent(n));alert(await r.text());refresh();}
setInterval(refresh,5000);
async function sendRaw(){const h=document.getElementById('raw').value;
await fetch('/api/raw?hex='+encodeURIComponent(h));}
async function setThr(v){document.getElementById('thrv').textContent=v;
await fetch('/api/thr?pct='+v);}
setInterval(async()=>{document.getElementById('mon').textContent=await (await fetch('/api/monitor')).text();},2000);
refresh();
</script></body></html>)HTML";

#if HUE_ENABLED
// ------------------------- Alexa (bridge Hue emulato) -------------------------
// Luci e dimmer dell'elenco, con i nomi dati con `name` (le tapparelle no: per
// Alexa una "luce" che sale e scende non avrebbe senso).
static uint8_t hueListCb(HueLight* out, uint8_t max) {
  uint8_t n = 0;
  for (uint8_t k = 0; k < devCount() && n < max; k++) {
    const DevEntry* d = devAt(k);
    if (!d || d->type == DEV_TAPPARELLA) continue;
    out[n].A = d->A;
    out[n].PL = d->PL;
    out[n].dimmable = (d->type == DEV_DIMMER);
    out[n].name = d->name;
    n++;
  }
  return n;
}

static void hueStateCb(uint8_t A, uint8_t PL, bool& on, uint8_t& pct) {
  const uint8_t i = idxOf(A, PL);
  on  = (g_stateKnown[i] == 2);
  pct = (g_level[i] >= 10 && g_level[i] <= 100) ? g_level[i] : 100;
}

static void hueCmdCb(uint8_t A, uint8_t PL, int on, int pct) {
  const int di = devFind(A, PL);
  const bool dim = (di >= 0) && devAt(di)->type == DEV_DIMMER;
  const char* nm = devNameOf(A, PL);
  if (on == 0) {
    Serial.printf("[ALEXA] %s (%u.%u): spegni\n", nm ? nm : "", (unsigned)A, (unsigned)PL);
    enqueueAction(A, PL, 1, 0);
  } else if (dim && pct > 0) {
    int l = ((pct + 5) / 10) * 10;
    if (l < 10) l = 10;
    if (l > 100) l = 100;
    Serial.printf("[ALEXA] %s (%u.%u): dimmer %d%%\n", nm ? nm : "", (unsigned)A, (unsigned)PL, l);
    enqueueAction(A, PL, 3, (uint8_t)l);
  } else {                                        // acceso, o "luminosita'" su un rele': accendi
    Serial.printf("[ALEXA] %s (%u.%u): accendi\n", nm ? nm : "", (unsigned)A, (unsigned)PL);
    enqueueAction(A, PL, 0, 0);
  }
}
#endif

static void webSetup() {
  server.on("/", []() { server.send_P(200, "text/html", PAGE_HTML); });

  server.on("/api/state", []() {
    String j = "[";
    bool first = true;
    auto addDev = [&](const char* name, uint8_t A, uint8_t PL, uint8_t type, bool learned) {
      uint8_t idx = idxOf(A, PL);
      char buf[200];
      snprintf(buf, sizeof(buf),
               "%s{\"name\":\"%s\",\"addr\":\"%u.%u\",\"state\":\"%s\",\"level\":%u,\"type\":%u,\"tname\":\"%s\",\"learned\":%s}",
               first ? "" : ",", name, (unsigned)A, (unsigned)PL, stateText(A, PL, type),
               (unsigned)g_level[idx], (unsigned)type, devTypeName(type), learned ? "true" : "false");
      j += buf;
      first = false;
    };
    for (uint8_t k = 0; k < devCount(); k++) {
      const DevEntry* d = devAt(k);
      addDev(d->name, d->A, d->PL, d->type, d->learned);
    }
    // indirizzi con stato noto ma non in elenco (es. apprendimento fermo)
    for (uint8_t A = 0; A <= 10; A++)
      for (uint8_t PL = 0; PL <= 15; PL++) {
        if (A == 0 && PL == 0) continue;
        uint8_t idx = idxOf(A, PL);
        if (g_stateKnown[idx] != 0 && devFind(A, PL) < 0) {
          char nm[16];
          snprintf(nm, sizeof(nm), "SCS %u.%u", (unsigned)A, (unsigned)PL);
          addDev(nm, A, PL, DEV_LUCE, false);
        }
      }
    j += "]";
    server.send(200, "application/json", j);
  });

  server.on("/api/send", []() {
    uint8_t A, PL;
    if (!parseAddrStr(server.arg("addr").c_str(), A, PL)) {
      server.send(400, "text/plain", "addr non valido (es. 2.5)"); return;
    }
    int act = parseAct(server.arg("act").c_str());
    if (act < 0) { server.send(400, "text/plain", "act non valido"); return; }
    int l = 0;
    if (act == 3) {                                 // dim: senza livello = 100 %, come da seriale
      String lv = server.arg("level");
      l = lv.length() ? lv.toInt() : 100;
      if (l < 10) l = 10;
      if (l > 100) l = 100;
    }
    enqueueAction(A, PL, (uint8_t)act, (uint8_t)l);
    server.send(200, "text/plain", "ok");
  });

  // rinomina un dispositivo imparato: /api/name?addr=2.5&name=Cucina
  server.on("/api/name", []() {
    char msg[80];
    String a = server.arg("addr"), n = server.arg("name");
    char nb[48];
    strlcpy(nb, n.c_str(), sizeof(nb));
    bool ok = devEditCmd("name", a.c_str(), nb, msg, sizeof(msg));
    server.send(ok ? 200 : 400, "text/plain", msg);
  });

  server.on("/api/raw", []() {
    uint8_t f[11];
    int n = parseHexBytes(server.arg("hex").c_str(), f, sizeof(f));
    if (n < 7) { server.send(400, "text/plain", "hex non valido"); return; }
    enqueueRaw(f, (uint8_t)n, 1);
    server.send(200, "text/plain", "ok");
  });

  server.on("/api/thr", []() {
#if SCS_THR_ENABLED && (PIN_SCS_THR >= 0)
    if (server.hasArg("pct")) {
      int p = server.arg("pct").toInt();
      if (p < 0) p = 0;
      if (p > 100) p = 100;
      thrApply((uint8_t)p);
    }
    char b[8];
    snprintf(b, sizeof(b), "%u", (unsigned)thrPct);
    server.send(200, "text/plain", b);
#else
    server.send(200, "text/plain", "0");
#endif
  });

  server.on("/api/monitor", []() {
    String out;
    for (uint8_t i = 0; i < 8; i++) {
      uint8_t k = (uint8_t)((monIdx + i) % 8);
      if (monRing[k].length()) { out += monRing[k]; out += "\n"; }
    }
    server.send(200, "text/plain", out);
  });

  server.on("/api/monitor_on", []() {
    serialMon = server.arg("on") == "1";
    server.send(200, "text/plain", serialMon ? "on" : "off");
  });
#if HUE_ENABLED
  // Alexa: /description.xml e /api/<utente>/lights/... (bridge Hue emulato)
  hueBegin(server, hueListCb, hueStateCb, hueCmdCb);
#endif
  server.onNotFound([]() {
#if HUE_ENABLED
    if (hueHandle()) return;
#endif
    server.send(404, "text/plain", "non trovato");
  });
  // NB: server.begin() NON viene chiamato qui: aprire socket prima
  // dell'inizializzazione del WiFi puo' causare crash su alcune versioni
  // del core. L'avvio vero e' in webEnsure(), dopo il collegamento.
}

// Avvia il server web solo quando c'e' una rete collegata.
static void webEnsure() {
  if (webStarted) return;
  if (WiFi.status() != WL_CONNECTED) return;
  Serial.print(F("[WEB] apro il server su "));
  Serial.println(WiFi.localIP());
  server.begin();
  webStarted = true;
  Serial.println(F("[WEB] server web pronto"));
}

// ------------------------------ rete: diagnostica ---------------------------
static volatile uint8_t g_wifiReason = 0;     // ultimo motivo di disconnessione (evento WiFi)
static volatile bool    g_wifiGotIp  = false;
static uint8_t          g_wifiReasonShown = 0;

static const char* wifiReasonText(uint8_t r) {
  switch (r) {
    case 201: return "rete non trovata: nome sbagliato, rete solo a 5 GHz o segnale troppo debole (prova 'wifi scan')";
    case 2: case 14: case 15: case 202: case 204:
              return "password sbagliata (o rifiutata dal router)";
    case 203: return "il router rifiuta il collegamento (filtro MAC? troppi dispositivi?)";
    case 210: case 211:
              return "sicurezza non compatibile: imposta il router su WPA2 o WPA2/WPA3";
    case 200: case 8: return "segnale perso (troppo debole?)";
    default:  return "errore del collegamento";
  }
}

static const char* mqttErrText(int rc) {
  switch (rc) {
    case -4: return "il broker non risponde (timeout)";
    case -3: return "connessione persa";
    case -2: return "broker non raggiungibile: IP/porta sbagliati o Mosquitto spento";
    case 1:  return "protocollo rifiutato";
    case 2:  return "id rifiutato";
    case 3:  return "broker non disponibile";
    case 4:  return "utente o password MQTT sbagliati";
    case 5:  return "non autorizzato: servono utente e password MQTT";
    default: return "errore";
  }
}

static void wifiEventCb(WiFiEvent_t e, WiFiEventInfo_t info) {
  if (e == ARDUINO_EVENT_WIFI_STA_DISCONNECTED) g_wifiReason = info.wifi_sta_disconnected.reason;
  else if (e == ARDUINO_EVENT_WIFI_STA_GOT_IP)  g_wifiGotIp = true;
}

// messaggi di rete sulla seriale (dal loop, non dal task del WiFi)
static void netReport() {
  if (g_wifiGotIp) {
    g_wifiGotIp = false;
#if HUE_ENABLED
    hueNetUp();                                    // il gruppo multicast si perde con il WiFi
#endif
    g_wifiReason = 0;
    g_wifiReasonShown = 0;
    Serial.printf("[WIFI] collegato a \"%s\": IP %s, segnale %d dBm (access point %s, canale %d)\n", cfg_ssid,
                  WiFi.localIP().toString().c_str(), (int)WiFi.RSSI(), WiFi.BSSIDstr().c_str(), (int)WiFi.channel());
  }
  // il primo tentativo dopo l'avvio viene spesso rifiutato (motivo 202/4) e il secondo
  // riesce: si segnala solo se dopo 15 s non e' ancora collegato
  static uint32_t failSince = 0;
  const uint8_t r = g_wifiReason;
  if (WiFi.status() == WL_CONNECTED || !r) failSince = 0;
  else if (!failSince) failSince = millis() | 1;
  if (r && r != g_wifiReasonShown && failSince && (millis() - failSince) > 15000) {
    g_wifiReasonShown = r;
    Serial.printf("[WIFI] \"%s\" non collegato: %s (motivo %u)\n", cfg_ssid, wifiReasonText(r), (unsigned)r);
  }
}

static void wifiScan() {
  Serial.println(F("[WIFI] cerco le reti (l'ESP32 vede solo quelle a 2,4 GHz)..."));
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  const int n = WiFi.scanNetworks();
  if (n <= 0) Serial.println(F("[WIFI] nessuna rete trovata"));
  for (int i = 0; i < n; i++) {
    Serial.printf("  %2d) %-32s %4d dBm  canale %2d  %s\n", i + 1, WiFi.SSID(i).c_str(), (int)WiFi.RSSI(i),
                  (int)WiFi.channel(i), WiFi.encryptionType(i) == WIFI_AUTH_OPEN ? "aperta" : "protetta");
  }
  WiFi.scanDelete();
  Serial.println(F("[WIFI] segnale: oltre -70 dBm buono, -70..-80 sufficiente, sotto -85 troppo debole"));
  lastWifiTry = millis();                          // riprova il collegamento tra 10 s
}

// nuovi dati WiFi: salva subito e ricollega (niente piu' 'save' + 'reboot')
static void wifiApply() {
  saveCfg();
  WiFi.disconnect();
  g_wifiReason = 0;
  g_wifiReasonShown = 0;
  lastWifiTry = 0;
  Serial.printf("[WIFI] dati salvati: mi collego a \"%s\" (password %s)...\n", cfg_ssid,
                cfg_pass[0] ? "impostata" : "vuota");
}

static void mqttApply() {
  saveCfg();
  if (mqtt.connected()) mqtt.disconnect();
  mqtt.setServer(cfg_mqttHost, cfg_mqttPort);
  g_mqttLastRc = 999;
  lastMqttTry = 0;
  Serial.printf("[MQTT] dati salvati: broker %s:%u, utente \"%s\" (password %s)%s\n", cfg_mqttHost,
                (unsigned)cfg_mqttPort, cfg_mqttUser, cfg_mqttPass[0] ? "impostata" : "vuota",
                WiFi.status() == WL_CONNECTED ? "" : " - mi colleghero' appena c'e' il WiFi");
}

// ------------------------------ rete -----------------------------------------
static void wifiEnsure() {
  if (WiFi.status() == WL_CONNECTED) return;
  uint32_t now = millis();
  if (lastWifiTry != 0 && (now - lastWifiTry) < 10000) return;
  lastWifiTry = now;
  if (strlen(cfg_ssid) == 0 || !strcmp(cfg_ssid, "LA_TUA_WIFI")) return;
  Serial.printf("[WIFI] provo a collegarmi a %s ...\n", cfg_ssid);
  WiFi.mode(WIFI_STA);
  if (!g_bleOn) WiFi.setSleep(false);   // con il BLE acceso il WiFi DEVE restare in modem-sleep (coesistenza radio)
  // Con piu' access point con lo stesso nome (rete mesh, ripetitori) l'ESP32 di default
  // prende il PRIMO che trova: misurato -68 dBm invece di -50 dBm, con risposte lente.
  // Cerca su tutti i canali e scegli il segnale piu' forte.
  WiFi.setScanMethod(WIFI_ALL_CHANNEL_SCAN);
  WiFi.setSortMethod(WIFI_CONNECT_AP_BY_SIGNAL);
  WiFi.begin(cfg_ssid, cfg_pass);
}

static void mqttEnsure() {
  if (WiFi.status() != WL_CONNECTED) return;
  if (mqtt.connected()) return;
  uint32_t now = millis();
  if (lastMqttTry != 0 && (now - lastMqttTry) < 5000) return;
  lastMqttTry = now;

  char lwt[64];
  snprintf(lwt, sizeof(lwt), "scs/%s/online", cfg_id);
  bool ok;
  if (strlen(cfg_mqttUser) > 0)
    ok = mqtt.connect(cfg_id, cfg_mqttUser, cfg_mqttPass, lwt, 0, true, "offline");
  else
    ok = mqtt.connect(cfg_id, nullptr, nullptr, lwt, 0, true, "offline");

  // WiFi collegato ma broker irraggiungibile da troppo: spesso la rete ha cambiato indirizzi
  // (router riconfigurato, access point con un'altra sottorete) e la scheda tiene il vecchio IP
  // fino alla scadenza del lease DHCP. Si ricollega il WiFi per avere un indirizzo nuovo; se il
  // broker e' solo spento, i tentativi si diradano (2, 4, 8 ... fino a 30 minuti).
  static uint32_t mqttFailSince = 0;
  static uint32_t wifiKickMs = 120000UL;
  if (ok) {
    mqttFailSince = 0;
    wifiKickMs = 120000UL;
  } else if (strcmp(cfg_mqttHost, MQTT_HOST_DEFAULT) != 0) {
    if (mqttFailSince == 0) mqttFailSince = now | 1;
    else if (now - mqttFailSince > wifiKickMs) {
      Serial.printf("[WIFI] broker irraggiungibile da %lu min con il WiFi collegato (IP %s): ricollego il WiFi\n",
                    (unsigned long)((now - mqttFailSince) / 60000UL), WiFi.localIP().toString().c_str());
      mqttFailSince = 0;
      if (wifiKickMs < 1800000UL) wifiKickMs *= 2;
      WiFi.disconnect();
      lastWifiTry = 0;                                    // wifiEnsure riparte subito
      return;
    }
  }

  if (ok) {
    g_mqttLastRc = 0;
    Serial.printf("[MQTT] connesso a %s:%u\n", cfg_mqttHost, (unsigned)cfg_mqttPort);
    pub(lwt, "online", true);
    char sub[64];
    snprintf(sub, sizeof(sub), "scs/%s/set/+", cfg_id);     mqtt.subscribe(sub);
    snprintf(sub, sizeof(sub), "scs/%s/dim/+", cfg_id);     mqtt.subscribe(sub);
    snprintf(sub, sizeof(sub), "scs/%s/raw/set", cfg_id);   mqtt.subscribe(sub);
    snprintf(sub, sizeof(sub), "scs/%s/cover/+", cfg_id);   mqtt.subscribe(sub);
#if SCS_THR_ENABLED && (PIN_SCS_THR >= 0)
    snprintf(sub, sizeof(sub), "scs/%s/thr/set", cfg_id);   mqtt.subscribe(sub);
    char tt[64], tv[8];
    snprintf(tt, sizeof(tt), "scs/%s/thr", cfg_id);
    snprintf(tv, sizeof(tv), "%u", (unsigned)thrPct);
    pub(tt, tv, true);
#endif
    if (g_restoreState == 0) {
      // Alla prima connessione, PRIMA di pubblicare la discovery, legge quella gia' sul
      // broker: dopo un cambio di scheda ritrova luci, tipi e nomi (restoreService).
      mqtt.subscribe("homeassistant/light/+/config");
      mqtt.subscribe("homeassistant/cover/+/config");
      g_restoreState = 1;
      g_restoreUntil = millis() + 5000;
    } else {
      publishDiscovery();
    }
  } else {
    const int rc = mqtt.state();
    if (rc != g_mqttLastRc) {                         // stesso errore: non ripeterlo ogni 5 s
      g_mqttLastRc = rc;
      Serial.printf("[MQTT] collegamento a %s:%u fallito: %s (rc=%d)\n", cfg_mqttHost,
                    (unsigned)cfg_mqttPort, mqttErrText(rc), rc);
    }
  }
}

// fine dell'ascolto della discovery retained: salva quello che ha trovato e pubblica la propria
static void restoreService() {
  if (g_restoreState != 1 || (int32_t)(millis() - g_restoreUntil) < 0) return;
  g_restoreState = 2;
  mqtt.unsubscribe("homeassistant/light/+/config");
  mqtt.unsubscribe("homeassistant/cover/+/config");
  if (g_restoreAdded || g_restoreUpdated) devSave();
  Serial.printf("[MQTT] ripristino dal broker: %u voci lette, %u dispositivi aggiunti, %u aggiornati (%u in elenco)\n",
                (unsigned)g_restoreSeen, (unsigned)g_restoreAdded, (unsigned)g_restoreUpdated, (unsigned)devCount());
  publishDiscovery();
}

static void configLoad() {
  prefs.begin("scs", true);
  strlcpy(cfg_ssid,     prefs.getString("ssid",  WIFI_SSID_DEFAULT).c_str(), sizeof(cfg_ssid));
  strlcpy(cfg_pass,     prefs.getString("pass",  WIFI_PASS_DEFAULT).c_str(), sizeof(cfg_pass));
  strlcpy(cfg_mqttHost, prefs.getString("mqtth", MQTT_HOST_DEFAULT).c_str(), sizeof(cfg_mqttHost));
  cfg_mqttPort = prefs.getUShort("mqttp", MQTT_PORT_DEFAULT);
  strlcpy(cfg_mqttUser, prefs.getString("mqttu", MQTT_USER_DEFAULT).c_str(), sizeof(cfg_mqttUser));
  strlcpy(cfg_mqttPass, prefs.getString("mqttpw", MQTT_PASS_DEFAULT).c_str(), sizeof(cfg_mqttPass));
  strlcpy(cfg_id,       prefs.getString("id",    MQTT_ID_DEFAULT).c_str(), sizeof(cfg_id));
  strlcpy(cfg_hueMac,   prefs.getString("huemac", "").c_str(), sizeof(cfg_hueMac));
  g_bleOn = BLE_ENABLED && prefs.getBool("ble", BLE_ENABLED);
#if SCS_THR_ENABLED && (PIN_SCS_THR >= 0)
  thrPct = prefs.getUChar("thr", SCS_THR_DEFAULT_PCT);
  if (thrPct > 100) thrPct = SCS_THR_DEFAULT_PCT;
  {
    const int tp = prefs.getChar("thrpin", -1);   // 'thr pin <gpio>' + 'save'
    if (thrPinValid(tp) && tp != PIN_SCS_RX && tp != PIN_SCS_TX) thrPin = (uint8_t)tp;
  }
#endif
  prefs.end();
}

static void saveCfg() {
  prefs.begin("scs", false);
  prefs.putString("ssid",   cfg_ssid);
  prefs.putString("pass",   cfg_pass);
  prefs.putString("mqtth",  cfg_mqttHost);
  prefs.putUShort("mqttp",  cfg_mqttPort);
  prefs.putString("mqttu",  cfg_mqttUser);
  prefs.putString("mqttpw", cfg_mqttPass);
  prefs.putString("id",     cfg_id);
  prefs.putString("huemac", cfg_hueMac);
#if SCS_THR_ENABLED && (PIN_SCS_THR >= 0)
  prefs.putUChar("thr",    thrPct);
  if (thrPin != PIN_SCS_THR)       prefs.putChar("thrpin", (int8_t)thrPin);
  else if (prefs.isKey("thrpin"))  prefs.remove("thrpin");   // torna al pin di config.h
#endif
  prefs.end();
  Serial.println(F("[CFG] salvato in NVS"));
}

// ------------------------------ setup / loop ---------------------------------
#define BOOT_STEP(s) do { Serial.print(F("[BOOT] ")); Serial.println(F(s)); Serial.flush(); } while (0)

uint32_t g_loopMaxMs = 0;          // giro di loop piu' lungo dall'avvio (pagina /hue)

void setup() {
#if ARDUINO_USB_MODE && ARDUINO_USB_CDC_ON_BOOT
  // USB nativa (XIAO ESP32S3): se la XIAO e' collegata a un PC ma nessuno ha aperto la
  // porta, il PC non legge e nel core 3.3 ogni Serial.print puo' aspettare fino a 2 s
  // (20 x 100 ms), fermando il loop. Con timeout 0 le righe in piu' si perdono e basta.
  Serial.setTxBufferSize(4096);
  Serial.begin(115200);
  Serial.setTxTimeoutMs(0);
#else
  Serial.begin(115200);
#endif
  delay(300);
  BOOT_STEP("1 avvio, seriale pronta");
  Serial.printf("[BOOT] motivo del riavvio: %s\n", resetReasonText());

#if PIN_LED >= 0
  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, LOW);
#endif

  configLoad();
  hueApplyIdentity();
  BOOT_STEP("2 configurazione caricata");

  for (uint16_t i = 0; i < 256; i++) { g_stateKnown[i] = 0; g_level[i] = 0; g_cover[i] = 0; g_btnMs[i] = 0; g_btnState[i] = 0;
                                 g_lastStat[i] = 0xFF; g_cmdMs[i] = 0; }

  devBegin();
  Serial.printf("[DEV] %u dispositivi in elenco (%u imparati), apprendimento %s\n", (unsigned)devCount(),
                (unsigned)devLearnedCount(), devLearning() ? "attivo" : "fermo");

  scs.begin(Serial1, PIN_SCS_RX, PIN_SCS_TX);
  BOOT_STEP("3 UART SCS avviata");

#if SCS_THR_ENABLED && (PIN_SCS_THR >= 0)
  thrAttach(thrPin);                              // PIN_SCS_THR o quello salvato con 'thr pin'
  Serial.printf("[THR] soglia comparatore = %u%% (PWM GPIO%u)\n", thrPct, thrPin);
#endif

  mqtt.setServer(cfg_mqttHost, cfg_mqttPort);
  mqtt.setCallback(mqttCallback);
  mqtt.setBufferSize(1024);     // discovery con nomi lunghi, tapparelle ed eventi
  BOOT_STEP("4 MQTT configurato");

  webSetup();
  BOOT_STEP("5 web configurato (si avvia col WiFi)");

#if BLE_ENABLED
  if (g_bleOn) {
    bleBegin();
    BOOT_STEP("5b bluetooth (BLE) avviato");
  } else {
    Serial.println(F("[BLE] spento: WiFi senza risparmio energetico ('ble on' per riaccenderlo)"));
  }
#endif

  WiFi.onEvent(wifiEventCb);                      // motivi di disconnessione -> messaggi chiari
  wifiEnsure();
  BOOT_STEP("6 rete avviata");

  Serial.println();
  Serial.printf("=== %s %s ===\n", FW_NAME, FW_VERSION);
  Serial.printf("id=%s  wifi=%s  mqtt=%s:%u\n", cfg_id, cfg_ssid, cfg_mqttHost, (unsigned)cfg_mqttPort);
  printHelp();
  BOOT_STEP("pronto");
}

void loop() {
  {
    static uint32_t lastLoopMs = 0;
    const uint32_t t = millis();
    if (lastLoopMs && t - lastLoopMs > g_loopMaxMs) g_loopMaxMs = t - lastLoopMs;
    lastLoopMs = t;
  }
  scsService();
  executePending();
  scsService();

  wifiEnsure();
  netReport();
  mqttEnsure();
  if (mqtt.connected()) mqtt.loop();
  restoreService();

  cliPoll();
  webEnsure();
  // piu' richieste per giro: Alexa manda un comando per luce quasi insieme, e ognuno
  // deve avere risposta subito (i comandi sul bus partono dalla coda, uno per giro)
  if (webStarted) for (uint8_t k = 0; k < 6; k++) server.handleClient();
#if HUE_ENABLED
  hueLoop();
#endif
  busService();

  // Bluetooth: una riga per giro di loop (il comando parte al giro successivo)
  bleService();
  {
    char bl[64];
    if (blePollLine(bl, sizeof(bl))) bleExec(bl);
  }

#if PIN_LED >= 0
  // LED di stato: lampeggio lento = tutto ok, veloce = rete ko
  uint32_t now = millis();
  bool ok = (WiFi.status() == WL_CONNECTED);
  uint32_t period = ok ? 1000 : 200;
  if (now - lastLed > period) {
    lastLed = now;
    digitalWrite(PIN_LED, !digitalRead(PIN_LED));
  }
#endif
}

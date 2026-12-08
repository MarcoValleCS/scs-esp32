// ============================================================================
//  SCS-ESP32 — emulazione bridge Philips Hue per Alexa (vedi hue.h)
//  Risposte nello stesso formato dell'Emulated Hue di Home Assistant (il piu'
//  usato con gli Echo recenti): bridge "2015" BSB002, bridgeid a 16 cifre,
//  risposta a ogni M-SEARCH, porta 80, uniqueid tipo MAC, id stabili.
//  Diagnostica: registro delle ultime ricerche/richieste (con l'IP di chi le fa)
//  su http://<ip>/hue  e  comando `hue` sulla seriale.
// ============================================================================
#include "hue.h"
#include "config.h"
#include <WiFi.h>
#include <WiFiUdp.h>
#include <stdarg.h>
#include <string.h>

#define HUE_MAX_LIGHTS   80
#define HUE_OVERRIDE_MS  6000          // dopo un comando: mostra lo stato chiesto finche' il bus conferma
#define HUE_LOG_N        40
#define HUE_SSDP_QUIET_MS  300000UL    // nessun pacchetto SSDP per 5 minuti: si riapre la presa

static WebServer*  s_srv   = nullptr;
static HueListFn   s_list  = nullptr;
static HueStateFn  s_state = nullptr;
static HueCmdFn    s_cmd   = nullptr;

static WiFiUDP     s_udp;
static bool        s_started = false;
static IPAddress   s_ip;
static char        s_mac[13];          // "aabbccddeeff" (per uuid)
static char        s_macColon[18];     // "aa:bb:cc:dd:ee:ff"
static char        s_bridgeId[17];     // "AABBCCFFFEDDEEFF" (come i bridge veri)
static uint8_t     s_macb[6];
static bool        s_idSet = false;    // identita' imposta (MAC di un'altra scheda)
static uint8_t     s_idMac[6];
static uint32_t    s_searches = 0, s_requests = 0;
static uint32_t    s_packets = 0, s_lastPacket = 0, s_reopens = 0;   // salute della presa SSDP
static bool        s_restart = false;  // WiFi (ri)collegato: la presa va riaperta

// stato "ottimistico" dopo un comando di Alexa (per indirizzo)
struct HueOv { uint32_t ms; bool on; uint8_t bri; };
static HueOv s_ov[256];

static HueLight s_lights[HUE_MAX_LIGHTS];

// ---------------------------- registro diagnostico ---------------------------
struct HueLogLine { uint32_t ms; char txt[100]; };
static HueLogLine s_log[HUE_LOG_N];
static uint8_t    s_logHead = 0, s_logCount = 0;

static void hueLog(bool serial, const char* fmt, ...) {
  HueLogLine& L = s_log[s_logHead];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(L.txt, sizeof(L.txt), fmt, ap);
  va_end(ap);
  L.ms = millis();
  s_logHead = (uint8_t)((s_logHead + 1) % HUE_LOG_N);
  if (s_logCount < HUE_LOG_N) s_logCount++;
  if (serial) Serial.printf("[HUE] %s\n", L.txt);
}

extern const char* resetReasonText();   // main.cpp
extern uint32_t g_loopMaxMs;            // main.cpp

void hueLogDump(String& out) {
  char b[160];
  snprintf(b, sizeof(b), "firmware %s  acceso da %lu min  ultimo riavvio: %s\n",
           FW_VERSION, (unsigned long)(millis() / 60000UL), resetReasonText());
  out += b;
  snprintf(b, sizeof(b), "memoria libera %u byte (minimo %u)  giro di loop piu' lungo %lu ms\n",
           (unsigned)ESP.getFreeHeap(), (unsigned)ESP.getMinFreeHeap(), (unsigned long)g_loopMaxMs);
  out += b;
  snprintf(b, sizeof(b), "bridge %s  IP %s  bridgeid %s\nrisposte SSDP: %u  richieste HTTP: %u\n",
           s_started ? "attivo" : "spento", s_ip.toString().c_str(), s_bridgeId,
           (unsigned)s_searches, (unsigned)s_requests);
  out += b;
  snprintf(b, sizeof(b), "pacchetti SSDP visti: %u  (ultimo %lus fa)  riaperture della presa: %u\n\n",
           (unsigned)s_packets, (unsigned long)((millis() - s_lastPacket) / 1000UL), (unsigned)s_reopens);
  out += b;
  const uint32_t now = millis();
  for (uint8_t k = 0; k < s_logCount; k++) {
    const HueLogLine& L = s_log[(s_logHead + HUE_LOG_N - s_logCount + k) % HUE_LOG_N];
    snprintf(b, sizeof(b), "%6lus fa  %s\n", (unsigned long)((now - L.ms) / 1000UL), L.txt);
    out += b;
  }
}

uint8_t hueIdOf(uint8_t A, uint8_t PL) { return (uint8_t)((((A & 0x0F) << 4) | (PL & 0x0F)) + 1); }

bool     hueActive()   { return s_started; }
uint32_t hueSearches() { return s_searches; }
uint32_t hueRequests() { return s_requests; }

// ------------------------------- SSDP ----------------------------------------
static void ssdpReply(bool rootdevice) {
  char buf[460];
  snprintf(buf, sizeof(buf),
           "HTTP/1.1 200 OK\r\n"
           "CACHE-CONTROL: max-age=60\r\n"
           "EXT:\r\n"
           "LOCATION: http://%s:80/description.xml\r\n"
           "SERVER: FreeRTOS/6.0.5, UPnP/1.0, IpBridge/1.16.0\r\n"
           "hue-bridgeid: %s\r\n"
           "ST: %s\r\n"
           "USN: uuid:2f402f80-da50-11e1-9b23-%s::%s\r\n"
           "\r\n",
           s_ip.toString().c_str(), s_bridgeId,
           rootdevice ? "upnp:rootdevice" : "urn:schemas-upnp-org:device:basic:1", s_mac,
           rootdevice ? "upnp:rootdevice" : "urn:schemas-upnp-org:device:basic:1");
  s_udp.beginPacket(s_udp.remoteIP(), s_udp.remotePort());
  s_udp.write((const uint8_t*)buf, strlen(buf));
  s_udp.endPacket();
  s_searches++;
}

// Un pacchetto SSDP. true = ce n'era uno (magari ce n'e' un altro in coda).
static bool ssdpPoll() {
  int n = s_udp.parsePacket();
  if (n <= 0) return false;
  char buf[600];
  int len = s_udp.read(buf, sizeof(buf) - 1);
  // OBBLIGATORIO: se il pacchetto e' piu' lungo di buf, il resto rimane nella libreria e
  // parsePacket() torna 0 PER SEMPRE (non legge il pacchetto dopo finche' resta un byte).
  // Con 0.16.0 bastava un annuncio di rete oltre 599 byte e Alexa non trovava piu' la scheda.
  s_udp.flush();
  s_packets++;
  s_lastPacket = millis();
  if (len <= 0) return true;
  buf[len] = 0;
  // riga ST: originale, per il registro
  char st[48] = "?";
  const char* p = strcasestr(buf, "\nst:");
  if (p) {
    p += 4;
    while (*p == ' ') p++;
    size_t k = 0;
    while (p[k] && p[k] != '\r' && p[k] != '\n' && k < sizeof(st) - 1) { st[k] = p[k]; k++; }
    st[k] = 0;
  }
  if (!strcasestr(buf, "m-search")) return true;                  // NOTIFY ecc.: ignora
  // come Home Assistant: si risponde a ogni ricerca (l'Echo non usa sempre lo stesso ST)
  const bool root = strcasestr(st, "upnp:rootdevice") != nullptr;
  ssdpReply(root);
  // TV, Sonos, PC cercano di continuo: nel registro al massimo una riga ogni 20 s per dispositivo
  static uint32_t lastLog[256];
  const IPAddress rip = s_udp.remoteIP();
  const uint8_t o = rip[3];
  const uint32_t now = millis();
  if (!lastLog[o] || (now - lastLog[o]) > 20000) {
    lastLog[o] = now | 1;
    hueLog(false, "SSDP ricerca da %s  ST=%s  -> risposto", rip.toString().c_str(), st);
  }
  return true;
}

void hueNetUp() { s_restart = true; }

void hueSetIdentity(const uint8_t* mac) {
  s_idSet = (mac != nullptr);
  if (mac) memcpy(s_idMac, mac, 6);
  s_restart = true;                     // ricalcola bridgeid e luci alla prossima riapertura
}

void hueLoop() {
  const bool up = (WiFi.status() == WL_CONNECTED);
  // Dopo una riconnessione rapida (non vista dal loop) l'iscrizione al gruppo multicast
  // e' persa; e se per 5 minuti non passa nessun SSDP la presa potrebbe essere ferma.
  // In entrambi i casi si riapre: costa pochi millisecondi.
  if (up && s_started) {
    const bool quiet = (millis() - s_lastPacket) > HUE_SSDP_QUIET_MS;
    if (s_restart || quiet) {
      s_udp.stop();
      s_started = false;
      s_reopens++;
    }
  }
  if (up && !s_started) {
    s_restart = false;
    s_lastPacket = millis();
    s_ip = WiFi.localIP();
    if (s_idSet) memcpy(s_macb, s_idMac, 6);
    else         WiFi.macAddress(s_macb);
    snprintf(s_mac, sizeof(s_mac), "%02x%02x%02x%02x%02x%02x",
             s_macb[0], s_macb[1], s_macb[2], s_macb[3], s_macb[4], s_macb[5]);
    snprintf(s_macColon, sizeof(s_macColon), "%02x:%02x:%02x:%02x:%02x:%02x",
             s_macb[0], s_macb[1], s_macb[2], s_macb[3], s_macb[4], s_macb[5]);
    snprintf(s_bridgeId, sizeof(s_bridgeId), "%02X%02X%02XFFFE%02X%02X%02X",
             s_macb[0], s_macb[1], s_macb[2], s_macb[3], s_macb[4], s_macb[5]);
    if (s_udp.beginMulticast(IPAddress(239, 255, 255, 250), 1900)) {
      s_started = true;
      static uint32_t lastIp = 0;                  // una riga solo all'avvio o se cambia l'IP
      const bool first = ((uint32_t)s_ip != lastIp);
      lastIp = (uint32_t)s_ip;
      if (first) hueLog(true, "bridge per Alexa attivo su http://%s/description.xml (diagnostica: http://%s/hue)",
             s_ip.toString().c_str(), s_ip.toString().c_str());
    }
  } else if (!up && s_started) {
    s_udp.stop();
    s_started = false;
    hueLog(false, "WiFi perso: bridge fermo");
  }
  // piu' pacchetti per giro: con molti apparecchi in rete la coda dell'ESP32 e' corta
  if (s_started) for (uint8_t k = 0; k < 8 && ssdpPoll(); k++) {}
}

// ------------------------- descrizione e configurazione -----------------------
static const char* methodName() {
  switch (s_srv->method()) {
    case HTTP_GET:  return "GET";
    case HTTP_POST: return "POST";
    case HTTP_PUT:  return "PUT";
    default:        return "?";
  }
}

static void serveDescription() {
  char buf[1100];
  const String ip = s_ip.toString();
  snprintf(buf, sizeof(buf),
           "<?xml version=\"1.0\" encoding=\"UTF-8\" ?>\n"
           "<root xmlns=\"urn:schemas-upnp-org:device-1-0\">\n"
           "<specVersion><major>1</major><minor>0</minor></specVersion>\n"
           "<URLBase>http://%s:80/</URLBase>\n"
           "<device>\n"
           "<deviceType>urn:schemas-upnp-org:device:Basic:1</deviceType>\n"
           "<friendlyName>SCS Bridge (%s)</friendlyName>\n"
           "<manufacturer>Royal Philips Electronics</manufacturer>\n"
           "<manufacturerURL>http://www.philips.com</manufacturerURL>\n"
           "<modelDescription>Philips hue Personal Wireless Lighting</modelDescription>\n"
           "<modelName>Philips hue bridge 2015</modelName>\n"
           "<modelNumber>BSB002</modelNumber>\n"
           "<modelURL>http://www.meethue.com</modelURL>\n"
           "<serialNumber>%s</serialNumber>\n"
           "<UDN>uuid:2f402f80-da50-11e1-9b23-%s</UDN>\n"
           "</device>\n"
           "</root>\n",
           ip.c_str(), ip.c_str(), s_bridgeId, s_mac);
  s_requests++;
  s_srv->client().setNoDelay(true);
  hueLog(true, "description.xml chiesto da %s", s_srv->client().remoteIP().toString().c_str());
  s_srv->send(200, "text/xml", buf);
}

static void configJson(String& out) {
  char buf[520];
  snprintf(buf, sizeof(buf),
           "{\"name\":\"SCS Bridge\",\"datastoreversion\":\"112\",\"swversion\":\"1958077010\","
           "\"apiversion\":\"1.56.0\",\"mac\":\"%s\",\"bridgeid\":\"%s\",\"factorynew\":false,"
           "\"replacesbridgeid\":null,\"modelid\":\"BSB002\",\"ipaddress\":\"%s\",\"dhcp\":true,"
           "\"netmask\":\"%s\",\"gateway\":\"%s\",\"linkbutton\":true,\"portalservices\":false,"
           "\"zigbeechannel\":15}",
           s_macColon, s_bridgeId, s_ip.toString().c_str(), WiFi.subnetMask().toString().c_str(),
           WiFi.gatewayIP().toString().c_str());
  out += buf;
}

void hueBegin(WebServer& srv, HueListFn list, HueStateFn state, HueCmdFn cmd) {
  s_srv = &srv;
  s_list = list;
  s_state = state;
  s_cmd = cmd;
  memset(s_ov, 0, sizeof(s_ov));
  strcpy(s_bridgeId, "?");
  srv.on("/description.xml", HTTP_GET, serveDescription);
  srv.on("/hue", HTTP_GET, []() {
    String out;
    out.reserve(4500);
    hueLogDump(out);
    s_srv->send(200, "text/plain; charset=utf-8", out);
  });
}

// ------------------------------- luci ----------------------------------------
static uint8_t loadLights() { return s_list ? s_list(s_lights, HUE_MAX_LIGHTS) : 0; }

static void lightJson(const HueLight& L, char* out, size_t sz) {
  bool on = false;
  uint8_t pct = 100;
  if (s_state) s_state(L.A, L.PL, on, pct);
  uint8_t bri = (uint8_t)((pct * 254 + 50) / 100);
  if (bri < 1) bri = 1;
  const uint8_t i = (uint8_t)(hueIdOf(L.A, L.PL) - 1);
  if (s_ov[i].ms && (millis() - s_ov[i].ms) < HUE_OVERRIDE_MS) { on = s_ov[i].on; bri = s_ov[i].bri; }
  // solo i campi che usa anche l'Emulated Hue di Home Assistant: risposta piu' corta.
  // uniqueid = "indirizzo della lampadina" (8 byte) + "-endpoint". Alexa riconosce le
  // lampadine dalla parte PRIMA del trattino: se e' uguale per tutte (prima: MAC della
  // scheda + 00:11) le considera una sola lampadina e ne tiene una (misurato: 1 luce su 18).
  // Ora: 4 byte del MAC della scheda + "SC" + A + PL -> diverso per ogni luce e stabile.
  snprintf(out, sz,
           "{\"state\":{\"on\":%s,\"bri\":%u,\"reachable\":true,\"mode\":\"homeautomation\"},"
           "\"type\":\"Dimmable light\",\"name\":\"%s\",\"modelid\":\"LWB010\",\"manufacturername\":\"Philips\","
           "\"uniqueid\":\"%02x:%02x:%02x:%02x:53:43:%02x:%02x-0b\",\"swversion\":\"1.104.2\"}",
           on ? "true" : "false", (unsigned)bri, L.name ? L.name : "SCS",
           s_macb[2], s_macb[3], s_macb[4], s_macb[5], (unsigned)L.A, (unsigned)L.PL);
}

// {"<id>":{...},...} in un'unica risposta: a pezzi (chunked) 18 luci richiedevano ~2 s
// per via degli ACK ritardati, in un blocco solo ~0,3 s (Alexa non ama le risposte lente).
static void appendAllLights(String& out) {
  const uint8_t n = loadLights();
  out.reserve(out.length() + 32 + (size_t)n * 460);
  char buf[560];
  for (uint8_t k = 0; k < n; k++) {
    int w = snprintf(buf, sizeof(buf), "%s\"%u\":", k ? "," : "", (unsigned)hueIdOf(s_lights[k].A, s_lights[k].PL));
    lightJson(s_lights[k], buf + w, sizeof(buf) - w);
    out += buf;
  }
}

static int findLight(int id) {
  const uint8_t n = loadLights();
  for (uint8_t k = 0; k < n; k++)
    if (hueIdOf(s_lights[k].A, s_lights[k].PL) == id) return k;
  return -1;
}

// "chiave": valore  (tollera spazi)
static const char* afterKey(const String& b, const char* key) {
  int i = b.indexOf(key);
  if (i < 0) return nullptr;
  const char* p = b.c_str() + i + strlen(key);
  while (*p == ' ' || *p == '\t' || *p == ':') p++;
  return p;
}

static int findBool(const String& b, const char* key) {
  const char* p = afterKey(b, key);
  if (!p) return -1;
  if (!strncmp(p, "true", 4)) return 1;
  if (!strncmp(p, "false", 5)) return 0;
  return -1;
}

static int findInt(const String& b, const char* key) {
  const char* p = afterKey(b, key);
  if (!p || *p < '0' || *p > '9') return -1;
  return atoi(p);
}

static void sendError(int id) {
  char buf[200];
  snprintf(buf, sizeof(buf),
           "[{\"error\":{\"type\":3,\"address\":\"/lights/%d\",\"description\":\"resource, /lights/%d, not available\"}}]",
           id, id);
  s_srv->send(200, "application/json", buf);
}

static void handleState(int k, const String& body) {
  const HueLight& L = s_lights[k];
  const int id = hueIdOf(L.A, L.PL);
  int on  = findBool(body, "\"on\"");
  int bri = findInt(body, "\"bri\"");
  if (bri > 254) bri = 254;
  int pct = -1;
  if (bri >= 0) { pct = (bri * 100 + 127) / 254; if (pct < 1) pct = 1; }
  if (on < 0 && bri < 0) {                         // niente di utile (colore, ecc.): ok e basta
    s_srv->send(200, "application/json", "[]");
    return;
  }
  if (s_cmd) s_cmd(L.A, L.PL, on, pct);

  const uint8_t i = (uint8_t)(id - 1);
  bool curOn = false; uint8_t curPct = 100;
  if (s_state) s_state(L.A, L.PL, curOn, curPct);
  s_ov[i].ms  = millis() | 1;
  s_ov[i].on  = (on == 0) ? false : true;
  s_ov[i].bri = (uint8_t)(bri >= 1 ? bri : (curPct * 254 + 50) / 100);
  if (s_ov[i].bri < 1) s_ov[i].bri = 1;

  char buf[200];
  int w = snprintf(buf, sizeof(buf), "[");
  if (on >= 0)
    w += snprintf(buf + w, sizeof(buf) - w, "{\"success\":{\"/lights/%d/state/on\":%s}}", id, on ? "true" : "false");
  if (bri >= 0)
    w += snprintf(buf + w, sizeof(buf) - w, "%s{\"success\":{\"/lights/%d/state/bri\":%d}}", on >= 0 ? "," : "", id, bri);
  snprintf(buf + w, sizeof(buf) - w, "]");
  s_srv->send(200, "application/json", buf);
}

bool hueHandle() {
  if (!s_srv) return false;
  const String uri = s_srv->uri();
  if (!uri.startsWith("/api")) return false;
  s_requests++;
  s_srv->client().setNoDelay(true);                 // niente attese di Nagle sull'ultimo pacchetto

  // corpo: JSON "grezzo" (arg "plain") oppure, se arriva come form, ricostruito dagli argomenti
  String body = s_srv->arg("plain");
  if (body.length() == 0)
    for (int i = 0; i < s_srv->args(); i++) body += s_srv->argName(i) + s_srv->arg(i);

  hueLog(true, "%s %.60s da %s%s%.30s", methodName(), uri.c_str(),
         s_srv->client().remoteIP().toString().c_str(), body.length() ? "  " : "", body.c_str());

  // 1) registrazione dell'Echo: POST /api {"devicetype":"..."}
  if (uri == "/api" || uri == "/api/") {
    s_srv->send(200, "application/json", "[{\"success\":{\"username\":\"scsesp32alexa0000000000000000000\"}}]");
    return true;
  }
  // configurazione senza utente (la chiedono le app Hue)
  if (uri == "/api/config" || uri == "/api/nouser/config") {
    String out;
    configJson(out);
    s_srv->send(200, "application/json", out);
    return true;
  }

  // 2) /api/<utente>[/...]
  const int slash = uri.indexOf('/', 5);
  const String rest = slash < 0 ? String("") : uri.substring(slash);   // "", "/lights", "/lights/5/state", ...
  if (rest.length() == 0 || rest == "/") {                             // stato completo del bridge
    String out = "{\"lights\":{";
    appendAllLights(out);
    out += "},\"groups\":{},\"config\":";
    configJson(out);
    out += ",\"schedules\":{},\"scenes\":{},\"rules\":{},\"sensors\":{},\"resourcelinks\":{}}";
    s_srv->send(200, "application/json", out);
    return true;
  }
  if (rest == "/config" || rest == "/config/") {
    String out;
    configJson(out);
    s_srv->send(200, "application/json", out);
    return true;
  }
  if (!rest.startsWith("/lights")) {                                   // gruppi, scene, ...: vuoto
    s_srv->send(200, "application/json", "{}");
    return true;
  }
  const String r2 = rest.substring(7);                                 // "", "/", "/5", "/5/state"
  if (r2.length() == 0 || r2 == "/") {
    String out = "{";
    appendAllLights(out);
    out += "}";
    s_srv->send(200, "application/json", out);
    return true;
  }
  const int id = r2.substring(1).toInt();
  const int k = findLight(id);
  if (k < 0) { sendError(id); return true; }
  if (r2.indexOf("/state") > 0 && body.length() > 0) {
    handleState(k, body);
    return true;
  }
  char buf[560];
  lightJson(s_lights[k], buf, sizeof(buf));
  s_srv->send(200, "application/json", buf);
  return true;
}

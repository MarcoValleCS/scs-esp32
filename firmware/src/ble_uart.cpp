// ============================================================================
//  SCS-ESP32 — trasporto BLE (Nordic UART Service)
//  Le callback BLE girano nel task Bluetooth, NON nel loop: qui si limitano a
//  copiare le righe ricevute in un piccolo buffer protetto da spinlock.
//  Il bus SCS viene comandato solo dal loop (main.cpp -> bleExec).
//
//  Sicurezza: accoppiamento con PIN statico (BLE_PASSKEY) + bonding; le
//  caratteristiche sono accessibili solo da un telefono accoppiato.
// ============================================================================
#include "ble_uart.h"

#if BLE_ENABLED

#include <string.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>
#include <BLESecurity.h>

#define NUS_SERVICE_UUID  "6E400001-B5A3-F393-E0A9-E50E24DCCA9E"
#define NUS_RX_UUID       "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"   // telefono -> ESP32 (write)
#define NUS_TX_UUID       "6E400003-B5A3-F393-E0A9-E50E24DCCA9E"   // ESP32 -> telefono (notify)

#define BLE_LINE_MAX  64
#define BLE_LINES     4

static BLEServer*         bleServer = nullptr;
static BLECharacteristic* bleTx     = nullptr;
static volatile bool      bleConn   = false;
static volatile bool      bleAdvRestart = false;
static volatile uint16_t  bleConnId = 0;
static uint32_t           bleDiscMs = 0;

// righe complete: scritte dal task BT, lette dal loop
static portMUX_TYPE bleMux = portMUX_INITIALIZER_UNLOCKED;
static char    bleLines[BLE_LINES][BLE_LINE_MAX];
static uint8_t bleHead = 0, bleCount = 0;

// riga in costruzione (usata solo dal task BT)
static char    bleAcc[BLE_LINE_MAX];
static uint8_t bleAccLen = 0;

static void pushAccLine() {
  if (bleAccLen == 0) return;
  portENTER_CRITICAL(&bleMux);
  if (bleCount < BLE_LINES) {                 // pieno: la riga viene scartata
    uint8_t slot = (uint8_t)((bleHead + bleCount) % BLE_LINES);
    memcpy(bleLines[slot], bleAcc, bleAccLen);
    bleLines[slot][bleAccLen] = 0;
    bleCount++;
  }
  portEXIT_CRITICAL(&bleMux);
  bleAccLen = 0;
}

class SrvCallbacks : public BLEServerCallbacks {
#if defined(CONFIG_NIMBLE_ENABLED)
  // ESP32-S3 (core 3.3+): stack NimBLE
  void onConnect(BLEServer* s, ble_gap_conn_desc* desc) override {
    (void)s;
    bleConnId = desc->conn_handle;
    bleConn = true;
    BLESecurity::startSecurity(desc->conn_handle);   // come sotto: chiede subito il PIN
  }
  void onDisconnect(BLEServer* s, ble_gap_conn_desc* desc) override {
    (void)s; (void)desc;
    bleConn = false;
    bleAdvRestart = true;
  }
#else
  // ESP32 classico: stack Bluedroid
  void onConnect(BLEServer* s, esp_ble_gatts_cb_param_t* param) override {
    (void)s;
    bleConnId = param->connect.conn_id;
    bleConn = true;
    // chiede subito cifratura con PIN: Android mostra la richiesta di accoppiamento
    // (se il telefono e' gia' accoppiato riusa le chiavi salvate, senza chiedere nulla)
    esp_ble_set_encryption(param->connect.remote_bda, ESP_BLE_SEC_ENCRYPT_MITM);
  }
  void onDisconnect(BLEServer* s, esp_ble_gatts_cb_param_t* param) override {
    (void)s; (void)param;
    bleConn = false;
    bleAdvRestart = true;                     // l'advertising riparte dal loop
  }
#endif
};

class RxCallbacks : public BLECharacteristicCallbacks {
  void onWrite(BLECharacteristic* c) override {
    auto v = c->getValue();                   // String (core 3.x) o std::string (core 2.x)
    const char* p = v.c_str();
    size_t n = v.length();
    bool sawEol = false;
    for (size_t i = 0; i < n; i++) {
      char ch = p[i];
      if (ch == '\r' || ch == '\n') { sawEol = true; pushAccLine(); continue; }
      if (bleAccLen < BLE_LINE_MAX - 1) bleAcc[bleAccLen++] = ch;
    }
    // app che non mandano il fine riga (es. nRF Connect): una scrittura = un comando
    if (!sawEol) pushAccLine();
  }
};

void bleBegin() {
  BLEDevice::init(BLE_NAME);

#if ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 3, 0)
  BLESecurity::setPassKey(true, BLE_PASSKEY);
  BLESecurity::setCapability(ESP_IO_CAP_OUT);              // il PIN lo "mostra" l'ESP32, lo digiti sul telefono
  BLESecurity::setAuthenticationMode(true, true, true);    // bonding + MITM + Secure Connections
#else
  BLESecurity* sec = new BLESecurity();
  sec->setStaticPIN(BLE_PASSKEY);
  sec->setAuthenticationMode(ESP_LE_AUTH_REQ_SC_MITM_BOND);
#endif

  bleServer = BLEDevice::createServer();
  bleServer->setCallbacks(new SrvCallbacks());

  BLEService* svc = bleServer->createService(NUS_SERVICE_UUID);

  bleTx = svc->createCharacteristic(NUS_TX_UUID, BLECharacteristic::PROPERTY_NOTIFY);
  bleTx->setAccessPermissions(ESP_GATT_PERM_READ_ENC_MITM);
  BLE2902* cccd = new BLE2902();
  cccd->setAccessPermissions(ESP_GATT_PERM_READ_ENC_MITM | ESP_GATT_PERM_WRITE_ENC_MITM);
  bleTx->addDescriptor(cccd);

  BLECharacteristic* rx = svc->createCharacteristic(
      NUS_RX_UUID, BLECharacteristic::PROPERTY_WRITE | BLECharacteristic::PROPERTY_WRITE_NR);
  rx->setAccessPermissions(ESP_GATT_PERM_WRITE_ENC_MITM);
  rx->setCallbacks(new RxCallbacks());

  svc->start();

  BLEAdvertising* adv = BLEDevice::getAdvertising();
  adv->addServiceUUID(NUS_SERVICE_UUID);
  adv->setScanResponse(true);
  // Default della libreria: un annuncio ogni 20-40 ms, che toglie molto tempo radio al
  // WiFi (stessa antenna): misurato 18-20 s per 5 kB di risposta HTTP ad Alexa.
  // Ogni 0,5-1 s il telefono trova la scheda lo stesso in un secondo o due.
  adv->setMinInterval(800);                   // x 0,625 ms = 500 ms
  adv->setMaxInterval(1600);                  // x 0,625 ms = 1 s
  BLEDevice::startAdvertising();

  Serial.printf("[BLE] pronto: nome \"%s\"\n", BLE_NAME);
  if (BLE_PASSKEY == 123456)
    Serial.println(F("[BLE] ATTENZIONE: PIN di default 123456, cambialo in config.h (BLE_PASSKEY)"));
}

void bleService() {
  // dopo una disconnessione aspetta un attimo e torna visibile al telefono
  if (bleAdvRestart) {
    if (bleDiscMs == 0) bleDiscMs = millis();
    if (millis() - bleDiscMs >= 300) {
      bleAdvRestart = false;
      bleDiscMs = 0;
      BLEDevice::startAdvertising();
      Serial.println(F("[BLE] telefono scollegato, di nuovo visibile"));
    }
  }
}

bool bleConnected() { return bleConn; }

bool blePollLine(char* out, size_t outSize) {
  bool got = false;
  portENTER_CRITICAL(&bleMux);
  if (bleCount > 0) {
    strlcpy(out, bleLines[bleHead], outSize);
    bleHead = (uint8_t)((bleHead + 1) % BLE_LINES);
    bleCount--;
    got = true;
  }
  portEXIT_CRITICAL(&bleMux);
  return got;
}

void bleSend(const char* text) {
  if (!bleConn || !bleTx || !text) return;
  size_t n = strlen(text);
  // pacchetti grandi quanto l'MTU negoziato dal telefono (minimo BLE: 20 byte)
  uint16_t mtu = bleServer->getPeerMTU(bleConnId);
  size_t chunk = (mtu > 23) ? (size_t)(mtu - 3) : 20;
  if (chunk > 180) chunk = 180;
  for (size_t off = 0; off < n; off += chunk) {
    size_t k = (n - off < chunk) ? (n - off) : chunk;
    bleTx->setValue((uint8_t*)(text + off), k);
    bleTx->notify();
    if (off + k < n) delay(8);                // lascia smaltire la coda del controller
  }
}

#else  // BLE_ENABLED == 0: funzioni vuote, nessun codice Bluetooth nel firmware

void bleBegin() {}
void bleService() {}
bool bleConnected() { return false; }
bool blePollLine(char*, size_t) { return false; }
void bleSend(const char*) {}

#endif

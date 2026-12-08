// ============================================================================
//  SCS-ESP32 — implementazione livello BUS SCS
//  Trame: A8 B1 B2 B3 B4 CK A3   (standard, CK = XOR B1..B4)
//         A8 B1..B8 CK A3        (estesa, 11 byte)
//  Nessun uso di task/code: il parser viene chiamato dal loop principale
//  (o internamente durante le attese di trasmissione).
//
//  Livello fisico (front-end v3): 9600 bit/s, 8N1, LSB per primo; un bit "0" e'
//  un impulso di ~34 us all'inizio del bit, un "1" e' bus a riposo. In ricezione
//  il front-end allunga gli impulsi e la UART legge i byte normalmente; in
//  trasmissione gli impulsi li genera txFrame() direttamente sul pin TX.
// ============================================================================
#include "scs.h"
#include <string.h>
#include "driver/gpio.h"
#include "esp_timer.h"

ScsBus::ScsBus() {}

void ScsBus::begin(HardwareSerial& port, int rxPin, int txPin) {
  _port = &port;
  _rxPin = rxPin;
  _txPin = txPin;
  pinMode(_rxPin, INPUT);
  _port->begin(SCS_BAUD, SERIAL_8N1, _rxPin, -1);   // UART solo in ricezione
#if SCS_RX_INVERT
  _port->setRxInvert(true);
#endif
  txSetup();
  _len = 0;
  _ackSeen = false;
  _blHead = _blTail = _blCount = 0;
}

void ScsBus::rebind(int rxPin, int txPin) {
  if (!_port) return;
  _port->end();
  if (_txPin >= 0 && _txPin != txPin) pinMode(_txPin, INPUT);   // il vecchio TX torna a riposo (pull-up)
  _rxPin = rxPin;
  _txPin = txPin;
  pinMode(_rxPin, INPUT);
  _port->begin(SCS_BAUD, SERIAL_8N1, _rxPin, -1);
#if SCS_RX_INVERT
  _port->setRxInvert(true);
#endif
  txSetup();
  _len = 0;
  _ackSeen = false;
  _blHead = _blTail = _blCount = 0;
}

// Pin TX: uscita a livello ALTO = riposo (front-end: Q2 acceso, carico spento).
void ScsBus::txSetup() {
  if (_txPin < 0) return;
#if SCS_TX_ENABLED
  gpio_set_level((gpio_num_t)_txPin, 1);   // prima il livello, poi l'uscita: niente impulsi spuri
  pinMode(_txPin, OUTPUT);
  digitalWrite(_txPin, HIGH);
#else
  pinMode(_txPin, INPUT);
#endif
}

// Trasmette i byte come impulsi SCS: per ogni bit "0" (start compreso) il pin TX
// va BASSO per SCS_TX_PULSE_US all'inizio del bit. Tempi assoluti dall'inizio
// della trama, a interrupt sospesi su questo core (~7,3 ms per 7 byte): WiFi e
// Bluetooth girano sull'altro core, la UART di ricezione tiene l'eco nella FIFO.
static portMUX_TYPE s_txMux = portMUX_INITIALIZER_UNLOCKED;

void ScsBus::txFrame(const uint8_t* f, uint8_t len) {
  const gpio_num_t pin = (gpio_num_t)_txPin;
  portENTER_CRITICAL(&s_txMux);
  const int64_t t0 = esp_timer_get_time() + 5;
  uint32_t bit = 0;
  for (uint8_t i = 0; i < len; i++) {
    const uint16_t w = (uint16_t)(((uint16_t)f[i] << 1) | 0x200);   // start(0), 8 dati, stop(1)
    for (uint8_t b = 0; b < 10; b++, bit++) {
      const int64_t ts = t0 + ((int64_t)bit * 625) / 6;             // 104,17 us per bit
      while (esp_timer_get_time() < ts) { }
      if (!((w >> b) & 1)) {
        gpio_set_level(pin, 0);                                      // bus caricato
        while (esp_timer_get_time() < ts + SCS_TX_PULSE_US) { }
        gpio_set_level(pin, 1);
      }
    }
  }
  const int64_t tend = t0 + ((int64_t)bit * 625) / 6;
  while (esp_timer_get_time() < tend) { }                            // fine dell'ultimo stop
  portEXIT_CRITICAL(&s_txMux);
}

uint8_t ScsBus::xorck(const uint8_t* p, uint8_t n) {
  uint8_t x = 0;
  for (uint8_t i = 0; i < n; i++) x ^= p[i];
  return x;
}

bool ScsBus::buildActuator(uint8_t A, uint8_t PL, uint8_t stato, uint8_t out[7]) {
  uint8_t addr = (uint8_t)(((A & 0x0F) << 4) | (PL & 0x0F));
  out[0] = 0xA8;
  out[1] = addr;
  out[2] = 0x00;
  out[3] = 0x12;
  out[4] = stato;
  out[5] = xorck(&out[1], 4);
  out[6] = 0xA3;
  return true;
}

uint8_t ScsBus::levelToCode(uint8_t pct) {
  // tabella osservata: 0x0D=10%, 0x1D=20%, ... 0x9D=100%
  static const uint8_t tbl[11] = { 0x01, 0x0D, 0x1D, 0x2D, 0x3D, 0x4D,
                                   0x5D, 0x6D, 0x7D, 0x8D, 0x9D };
  if (pct < 10)  pct = 10;
  if (pct > 100) pct = 100;
  return tbl[pct / 10];
}

int ScsBus::codeToLevel(uint8_t code) {
  if (code == 0x00) return -1;   // ON (100%)
  if (code == 0x01) return 0;    // OFF
  if ((code & 0x0F) == 0x0D) {   // livello dimming: 0x0D=10% ... 0x9D=100%
    uint8_t hi = (uint8_t)(code >> 4);
    return ((int)hi + 1) * 10;
  }
  return -2;                     // non e' uno stato "luce"
}

// ---------------------------------------------------------------------------
//  Parser (estrae al massimo UNA trama per chiamata)
// ---------------------------------------------------------------------------
bool ScsBus::parseOne(uint8_t* out, uint8_t& outLen) {
  if (!_port) return false;

  while (_port->available() > 0) {
    uint8_t b = (uint8_t)_port->read();
    _lastRxMs = millis();

    if (_tapOn) {
      if (_tapLen < sizeof(_tap)) _tap[_tapLen++] = b;
      _tapLastUs = micros();
    }

    // riscontro "isolato": byte 0xA5 fuori da una trama
    if (_len == 0 && b == 0xA5) _ackSeen = true;

    if (_len == 0 && b != 0xA8) { if (b != 0xA5) _rxGarbage++; continue; }   // A5 = riscontro, non errore

    if (_len < sizeof(_buf)) _buf[_len++] = b;

    if (_len >= 7 && _buf[6] == 0xA3) {
      // eco della nostra trasmissione, anche con checksum "sbagliato" (autotest del bus)
      if (_lastTxLen == 7 && (millis() - _lastTxMs) < 150 && memcmp(_buf, _lastTx, 7) == 0) {
        _len = 0;
        _echoCount++;
        continue;
      }
      if (xorck(&_buf[1], 4) == _buf[5]) {
        uint8_t n = _len;
        _len = 0;
        // eco della nostra stessa trama?
        if (_lastTxLen == n && (millis() - _lastTxMs) < 150 &&
            memcmp(_buf, _lastTx, n) == 0) {
          _echoCount++;
          continue;
        }
        // una trama "vera" che contiene 0xA5 vale come riscontro
        for (uint8_t k = 0; k < n; k++) {
          if (_buf[k] == 0xA5) { _ackSeen = true; break; }
        }
        memcpy(out, _buf, n);
        outLen = n;
        return true;
      }
      resync();
      continue;
    }

    if (_len >= 11) {
      if (_buf[10] == 0xA3 && xorck(&_buf[1], 8) == _buf[9]) {
        uint8_t n = _len;
        _len = 0;
        if (_lastTxLen == n && (millis() - _lastTxMs) < 150 &&
            memcmp(_buf, _lastTx, n) == 0) {
          _echoCount++;
          continue;
        }
        for (uint8_t k = 0; k < n; k++) {
          if (_buf[k] == 0xA5) { _ackSeen = true; break; }
        }
        memcpy(out, _buf, n);
        outLen = n;
        return true;
      }
      resync();
      continue;
    }
  }
  return false;
}

// Consegna i byte raccolti per `mon raw` dopo 4 ms senza nuovi byte (o a buffer pieno).
uint8_t ScsBus::takeTap(uint8_t* out, uint8_t max) {
  if (_tapLen == 0) return 0;
  if (_tapLen < sizeof(_tap) && (uint32_t)(micros() - _tapLastUs) < 4000) return 0;
  uint8_t n = _tapLen < max ? _tapLen : max;
  memcpy(out, _tap, n);
  _tapLen = 0;
  return n;
}

void ScsBus::flushRx() {
  if (!_port) return;
  while (_port->available() > 0) (void)_port->read();
  _len = 0;
  _ackSeen = false;
}

void ScsBus::resync() {
  _rxGarbage++;
  uint8_t i = 1;
  while (i < _len && _buf[i] != 0xA8) i++;
  if (i >= _len) { _len = 0; return; }
  memmove(_buf, _buf + i, _len - i);
  _len = (uint8_t)(_len - i);
}

void ScsBus::pushBacklog(const uint8_t* f, uint8_t n) {
  if (_blCount >= 4) return;                  // pieno: scarta
  if (n > sizeof(_blData[0])) n = sizeof(_blData[0]);
  memcpy(_blData[_blTail], f, n);
  _blLen[_blTail] = n;
  _blTail = (uint8_t)((_blTail + 1) & 3);
  _blCount++;
}

void ScsBus::collectDuringSend() {
  uint8_t t[12];
  uint8_t n;
  while (parseOne(t, n)) pushBacklog(t, n);
}

bool ScsBus::pollFrame(uint8_t* out, uint8_t& outLen) {
  if (_blCount > 0) {
    uint8_t n = _blLen[_blHead];
    memcpy(out, _blData[_blHead], n);
    outLen = n;
    _blHead = (uint8_t)((_blHead + 1) & 3);
    _blCount--;
    return true;
  }
  return parseOne(out, outLen);
}

// ---------------------------------------------------------------------------
//  Invio con CSMA + ripetizioni + ack
// ---------------------------------------------------------------------------
bool ScsBus::waitIdle(uint16_t idleMs, uint16_t maxWaitMs) {
  uint32_t t0 = millis();
  uint32_t lastActivity = millis();
  while ((millis() - t0) < maxWaitMs) {
    if (_port->available() > 0 || digitalRead(_rxPin) == LOW) {
      lastActivity = millis();
    }
    collectDuringSend();                     // non perdere trame estranee
    if ((millis() - lastActivity) >= idleMs) return true;
    delay(1);
  }
  return false;
}

bool ScsBus::send(const uint8_t* frame, uint8_t len, uint8_t repeats, uint16_t ackMs) {
  _lastAttempts = 0;
#if !SCS_TX_ENABLED
  (void)frame; (void)len; (void)repeats; (void)ackMs;
  return false;
#else
  if (len == 0 || len > sizeof(_lastTx)) return false;
  if (repeats == 0) repeats = 1;

  memcpy(_lastTx, frame, len);
  _lastTxLen = len;
  const uint32_t echo0 = _echoCount;
  _lastSendEchoed = false;

  for (uint8_t t = 0; t < repeats; t++) {
    if (t > 0) delay(SCS_RETRY_GAP_MS);
    if (!waitIdle(SCS_IDLE_BEFORE_TX_MS, SCS_MAX_WAIT_IDLE_MS)) {
      _lastAttempts = t;
      _lastSendEchoed = (_echoCount != echo0);
      return false;                          // bus troppo occupato
    }
    _ackSeen  = false;
    _lastTxMs = millis();
    txFrame(frame, len);

    uint32_t t0 = millis();
    while ((millis() - t0) < ackMs) {
      collectDuringSend();
      if (_ackSeen) {
        _lastAttempts = (uint8_t)(t + 1);
        _lastSendEchoed = (_echoCount != echo0);
        return true;
      }
      delay(1);
    }
    _lastAttempts = (uint8_t)(t + 1);
  }
  _lastSendEchoed = (_echoCount != echo0);
  return false;                              // nessun riscontro dopo tutti i tentativi
#endif
}

// ---------------------------------------------------------------------------
//  Interpretazione trame in arrivo
// ---------------------------------------------------------------------------
// Stato attuatore:  A8 B8 <addr> 12 <stato> CK A3
bool ScsBus::interpretStatus(const uint8_t* f, uint8_t len, uint8_t& addr, uint8_t& state) {
  if (len != 7 || f[0] != 0xA8 || f[1] != 0xB8 || f[3] != 0x12 || f[6] != 0xA3) return false;
  addr  = f[2];
  state = f[4];
  return true;
}

// Comando punto-punto (pulsante a muro -> attuatore):  A8 <addr> <mitt> 12 <stato> CK A3
// <addr> = (A<<4)|PL con A <= 10: i byte 0xB?/0xD?/0xE? sono stati, gruppi e trame speciali.
// <mitt> = indirizzo di chi invia: 00 per alcuni comandi, l'indirizzo del modulo per altri
// (nell'impianto reale i pulsanti mandano 40: "A8 42 40 12 00 10 A3"), quindi non si filtra.
bool ScsBus::interpretCommand(const uint8_t* f, uint8_t len, uint8_t& addr, uint8_t& state) {
  if (len != 7 || f[0] != 0xA8 || f[3] != 0x12 || f[6] != 0xA3) return false;
  if ((f[1] >> 4) > 0x0A || f[1] == 0x00) return false;
  addr  = f[1];
  state = f[4];
  return true;
}

// Temperatura:      A8 B4 <addr> ?? <t> CK A3     (t = decimi di grado)
bool ScsBus::interpretTemp(const uint8_t* f, uint8_t len, uint8_t& addr, int& deciC) {
  if (len != 7 || f[0] != 0xA8 || f[1] != 0xB4 || f[6] != 0xA3) return false;
  addr  = f[2];
  deciC = (int)f[4];
  return true;
}

// Campanello:       A8 91 <addr> 60 08 CK A3
bool ScsBus::interpretBell(const uint8_t* f, uint8_t len, uint8_t& addr) {
  if (len != 7 || f[0] != 0xA8 || f[1] != 0x91 || f[3] != 0x60 || f[4] != 0x08) return false;
  addr = f[2];
  return true;
}

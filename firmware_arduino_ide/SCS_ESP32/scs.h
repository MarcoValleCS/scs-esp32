// ============================================================================
//  SCS-ESP32 — livello BUS SCS: parser trame, comandi, invio con ack/retry
//  Versione "senza task/code": il servizio del bus avviene nel loop principale
//  (massima compatibilita' e nessuna dipendenza da FreeRTOS a runtime).
// ============================================================================
#pragma once

#include <Arduino.h>
#include "config.h"

class ScsBus {
public:
  ScsBus();

  void begin(HardwareSerial& port, int rxPin, int txPin);
  void rebind(int rxPin, int txPin);             // cambia pin UART a runtime (prove)
  int  rxPin() const { return _rxPin; }
  int  txPin() const { return _txPin; }

  // Restituisce true e copia in out[] la prossima trama valida ricevuta.
  // Le trame di eco della nostra stessa trasmissione vengono scartate.
  bool pollFrame(uint8_t* out, uint8_t& outLen);

  // Invia una trama: attende il bus libero, scrive, attende il riscontro 0xA5.
  // Ritorna true se il riscontro e' arrivato.
  bool send(const uint8_t* frame, uint8_t len, uint8_t repeats, uint16_t ackMs);

  // Svuota la ricezione (buffer UART e trama parziale): dopo `thr auto`, che
  // fa commutare il comparatore e genera byte spuri.
  void flushRx();

  // Diagnostica `mon raw`: copia di TUTTI i byte ricevuti (buoni e scartati),
  // consegnati a gruppi quando il bus resta fermo per qualche ms.
  void    setTap(bool on) { _tapOn = on; _tapLen = 0; }
  bool    tapOn() const   { return _tapOn; }
  uint8_t takeTap(uint8_t* out, uint8_t max);

  // Salute del collegamento: l'ultimo send() ha sentito la propria trasmissione?
  // (se no: filo TX, trasmettitore o ricezione guasti). E quando e' arrivato
  // l'ultimo byte dal bus (per fare i controlli solo a bus fermo).
  bool     lastSendEchoed() const { return _lastSendEchoed; }
  uint32_t lastRxMs()       const { return _lastRxMs; }

  uint32_t echoCount()    const { return _echoCount; }
  uint32_t garbageCount() const { return _rxGarbage; }
  uint8_t  lastAttempts() const { return _lastAttempts; }

  // ---- helper statici (usabili anche dal main) --------------------------
  static uint8_t xorck(const uint8_t* p, uint8_t n);

  // Trama comando attuatore: A8 (A<<4|PL) 00 12 <stato> CK A3
  static bool buildActuator(uint8_t A, uint8_t PL, uint8_t stato, uint8_t out[7]);

  static uint8_t levelToCode(uint8_t pct);   // 10..100 -> 0x0D..0x9D (snap al 10%)
  static int     codeToLevel(uint8_t code);  // -1 = ON, 0 = OFF, 10..100 = livello

  // Interpretazione trame in arrivo
  static bool interpretStatus(const uint8_t* f, uint8_t len, uint8_t& addr, uint8_t& state);
  static bool interpretCommand(const uint8_t* f, uint8_t len, uint8_t& addr, uint8_t& state);
  static bool interpretTemp  (const uint8_t* f, uint8_t len, uint8_t& addr, int& deciC);
  static bool interpretBell  (const uint8_t* f, uint8_t len, uint8_t& addr);

private:
  HardwareSerial* _port = nullptr;
  int _rxPin = -1;
  int _txPin = -1;

  uint8_t _buf[12];
  uint8_t _len = 0;

  volatile bool _ackSeen = false;

  uint8_t  _lastTx[11];
  uint8_t  _lastTxLen = 0;
  uint32_t _lastTxMs  = 0;

  uint32_t _echoCount = 0;
  uint32_t _rxGarbage = 0;

  bool     _lastSendEchoed = false;
  uint32_t _lastRxMs = 0;

  bool     _tapOn = false;
  uint8_t  _tap[48];
  uint8_t  _tapLen = 0;
  uint32_t _tapLastUs = 0;
  uint8_t  _lastAttempts = 0;

  // Piccolo backlog per le trame "estranee" ricevute mentre il loop trasmette.
  uint8_t _blData[4][12];
  uint8_t _blLen[4];
  uint8_t _blHead = 0, _blTail = 0, _blCount = 0;

  bool parseOne(uint8_t* out, uint8_t& outLen);
  void txSetup();
  void txFrame(const uint8_t* f, uint8_t len);
  void pushBacklog(const uint8_t* f, uint8_t n);
  void collectDuringSend();
  void resync();
  bool waitIdle(uint16_t idleMs, uint16_t maxWaitMs);
};

// ============================================================================
//  SCS-ESP32 — Bluetooth Low Energy: "porta seriale" senza fili verso il telefono
//  Servizio Nordic UART (NUS): lo stesso usato da app Android generiche come
//  "Serial Bluetooth Terminal" (Kai Morich) e "nRF Toolbox" (UART).
//  Qui c'e' solo il trasporto (righe di testo in/out): il significato dei
//  comandi e' in main.cpp (bleExec).
// ============================================================================
#pragma once

#include <Arduino.h>
#include "config.h"

void bleBegin();                              // avvia BLE + advertising (in setup)
void bleService();                            // da chiamare nel loop (riavvio advertising)
bool bleConnected();
bool blePollLine(char* out, size_t outSize);  // prossima riga ricevuta dal telefono
void bleSend(const char* text);               // invia testo al telefono (se collegato)

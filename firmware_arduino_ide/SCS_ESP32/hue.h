// ============================================================================
//  SCS-ESP32 — emulazione di un bridge Philips Hue per Alexa (solo rete locale)
//
//  Alexa ("Alexa, rileva i dispositivi") cerca i bridge Hue con SSDP (multicast
//  239.255.255.250:1900), legge /description.xml e poi usa la API REST Hue v1
//  sulla porta 80:  POST /api  ->  GET /api/<utente>/lights  ->
//  PUT /api/<utente>/lights/<id>/state {"on":true,"bri":254}.
//  Niente cloud, niente account, niente Home Assistant: basta un Echo nella
//  stessa rete WiFi. Le luci esposte e i comandi passano dalle callback.
// ============================================================================
#pragma once
#include <Arduino.h>
#include <WebServer.h>

struct HueLight {
  uint8_t     A, PL;
  bool        dimmable;
  const char* name;
};

// luci da esporre (riempie out[], ritorna quante)
typedef uint8_t (*HueListFn)(HueLight* out, uint8_t max);
// stato reale: on/off e livello 1..100 (100 per i relè)
typedef void (*HueStateFn)(uint8_t A, uint8_t PL, bool& on, uint8_t& pct);
// comando: on = -1 (non indicato) / 0 / 1, pct = -1 (non indicato) / 1..100
typedef void (*HueCmdFn)(uint8_t A, uint8_t PL, int on, int pct);

void    hueBegin(WebServer& srv, HueListFn list, HueStateFn state, HueCmdFn cmd);
void    hueLoop();            // nel loop: SSDP e (ri)avvio quando c'e' il WiFi
void    hueNetUp();           // WiFi (ri)collegato: riapre la presa SSDP al prossimo giro
// Identita' del bridge (bridgeid e identificativi delle luci): di norma il MAC della scheda.
// Con il MAC di una scheda sostituita Alexa ritrova lo stesso bridge e le stesse luci.
// nullptr = torna al MAC della scheda.
void    hueSetIdentity(const uint8_t* mac);
bool    hueHandle();          // da onNotFound(): true se era una richiesta Hue
bool    hueActive();          // SSDP in ascolto (WiFi collegato)
uint32_t hueSearches();       // ricerche SSDP a cui ha risposto (diagnostica)
uint32_t hueRequests();       // richieste API ricevute (diagnostica)
uint8_t hueIdOf(uint8_t A, uint8_t PL);   // id Hue di un indirizzo (stabile)
void    hueLogDump(String& out);          // registro: ricerche e richieste con l'IP (anche su /hue)

// ============================================================================
//  SCS-ESP32 — elenco dei dispositivi
//  Un unico elenco: quelli scritti in config.h (DEVICES[], fissi) piu' quelli
//  IMPARATI dal bus, cioe' gli indirizzi A/PL visti quando si preme un pulsante
//  a muro (trama di comando) o quando un attuatore risponde (trama di stato).
//  Gli imparati sono salvati in NVS: nome e tipo si cambiano da seriale,
//  Bluetooth o pagina web, e restano dopo il riavvio.
// ============================================================================
#pragma once

#include <Arduino.h>
#include "config.h"

#define DEV_LEARN_MAX  64          // dispositivi imparati al massimo
#define DEV_NAME_LEN   24          // nome: 23 caratteri + terminatore

enum { DEV_LUCE = 0, DEV_DIMMER = 1, DEV_TAPPARELLA = 2 };
enum { DEV_OBS_NONE = 0, DEV_OBS_NEW = 1, DEV_OBS_TYPE = 2 };

struct DevEntry {
  uint8_t A, PL;
  uint8_t type;                    // DEV_LUCE / DEV_DIMMER / DEV_TAPPARELLA
  bool    learned;                 // false = scritto in config.h (non modificabile)
  bool    manualType;              // tipo scelto a mano: l'apprendimento non lo cambia
  char    name[DEV_NAME_LEN];
};

void            devBegin();                          // carica config.h + NVS
uint8_t         devCount();
const DevEntry* devAt(uint8_t i);
int             devFind(uint8_t A, uint8_t PL);       // indice o -1
int             devFindByName(const char* name);      // senza distinzione maiuscole
const char*     devNameOf(uint8_t A, uint8_t PL);     // nullptr se sconosciuto
const char*     devTypeName(uint8_t type);            // "luce" / "dimmer" / "tapparella"
int             devParseType(const char* s);          // -> DEV_* o -1

// Una trama vista sul bus per l'indirizzo A/PL con questo codice di stato.
// weight: 2 = trama di stato dell'attuatore (prova forte), 1 = trama di comando.
// Ritorna DEV_OBS_NEW (imparato ora), DEV_OBS_TYPE (tipo aggiornato) o
// DEV_OBS_NONE; in *idx l'indice del dispositivo (se esiste).
int             devObserve(uint8_t A, uint8_t PL, uint8_t stato, uint8_t weight, int* idx);

// Ripristino da MQTT (discovery "retained" pubblicata da un'altra scheda con lo stesso id):
// aggiunge l'indirizzo se manca, oppure gli da' nome e tipo se ha ancora quelli automatici.
// Non salva: chiamare devSave() alla fine. Ritorna DEV_IMP_*.
enum { DEV_IMP_NONE = 0, DEV_IMP_ADDED = 1, DEV_IMP_UPDATED = 2 };
int             devImport(uint8_t A, uint8_t PL, uint8_t type, const char* name);
void            devSave();

bool            devRename(int i, const char* name);   // solo imparati
bool            devSetType(int i, uint8_t type);      // solo imparati
bool            devForget(int i);                     // solo imparati
uint8_t         devForgetAll();                       // -> quanti tolti
uint8_t         devLearnedCount();
void            devSetLearning(bool on);
bool            devLearning();

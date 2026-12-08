/* Servizio GATT del satellite: audio ADPCM in notifica + canale comandi. */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define PROTOCOL_VERSION 1

/* Satellite -> Home Assistant (notifiche sulla caratteristica CTRL) */
#define EVT_WAKE      0x01 /* [0x01, indice parola (0xFF = comando/tasto), probabilità] */
#define EVT_AUDIO_END 0x02 /* [0x02, motivo] */
#define EVT_HELLO     0x03 /* [0x03, protocollo, fw major, minor, patch] */

#define END_REQUESTED 0
#define END_TIMEOUT   1
#define END_BUTTON    2
#define END_NO_CLIENT 3

/* Home Assistant -> satellite (scritture sulla caratteristica CTRL) */
#define CMD_STOP_AUDIO  0x10
#define CMD_START_AUDIO 0x11
#define CMD_STATE       0x12 /* [0x12, stato LED] */

#define AUDIO_HEADER 4     /* seq, predittore int16, indice */
#define AUDIO_MAX_PAYLOAD 244

typedef void (*ble_cmd_cb_t)(const uint8_t *data, size_t len);

int ble_init(ble_cmd_cb_t cmd_cb);

/* Almeno una connessione è iscritta alle notifiche audio. */
bool ble_audio_ready(void);

/* Byte per pacchetto audio (header compreso) adatti all'MTU più piccolo. */
size_t ble_audio_payload(void);

/* Numero di connessioni aperte. */
int ble_connections(void);

/* Accoda un messaggio: l'ordine tra comandi e audio viene rispettato.
 * Restituisce -ENOMEM se la coda è piena. */
int ble_send_ctrl(const uint8_t *data, size_t len);
int ble_send_audio(const uint8_t *data, size_t len);

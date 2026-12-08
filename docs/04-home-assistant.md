# 04 — Integrazione: MQTT, REST e Home Assistant

## 1. Topic MQTT

Con `id` = identificativo impostato in `config.h` / CLI (default: `scscasa`):

| Topic | Direzione | Payload | Note |
|---|---|---|---|
| `scs/<id>/online` | ← ESP32 | `online` / `offline` | disponibilità (LWT), retained |
| `scs/<id>/set/<A>.<PL>` | → ESP32 | `ON`, `OFF`, `TOGGLE` | accende/spegne (qualsiasi indirizzo) |
| `scs/<id>/dim/<A>.<PL>` | → ESP32 | `0`…`255` | solo dimmer; `0` = spegni; scala 0–255 → 10–100% |
| `scs/<id>/state/<A>.<PL>` | ← ESP32 | `ON` / `OFF` | stato reale letto dal bus (trame `B8`), retained |
| `scs/<id>/brightness/<A>.<PL>` | ← ESP32 | `0`…`255` | solo dimmer, retained |
| `scs/<id>/cover/<A>.<PL>` | → ESP32 | `OPEN`, `CLOSE`, `STOP` | tapparelle (prima STOP, poi la direzione dopo 0,5 s) |
| `scs/<id>/shutter/<A>.<PL>` | ← ESP32 | `opening` / `closing` / `stopped` | stato tapparella letto dal bus, retained |
| `scs/<id>/button/<A>.<PL>` | ← ESP32 | `{"event_type":"on"}` | **pressione di un pulsante a muro**: `on`, `off`, `dim`, `up`, `down`, `stop`, più `double` se premuto 2 volte entro 0,8 s |
| `scs/<id>/raw/set` | → ESP32 | es. `A8 25 00 12 00 37 A3` | invio trama grezza (una volta) |
| `scs/<id>/thr` | ← ESP32 | `0`…`100` | **soglia del comparatore RX** (v2 e v3), retained |
| `scs/<id>/thr/set` | → ESP32 | `0`…`100` | regola la soglia (0 % = max sensibilità, 100 % = soglia max) |
| `scs/<id>/event/cmd` | ← ESP32 | es. `A=2 PL=5 ON ok=1 invii=1` | esito comando |
| `scs/<id>/event/temperatura` | ← ESP32 | es. `A=3 21.4C` | termosonde |
| `scs/<id>/event/campanello` | ← ESP32 | es. `A=2 PL=5` | citofono/campanello |
| `scs/<id>/frame` | ← ESP32 | es. `A8 B8 25 12 00 8F A3` | **tutte** le trame (se `MQTT_PUBLISH_FRAMES 1`) |

Nota: `<A>.<PL>` è la notazione decimale dell'indirizzo (es. A=2, PL=5 → `2.5`).

## 2. Auto-discovery Home Assistant (consigliata, attiva di default)

Dal firmware **0.13.0** i dispositivi si **imparano da soli**: quando premi un pulsante a muro,
l'ESP32 vede sul bus il comando e la risposta dell'attuatore, aggiunge l'indirizzo all'elenco (salvato
nella memoria della scheda) e pubblica subito la configurazione per Home Assistant. Il tipo si
riconosce dalle trame: **luce**, **dimmer** (se compaiono livelli) o **tapparella** (su/giù/stop).

1. Assicurati di avere l'integrazione **MQTT** configurata (broker = quello impostato nell'ESP32).
2. Premi i pulsanti a muro uno alla volta: in **Impostazioni → Dispositivi e servizi → MQTT →
   SCS Bridge** compaiono le entità, all'inizio con il nome `SCS 2.5`.
3. Rinominale dall'ESP32 (`name 2.5 Cucina` da seriale o Bluetooth, oppure "rinomina" nella pagina web)
   o direttamente in Home Assistant: le due cose sono indipendenti.
4. Per ogni dispositivo c'è anche un'entità **"… pulsante"** (tipo *event*): registra ogni pressione
   del pulsante a muro (`on`, `off`, `dim`, `up`, `down`, `stop`, `double`). I comandi mandati dall'ESP32
   **non** contano come pressioni. Funziona con entrambi i tipi di pulsante visti nell'impianto reale:
   - **comando separato** (es. luce 4.2): sul bus passa la trama `A8 42 40 12 00 …` e poi lo stato;
   - **pulsante integrato nell'attuatore** (es. luci 5.1, 4.5, 5.3): sul bus passa **solo** il nuovo
     stato. Dal firmware 0.14.0 un cambio di stato senza un comando nei 0,7 s precedenti diventa una
     pressione "locale". Limiti: niente `stop` locale per le tapparelle (lo manda anche il fine
     corsa) e, dopo un riavvio, il primo stato di ogni indirizzo conta sempre come pressione.

   Esempio di automazione (doppia pressione = spegni tutto); l'`entity_id`
   esatto lo trovi nella scheda dell'entità (nasce dal primo nome, es. `event.scs_bridge_scs_2_5_pulsante`):
   ```yaml
   triggers:
     - trigger: state                      # ogni pressione cambia lo stato (data e ora)
       entity_id: event.scs_bridge_scs_2_5_pulsante
   conditions:
     - condition: state
       entity_id: event.scs_bridge_scs_2_5_pulsante
       attribute: event_type
       state: double
   actions:
     - action: light.turn_off
       target: { entity_id: all }
   ```
5. Se un tipo è stato riconosciuto male: `type 3.1 dimmer` (o `luce`, `tapparella`). Per togliere un
   dispositivo: `forget 3.1` (sparisce anche da Home Assistant). Quando hai censito tutto puoi
   fermare l'apprendimento con `learn off` (si salva da solo; i pulsanti continuano a generare eventi).
6. Le voci scritte a mano in `DEVICES[]` di `config.h` restano possibili (vincono sugli imparati);
   `type=1` dimmer, `type=2` tapparella.
7. Lo stato mostrato è quello **reale** letto dal bus (trame `B8`): non è "ottimistico".
8. C'è anche l'entità **"Soglia bus RX"** (tipo *number*): regola la soglia di ricezione
   **0–100 %** (0 % = massima sensibilità). Da CLI: `thr auto` la tara da sola, `thr 50` la imposta.
9. Dal firmware **0.16.0**, tra le entità diagnostiche:
   - **"Bus SCS"** (*connettività*): **Connesso** se la scheda riceve il bus e sente le proprie
     trasmissioni, **Disconnesso** se c'è un problema;
   - **"Bus SCS diagnosi"**: il motivo a parole (es. "la scheda non riceve il bus: controlla i fili
     3V3, GND, THR e RX tra A6 e scheda").

   La ricezione si controlla ogni minuto a bus fermo, senza trasmettere nulla; la trasmissione a
   ogni comando. È nato da un caso reale: un filo jumper staccato faceva restare due luci "accese"
   in Alexa e Home Assistant. Esempio di notifica:
   ```yaml
   triggers:
     - trigger: state
       entity_id: binary_sensor.scs_bridge_bus_scs
       to: "off"
       for: "00:02:00"
   actions:
     - action: notify.notify
       data:
         message: "Bus SCS: {{ states('sensor.scs_bridge_bus_scs_diagnosi') }}"
   ```

![Le luci SCS in Home Assistant](img/home_assistant_luci.png)

*Le luci SCS nella dashboard "Luci" di Home Assistant. I nomi delle stanze sono quelli
dell'impianto di prova.*

## 3. Configurazione manuale (alternativa, senza discovery)

Vedi `homeassistant/esempi_home_assistant.yaml`: contiene una `mqtt light` completa e alcune automazioni
pronte da adattare.

## 4. API REST (per script, Node-RED, ecc.)

| Endpoint | Metodo | Esempio | Effetto |
|---|---|---|---|
| `/` | GET | `http://<ip>/` | pagina web di comando + monitor |
| `/api/state` | GET | | JSON con tutti i dispositivi (nome, tipo, imparato sì/no, stato) |
| `/api/send` | GET | `/api/send?addr=2.5&act=on` | azioni: `on`, `off`, `toggle`, `dim` (+`&level=40`), `su`, `giu`, `stop` |
| `/api/name` | GET | `/api/name?addr=2.5&name=Cucina` | rinomina un dispositivo |
| `/api/raw` | GET | `/api/raw?hex=A8%2025%2000%2012%2000%2037%20A3` | trama grezza |
| `/api/monitor` | GET | | ultime righe del monitor bus (testo) |
| `/api/monitor_on` | GET | | attiva/disattiva log trame su seriale |

Esempi:

```bash
curl "http://192.168.1.60/api/send?addr=2.5&act=on"
curl "http://192.168.1.60/api/send?addr=3.1&act=dim&level=40"
curl "http://192.168.1.60/api/raw?hex=A8%2025%2000%2012%2000%2037%20A3"
```

## 5. CLI seriale (115200)

```
help                                 elenco comandi
list                                 dispositivi (imparati + config.h) e stato
name <A.PL> <nome>                   rinomina (es. name 2.5 Cucina)
type <A.PL> luce|dimmer|tapparella   corregge il tipo
forget <A.PL> | forget all           dimentica dispositivi imparati
learn [on|off]                       apprendimento automatico dal bus
send <A> <PL> on|off|toggle|dim [n]|su|giu|stop   comando
raw <HEX...>                         trama grezza (una volta)
mon on|off|raw                       mostra trame sul monitor (raw: anche i byte grezzi)
frames [clear]                       trame diverse viste sul bus, con conteggio
thr [<0..100> | auto]                soglia di ricezione
bustest                              controlla subito ricezione e trasmissione (filo staccato?)
hue                                  Alexa: bridge Hue, luci esposte e registro
ble [on|off]                         Bluetooth (spento = WiFi piu' veloce: consigliato con Alexa)
bus                                  misura livelli bus (ADC)
stat                                 contatori (echo, garbage, eventi persi)
wifi scan                            reti WiFi visibili (l'ESP32 vede solo le 2,4 GHz)
wifi <rete> [password]               salva e si collega subito ("rete con spazi" tra virgolette)
wifipass <password>                  solo la password WiFi (anche con spazi)
mqtt <host> [porta] [utente] [pass]  salva e si collega subito al broker
mqttpass <password>                  solo la password MQTT
                                     (dal 0.14.2 non servono piu' save + reboot; gli errori
                                     dicono il motivo: rete non trovata, password sbagliata...)
id <nome>                            identificativo MQTT
save / reboot                        salva in NVS / riavvia
```

## 6. Scenari d'uso tipici

- **Alexa**: più semplice senza Home Assistant, con il bridge Hue della scheda (`docs/10-alexa.md`).
  In alternativa Home Assistant Cloud espone le entità luce create dall'auto-discovery.
- **Accendi al tramonto**: automazione HA sull'entità `light.luce_sala` (vedi yaml di esempio).
- **Spegni tutto**: automazione che chiama `light.turn_off` su un gruppo o invia a un indirizzo di gruppo
  (con `raw`, se il tuo impianto usa scenari di gruppo).
- **Notifica campanello**: trigger sul topic `scs/<id>/event/campanello`.
- **Spegni quando esci**: trigger su `person`/`device_tracker` di HA.

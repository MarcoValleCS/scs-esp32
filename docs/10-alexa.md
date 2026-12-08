# 10 — Comandi vocali con Alexa (bridge Hue emulato, senza cloud)

Dal firmware **0.15.0** (consigliato **0.16.1** o successivo) la scheda si presenta ad Alexa come un **bridge Philips Hue**: un Echo nella
stessa rete WiFi la trova da solo e vede le luci SCS come lampadine Hue. Niente skill, niente
account, niente abbonamento, e **non serve Home Assistant** (funziona anche a telefono spento).

## 1. Prima di cominciare

- La scheda deve essere collegata al WiFi (`stat` → `ip=192.168.…`). È la **stessa rete** dell'Echo.
- **Dai un nome a ogni luce** con `name` (seriale o Bluetooth), perché è il nome che userai con Alexa:
  ```
  name 5.1 camera
  name 1.9 cucina
  ```
  `hue` mostra le luci esposte ad Alexa, con i nomi. Le **tapparelle non** vengono esposte.
- Evita nomi uguali o simili a quelli di altri dispositivi Alexa (es. due "cucina").

## 2. Rilevamento

1. Dì **"Alexa, rileva i dispositivi"** (oppure: app Alexa → Dispositivi → **+** → Aggiungi
   dispositivo → **Altro** → Rileva dispositivi).
2. Dopo ~45 s Alexa dice quanti dispositivi ha trovato: compaiono come **luci** Philips.
3. Sulla seriale `hue` mostra quante ricerche dell'Echo hanno avuto risposta e quante richieste
   sono arrivate: se dopo il rilevamento sono ancora 0, l'Echo non vede la scheda (vedi §5).

![Le luci SCS nell'app Alexa](img/alexa_dispositivi.png)

*Le luci SCS nell'app Alexa dopo il rilevamento del bridge. I nomi delle stanze sono quelli
dell'impianto di prova; con `name` puoi dare quelli che preferisci.*

## 3. Comandi

| Frase | Effetto |
|---|---|
| "Alexa, accendi camera" / "spegni camera" | ON / OFF |
| "Alexa, imposta sala al 40 %" | dimmer al 40 % (le luci normali si accendono e basta) |
| "Alexa, spegni tutte le luci" | tutte le luci SCS (e le altre luci di Alexa) |

Per comandare **una stanza** con una frase sola: app Alexa → Dispositivi → **+** → **Aggiungi
gruppo** (es. "Notte" con camera, matrimoniale, padronale) → "Alexa, spegni notte". Se metti
anche l'Echo nel gruppo, in quella stanza basta "Alexa, spegni la luce".

Sul monitor seriale ogni comando di Alexa compare come `[ALEXA] camera (5.1): accendi`, seguito
dalla riga `[CMD]` del bus e dallo `STATO` dell'attuatore.

## 4. Quando cambi qualcosa

- **Nome cambiato** con `name`: rinominala anche nell'app Alexa, oppure elimina il dispositivo
  dall'app e rifai "rileva i dispositivi" (l'Echo ricorda i nomi del primo rilevamento).
- **Nuova luce imparata**: "Alexa, rileva i dispositivi".
- Gli **id** delle luci dipendono solo dall'indirizzo A/PL (`hue` li mostra): riavvii, `forget` di
  altre luci o nuovi apprendimenti non scambiano le luci in Alexa.

## 5. Se Alexa non trova niente (o solo una parte)

Prima di tutto apri **`http://<ip-scheda>/hue`** dal telefono o dal PC: è il registro del bridge,
con l'IP di chi cerca e cosa chiede. Durante un rilevamento riuscito l'Echo fa, in ordine:
ricerca SSDP → `description.xml` → `POST /api` (registrazione) → `GET …/lights` → `GET …/lights/<id>`
per ogni luce.

| Cosa vedi nel registro | Causa | Cosa fare |
|---|---|---|
| nessuna riga dall'IP dell'Echo | Echo su un'altra rete (ospiti, altro router) o multicast non inoltrato | stessa rete/sottorete; sulla FRITZ!Box lascia attivo il multicast; riprova 2–3 volte |
| l'Echo chiede `…/lights` più volte e non aggiunge nulla | risposte troppo lente: col **Bluetooth acceso** il WiFi della scheda è in risparmio energetico (misurato: ping medio 730 ms, elenco luci fino a 20 s e a volte troncato) | **`ble off`** (WiFi senza risparmio: ping medio 230 ms, elenco completo in 0,1–1,5 s) |
| l'Echo legge tutte le luci ma ne aggiunge **una sola** | firmware < 0.15.3: tutte le luci avevano lo stesso "indirizzo di lampadina" nel `uniqueid` e Alexa le considerava una lampadina sola | aggiorna; nell'app Alexa elimina la luce già trovata e rifai il rilevamento |
| le luci già note funzionano, ma un nuovo rilevamento non trova nulla e **"risposte SSDP" resta fermo** | firmware < 0.16.1: un annuncio di rete oltre 599 byte bloccava per sempre la presa SSDP (caso reale del 2/12/2026) | aggiorna alla 0.16.1; nel frattempo togli e ridai alimentazione alla scheda e fai subito il rilevamento |
| nessuna richiesta da nessuno | scheda non in rete | `stat` → deve esserci `ip=` e `collegato` |
| Echo molto vecchio (1ª generazione) | non usa i bridge Hue locali | Home Assistant Cloud (`docs/04-home-assistant-scs.md`) |

Altro controllo dal PC: `http://<ip-scheda>/description.xml` deve mostrare "SCS Bridge", e
`http://<ip-scheda>/api/x/lights` l'elenco delle luci in JSON.

**Bluetooth e WiFi.** La radio dell'ESP32 è una sola: con il Bluetooth acceso il WiFi deve stare
in risparmio energetico. Se il telefono via Bluetooth non ti serve (Alexa, Home Assistant e pagina
web fanno le stesse cose) lascia `ble off`; `ble on` lo riaccende (la scheda si riavvia).

## 6. Sicurezza

Come la pagina web, la API Hue **non ha password**: chi è sulla tua rete WiFi può accendere e
spegnere le luci. Non esporre la porta 80 della scheda su Internet. Per togliere la funzione:
`HUE_ENABLED 0` in `config.h`.

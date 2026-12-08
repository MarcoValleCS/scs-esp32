# Sicurezza

## Come segnalare un problema

**Non aprire una issue pubblica** per un problema di sicurezza. Usa la scheda **Security →
Report a vulnerability** del repository GitHub (private vulnerability reporting) e descrivi:

- cosa succede e perché è un problema;
- come riprodurlo (scheda, firmware, configurazione, comandi);
- l'impatto che immagini;
- una possibile correzione, se ce l'hai.

Se il private reporting non è disponibile, apri una issue **senza dettagli tecnici** chiedendo un
contatto privato. Il progetto è amatoriale e senza tempi di risposta garantiti, ma le segnalazioni
verranno lette.

## Versioni supportate

| Versione | Supporto |
|---|---|
| **0.17.x** (attuale) | correzioni di sicurezza |
| 0.16.x e precedenti | non supportate: aggiorna all'ultima versione |

## Modello di sicurezza

Il progetto è pensato per una **rete domestica fiduciosa**. Non è un prodotto certificato e non è
progettato per essere esposto direttamente a Internet.

- **Pagina web, API REST e API Hue non hanno autenticazione.** Chi è nella stessa rete può leggere gli
  stati e comandare le luci. La porta 80 è usata sia dalla pagina web sia dal bridge Hue.
- **MQTT** usa le credenziali configurate nel firmware; se il broker è raggiungibile da altre reti,
  usa un utente dedicato, una password forte e, se possibile, TLS sul broker.
- **Bluetooth LE** usa un PIN (`BLE_PASSKEY`, default `123456`) per l'accoppiamento. Cambialo prima
  dell'uso. Un solo telefono alla volta può collegarsi.
- **Nessun cloud**: il firmware non contatta servizi esterni. Alexa funziona in rete locale con il
  bridge Hue emulato; Home Assistant usa il broker MQTT configurato.
- **Credenziali in NVS**: WiFi e MQTT sono salvati nella memoria non volatile dell'ESP32 e possono
  essere letti da chi ha accesso fisico alla scheda e alla porta seriale. Non riutilizzare password
  importanti.
- **Aggiornamenti**: non c'è OTA. Il firmware si carica da USB; verifica la provenienza dei file.

## Raccomandazioni

1. Tieni la scheda su una rete WiFi separata (VLAN o rete ospiti) e **non aprire porte sul router**.
2. Cambia `BLE_PASSKEY` e, se non usi il Bluetooth, lascialo spento (`ble off`).
3. Usa un utente MQTT dedicato con permessi limitati ai topic `scs/...`.
4. Se il broker MQTT è condiviso, abilita TLS e verifica il certificato.
5. Non pubblicare screenshot con IP, SSID, password o token.
6. Ricorda che il bus SCS è a bassa tensione ma nel quadro c'è la **230 V**: per gli interventi
   elettrici rivolgiti a una persona qualificata.

## Cosa non è un problema di sicurezza

- La soglia `thr` o la taratura del comparatore: sono impostazioni funzionali, non vulnerabilità.
- La mancanza di OTA e di cloud: sono scelte di progetto.
- Il fatto che un dispositivo nella stessa rete possa comandare le luci: è il modello d'uso previsto;
  se ti serve isolamento, usa una rete separata.

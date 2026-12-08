# 11 — Home Assistant OS su un vecchio portatile (esempio: dal telefono a un HP Envy 15)

Obiettivo: Home Assistant OS installato direttamente sul portatile (i7-5500U, 16 GB, SSD), che
diventa un piccolo server dedicato: coperchio chiuso, sempre in carica, niente Windows. Con il
backup del telefono si ritrovano utenti, integrazioni (Alexa Devices, Spotify, MQTT…) e impostazioni.

> ⚠️ L'installazione **cancella tutto il disco del portatile** (Windows compreso). Salva prima i
> file che ti servono.

Serve: una chiavetta USB da almeno **8 GB**, oppure da **4 GB** con la variante SystemRescue
(verrà cancellata), il caricatore del portatile, meglio
un **cavo di rete** fino al router.

---

## 1. Backup del Home Assistant attuale (telefono)

1. Home Assistant → **Impostazioni → Sistema → Backup**.
2. Se è il primo backup, la procedura guidata crea una **chiave di crittografia**: **salvala**
   (scaricala o scrivila). Senza chiave il backup non si può ripristinare.
3. **Backup ora** → backup completo → al termine, dal menu del backup, **Scarica** il file `.tar`
   sul PC.

## 2. Chiavetta con Ubuntu "live"

Sul PC Windows:
1. Scarica **Ubuntu Desktop** (immagine `.iso`) da ubuntu.com.
2. Scarica **Rufus** (rufus.ie) e scrivi l'`.iso` sulla chiavetta (schema partizione **GPT**,
   sistema di destinazione **UEFI**).
3. Scarica anche l'immagine di Home Assistant OS per PC: dalla pagina delle release di
   `github.com/home-assistant/operating-system` il file **`haos_generic-x86-64-<versione>.img.xz`**,
   e copialo sulla chiavetta (o su una seconda chiavetta).

## 3. BIOS del portatile

All'accensione premi ripetutamente **F10** (oppure **Esc** → menu):
- **Boot mode: UEFI** (niente "Legacy"/CSM);
- **Secure Boot: disattivato**;
- se c'è, **Virtualization (VT-x): attivo** (non indispensabile);
- se c'è un'opzione tipo **"Battery Care / limite di carica"**: attivala (batteria sempre in carica).

## 4. Scrivere Home Assistant OS sull'SSD interno

1. Avvia il portatile dalla chiavetta (**F9** = menu di avvio) → **Prova Ubuntu** (senza installare).
2. Apri l'app **Dischi**, seleziona il **disco interno** (l'SSD, *non* la chiavetta!).
3. Menu ⋮ → **Ripristina immagine disco…** → scegli il file `haos_generic-x86-64-….img.xz` →
   **Avvia ripristino** → conferma.
4. A fine scrittura spegni, **togli la chiavetta**, collega il **cavo di rete** e accendi.
5. Dopo qualche minuto sullo schermo compare il banner di Home Assistant con l'indirizzo
   (es. `http://192.168.8.xxx:8123`). Annotalo.

### Variante usata: Home Assistant OS su chiavetta + dati sull'SSD

Invece dei punti 2 e 4 si può scrivere l'immagine `haos_generic-x86-64` direttamente su una
chiavetta (balenaEtcher o Rufus) e **avviare il portatile da lì**. Con una chiavetta piccola (4 GB)
lo scaricamento di Home Assistant si blocca (~70 %): i dati vanno spostati **sull'SSD interno
subito, al primo avvio**, prima di tutto il resto. Dal prompt `ha >`:

```
os datadisk list            # mostra i dischi candidati, es. /dev/sda (l'SSD)
os datadisk move /dev/sda   # il nome è obbligatorio; l'SSD viene cancellato
host reboot                 # se non si riavvia da solo
```

(Più avanti, a sistema avviato, si può fare anche da **Impostazioni → Sistema → Archiviazione → ⋮ →
Sposta disco dati**.)

Cose normali dopo lo spostamento:
- **La chiavetta deve restare sempre inserita.** Sull'SSD c'è solo la partizione dei dati: avvio e
  sistema restano sulla chiavetta. Senza chiavetta il BIOS dice "nessun dispositivo avviabile" e
  Home Assistant non parte. Sulla chiavetta si scrive di rado (solo gli aggiornamenti), quindi non
  si consuma.
- `os datadisk list` risponde `devices []`: elenca solo i dischi su cui si *potrebbe* spostare, e
  l'SSD ormai è già in uso. Per controllare: `os info` → riga `data_disk` (deve indicare l'SSD) e
  `host info` → `disk_total` (deve essere la dimensione dell'SSD, non della chiavetta).

Nel BIOS: UEFI, Secure Boot disattivato, **avvio da USB per primo**, così dopo un riavvio o una
mancanza di corrente riparte da solo dalla chiavetta. Per fare a meno della chiavetta bisogna
invece scrivere Home Assistant OS direttamente sull'SSD: vedi la variante qui sotto.

### Variante senza chiavetta, con una chiavetta da 4 GB (SystemRescue)

Ubuntu non entra in 4 GB; **SystemRescue** (Linux "live" da ~1,4 GB) sì, e ci sta anche l'immagine
di Home Assistant OS. Così l'SSD si scrive dal portatile stesso, senza adattatori e senza rete.

Sul PC Windows:
1. Servono `systemrescue-<versione>-amd64.iso` (system-rescue.org), **Rufus** (rufus.ie, la
   versione "portatile" va bene) e `haos_generic-x86-64-<versione>.img.xz`.
2. Rufus: **Dispositivo** = la chiavetta → **Seleziona** l'`.iso` di SystemRescue → schema
   **GPT**, destinazione **UEFI** → **Avvia**. Se chiede la modalità, scegli **"Scrivi in modalità
   immagine ISO"** (non DD): così la chiavetta resta scrivibile da Windows.
3. Copia il file `haos_generic-x86-64-….img.xz` **sulla chiavetta** (Esplora file), poi
   "Rimuovi in modo sicuro".

Sul portatile:
4. Chiavetta inserita, accendi, **F9** → avvio dalla chiavetta (voce UEFI) → prima voce del menu
   ("Boot SystemRescue using default options"). Dopo un po' compare `[root@sysrescue ~]#`.
5. Scrivi (la tastiera parte in americano: `loadkeys it` la mette in italiano):
   ```
   loadkeys it
   lsblk -o NAME,SIZE,TRAN,MODEL
   ```
   L'SSD è la riga con `TRAN` = **sata** (o **nvme**) e la sua capienza, es. `sda 238,5G sata`;
   la chiavetta è quella con **usb**. **Controlla bene**: il disco scelto viene cancellato.
6. Scrivi Home Assistant OS sull'SSD (al posto di `sda` metti il nome trovato al punto 5):
   ```
   ls /run/archiso/bootmnt
   xzcat /run/archiso/bootmnt/haos*.img.xz | dd of=/dev/sda bs=4M status=progress conv=fsync
   ```
   Il primo comando deve mostrare il file `haos_…img.xz`. La scrittura dura qualche minuto e
   finisce con una riga "… copied". Poi `poweroff`.
7. **Togli la chiavetta** e accendi: parte Home Assistant OS dall'SSD. Al primo avvio è
   un'installazione nuova, quindi la rete WiFi va reimpostata dal prompt `ha >`:
   ```
   network update wlo1 --ipv4-method auto --wifi-mode infrastructure --wifi-auth wpa-psk --wifi-ssid "NOME RETE" --wifi-psk "PASSWORD"
   network info
   ```
   (con il cavo di rete non serve). Poi si prosegue dal punto 5 (ripristino del backup).
8. Nel BIOS, se dice ancora "nessun dispositivo avviabile": F10 → opzioni di avvio → modalità
   UEFI, Secure Boot disattivato, SSD abilitato e primo nell'ordine.

## 5. Ripristino del backup

1. Da un altro dispositivo apri `http://homeassistant.local:8123` (oppure l'indirizzo annotato).
2. Al primo avvio scegli **"Ripristina da backup"** → carica il `.tar` → inserisci la **chiave**.
3. Attendi il riavvio: ritrovi utenti, dashboard e integrazioni.

## 6. Broker MQTT e scheda SCS

1. **Impostazioni → Applicazioni** (nelle versioni precedenti "Componenti aggiuntivi") → **Installa
   app → Mosquitto broker** → Installa → Avvia
   (attiva "Avvio automatico").
2. Utente MQTT: nella scheda **Configurazione** dell'app aggiungi in *logins*
   un utente (es. `scs`) con la sua password (oppure usa un utente di Home Assistant: Mosquitto li accetta).
3. L'integrazione MQTT ripristinata punta a `localhost:1883`: funziona anche qui. Se segnala errori,
   riconfigurala con broker `core-mosquitto`, porta 1883, utente `scs`.
4. Sulla **scheda SCS**, dal monitor seriale:
   ```
   mqtt <IP del portatile> 1883 scs
   mqttpass <password MQTT>
   ```
   `stat` deve mostrare `mqtt=ok`; in Home Assistant le luci tornano disponibili.
5. Nel router: **indirizzo fisso** (prenotazione DHCP) per il portatile.

Il bridge per Alexa (luci Hue) **non dipende da Home Assistant**: funziona anche durante il trasloco.

## 7. Coperchio chiuso e uso da server

- Home Assistant OS non ha un desktop: lo schermo non serve. **Chiudi il coperchio e verifica**
  che Home Assistant risponda ancora dopo qualche minuto (non deve andare in sospensione).
- Superficie rigida, prese d'aria libere: chiuso scalda un po' di più.
- Sempre in carica: la batteria fa da piccolo gruppo di continuità.
- Consumo atteso: ~10–15 W. La GeForce non viene usata.

## 8. Dopo il trasloco

- Sul telefono: `~/stop-homeassistant.sh` in Termux (ferma Home Assistant e Mosquitto). Il
  telefono torna libero.
- Ora sono disponibili le **applicazioni** (HACS, Music Assistant per raggruppare Echo e
  Sonos, backup automatici su disco o cloud).

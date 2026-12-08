# 15 — Pubblicare e mantenere il repository su GitHub

Questa guida è per chi mantiene il progetto o vuole pubblicarne un fork. Il repository è già
predisposto: README italiano e inglese, licenze, documentazione, CI, template per issue e pull
request.

## 1. Nome, descrizione e argomenti

**Nome consigliato: `scs-esp32`.**

- È lo stesso nome del firmware (`FW_NAME "SCS-ESP32"`), del dispositivo Bluetooth e della cartella
  del progetto: non ci sono da spiegare due nomi diversi.
- È corto e neutro: non usa marchi nel nome del repository.
- La ricerca GitHub trova comunque "BTicino", "SCS" e "MyHOME" perché compaiono nella descrizione,
  nei topic e nel README.

Alternative, se preferisci un altro taglio:

| Nome | Quando ha senso |
|---|---|
| `bticino-scs-esp32` | massima ricercabilità per chi cerca "BTicino SCS ESP32" |
| `scs-fe1` | se vuoi mettere in primo piano la PCB |
| `scs-bus-bridge` | se il progetto viene percepito come "ponte" tra bus e rete |
| `scs2mqtt` | se l'integrazione MQTT/Home Assistant è il punto principale |

**Descrizione GitHub** (max 350 caratteri):

> Luci BTicino/Legrand SCS su ESP32 senza gateway: PCB open hardware SCS-FE1 v3, firmware con
> MQTT/Home Assistant, Alexa locale (bridge Hue) e Bluetooth. Provato su KinCony KC868-A6 e Seeed
> XIAO ESP32S3.

**Descrizione in inglese** (per la versione inglese del README o per la pagina del repository):

> BTicino/Legrand SCS lights on ESP32 without a gateway: SCS-FE1 v3 open-hardware PCB,
> MQTT/Home Assistant firmware, local Alexa (Hue bridge) and BLE. Tested with KinCony KC868-A6 and
> Seeed XIAO ESP32S3.

**Topic consigliati** (massimo 20, minuscole, con trattini):

`bticino` · `legrand` · `scs` · `bus-scs` · `myhome` · `esp32` · `esp32-s3` · `xiao-esp32s3` ·
`kincony` · `home-assistant` · `mqtt` · `alexa` · `philips-hue` · `open-hardware` · `kicad` ·
`jlcpcb` · `platformio` · `home-automation` · `diy` · `italian`

## 2. Creare il repository e fare il primo push

### Preparazione locale

```bash
cd scs-esp32
git init -b main
git config user.name "Nome Cognome"
git config user.email "email@example.com"
git add .
git commit -m "SCS-ESP32 0.17.5: PCB SCS-FE1 v3, firmware, Home Assistant e Alexa"
```

Prima del commit puoi controllare cosa sta per entrare:

```bash
git status
git diff --cached --stat
```

Non devono comparire `secrets.yaml`, `secrets.h`, `.env`, `.pio/`, `build/` o file personali: il
`.gitignore` li esclude, ma un controllo a occhio vale sempre la pena.

### Creazione su GitHub

Crea un repository **vuoto** (senza README, senza .gitignore e senza licenza: ci sono già) chiamato
`scs-esp32`, poi:

```bash
git remote add origin https://github.com/MarcoValleCS/scs-esp32.git
git push -u origin main
```

In alternativa, con [GitHub CLI](https://cli.github.com/) installato:

```bash
gh repo create scs-esp32 --public --source=. --remote=origin --push \
  --description "Luci BTicino/Legrand SCS su ESP32 senza gateway: PCB SCS-FE1 v3, MQTT/Home Assistant, Alexa locale, BLE."
```

## 3. Impostazioni consigliate del repository

Nella pagina **Settings**:

| Voce | Valore consigliato |
|---|---|
| **About → Description** | la descrizione qui sopra |
| **About → Topics** | i 20 topic elencati sopra |
| **About → Website** | lascia vuoto, oppure il link a un articolo/video se ne hai uno |
| **Social preview** | un'immagine 1280 × 640: `hardware/pcb/preview_top.png` o lo schema |
| **Features → Issues** | attivo |
| **Features → Discussions** | attivo se vuoi raccogliere domande e idee |
| **Features → Wiki** | spento: la documentazione è in `docs/` |
| **Security → Private vulnerability reporting** | attivo (vedi `SECURITY.md`) |
| **Actions → General** | GitHub Actions abilitato (la CI è in `.github/workflows/ci.yml`) |
| **Branches → main** | dopo il primo push, richiedi il passaggio della CI prima del merge |

I nomi dei check della CI da selezionare in **Branches → Require status checks** sono:

- `Controlli repository`
- `Firmware (esp32dev)`
- `Firmware (xiao_esp32s3)`

Il badge della CI nel README è già puntato a `MarcoValleCS/scs-esp32`: se pubblichi con un altro
account, aggiornalo in `README.md` e `README.en.md`.

## 4. Prima release

La versione del firmware attuale è **0.17.5**. Quando il repository è online:

```bash
git tag -a v0.17.5 -m "SCS-ESP32 0.17.5: PCB SCS-FE1 v3, KC868-A6 e XIAO ESP32S3"
git push origin v0.17.5
```

Poi **Releases → Draft a new release**:

| Campo | Valore |
|---|---|
| Tag | `v0.17.5` |
| Titolo | `SCS-ESP32 0.17.5 — PCB SCS-FE1 v3, KC868-A6 e XIAO ESP32S3` |
| Note | copia le sezioni **Firmware** e **Hardware** di [`CHANGELOG.md`](../CHANGELOG.md) |
| Allega | eventualmente i `.bin` compilati (vedi sotto) |

I `.bin` prodotti da `pio run` sono immagini dell'applicazione, non pacchetti di aggiornamento
completi: per caricare il firmware usa PlatformIO o Arduino IDE come descritto nel README. Se li
alleghi, rinominali in modo chiaro:

```
scs-esp32-0.17.5-esp32dev.bin
scs-esp32-0.17.5-xiao_esp32s3.bin
```

## 5. Dopo la pubblicazione

- [ ] Controlla che il README si veda bene: immagini, badge, tabelle e link.
- [ ] Apri la scheda **Actions** e verifica che i tre job siano verdi.
- [ ] Metti i topic e la descrizione.
- [ ] Attiva il private vulnerability reporting.
- [ ] Crea la release `v0.17.5`.
- [ ] Controlla che il badge della CI sia verde e che il link punti al repository giusto.
- [ ] Se vuoi, apri una discussione "Presentazioni" o una issue "Idee e prove da fare".
- [ ] Aggiungi foto reali della PCB e dell'installazione: sono la cosa che convince di più.

## 6. Manutenzione

### Cambiare versione

1. Aggiorna `FW_VERSION` in `firmware/include/config.h`.
2. Riallinea lo sketch Arduino IDE: `.\firmware_arduino_ide\aggiorna.ps1`.
3. Aggiungi la voce in cima a [`CHANGELOG.md`](../CHANGELOG.md).
4. Aggiorna il badge `firmware-…` nel README (la CI lo controlla).
5. Esegui `python tools/check_repo.py`.
6. Commit, tag e release.

### Dopo una modifica all'hardware

Rigenera i file e rilancia i controlli elencati in
[`13-prove-effettuate.md`](13-prove-effettuate.md) §6. Non modificare a mano Gerber, BOM o CPL.

### Dopo una modifica al firmware

Esegui `aggiorna.ps1`, poi compila entrambi gli ambienti:

```bash
cd firmware
pio run -e esp32dev
pio run -e xiao_esp32s3
```

### Cosa aggiornare quando fai una prova nuova

Aggiungi la riga in [`13-prove-effettuate.md`](13-prove-effettuate.md) con data, scheda, firmware,
esito e, se serve, le misure. La sezione "Non ancora provato" va spuntata solo quando la prova è
stata fatta davvero.

## 7. Cosa non deve finire nel repository

- `secrets.yaml`, `secrets.h`, `.env`, password WiFi/MQTT, token e chiavi API.
- `.pio/`, `build/`, `__pycache__/`, file `.FCBak`.
- Screenshot con IP pubblici, SSID, nomi di persone o coordinate.
- File oltre 100 MB (GitHub li rifiuta): non ce ne sono; per immagini o video futuri valuta Git LFS.

## 8. Licenze e marchi

Il repository usa tre licenze permissive:

- software: **MIT** ([`LICENSE`](../LICENSE));
- hardware: **CERN-OHL-P-2.0** ([`hardware/LICENSE`](../hardware/LICENSE));
- documentazione: **CC BY 4.0** ([`docs/LICENSE.md`](LICENSE.md)).

GitHub riconoscerà la MIT dal file `LICENSE`; per hardware e documentazione la situazione è spiegata
in [`NOTICE.md`](../NOTICE.md). BTicino, Legrand, SCS, MyHOME, Philips Hue, Alexa, KinCony e Seeed
sono marchi dei rispettivi proprietari: il progetto non è affiliato né approvato da nessuna di queste
aziende.

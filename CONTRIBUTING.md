# Contribuire a SCS-ESP32

Grazie per l'interesse. Questo è un progetto amatoriale nato da un impianto reale: le misure su altri
impianti, le segnalazioni dei problemi e le correzioni sono la parte più utile.

## Prima di aprire una issue

1. Leggi [`docs/03-messa-in-servizio.md`](docs/03-messa-in-servizio.md) e
   [`docs/13-prove-effettuate.md`](docs/13-prove-effettuate.md): molte domande trovano già risposta lì.
2. Cerca tra le issue e le discussioni già aperte.
3. Se il problema riguarda la sicurezza, **non aprire una issue pubblica**: leggi
   [`SECURITY.md`](SECURITY.md).

## Segnalare un problema

Apri una issue con il template **Bug firmware** o **Problema hardware**. Servono:

- scheda ESP32 (KinCony KC868-A6, Seeed XIAO ESP32S3, KC868-A4, DevKit…) e profilo usato;
- versione del firmware (`stat` dal monitor seriale) e front-end (PCB SCS-FE1 v3, v2, millefori…);
- valore della soglia (`thr`) e, se possibile, il risultato di `bustest`;
- cosa succede, cosa ti aspettavi e come riprodurre il problema;
- log del monitor seriale (`mon on`, `bustest`) e, per Alexa/Hue, la pagina `/hue`;
- una foto del cablaggio se il dubbio è hardware.

**Non pubblicare** password WiFi o MQTT, indirizzi IP pubblici, chiavi API o altri dati personali.

## Proporre una modifica

- Per modifiche grandi (nuova scheda, nuovo protocollo, cambi di pinout) apri prima una issue per
  discuterne.
- Una pull request = un argomento. Evita di mescolare refactoring, correzioni e nuove funzioni.
- Aggiorna [`CHANGELOG.md`](CHANGELOG.md) e i documenti interessati.
- Se tocchi il firmware, riallinea lo sketch Arduino IDE:

  ```powershell
  .\firmware_arduino_ide\aggiorna.ps1
  ```

- Se tocchi l'hardware, rigenera Gerber/BOM/CPL e rilancia i controlli indicati in
  [`docs/13-prove-effettuate.md`](docs/13-prove-effettuate.md) §6. Non modificare a mano i file
  generati: la fonte sono gli script Python.
- Mantieni lo stile del codice: commenti in italiano, indentazione a 2 spazi per C/C++, nessuna
  credenziale nei file versionati.

## Controlli prima di una pull request

Dalla radice del repository:

```bash
python tools/check_repo.py
python -m compileall -q hardware tools satellite-ble/tools
```

Per il firmware:

```bash
cd firmware
pio run -e esp32dev
pio run -e xiao_esp32s3
```

La CI di GitHub esegue gli stessi controlli. Se un controllo non può passare sulla tua macchina,
spiegalo nella pull request.

## Licenze dei contributi

Inviando un contributo accetti di distribuirlo con la licenza della parte modificata:

- software e script: **MIT** ([`LICENSE`](LICENSE));
- hardware, Gerber e script che li generano: **CERN-OHL-P-2.0** ([`hardware/LICENSE`](hardware/LICENSE));
- documentazione: **CC BY 4.0** ([`docs/LICENSE.md`](docs/LICENSE.md)).

## Condotta

Partecipa in modo rispettoso: leggi il [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).

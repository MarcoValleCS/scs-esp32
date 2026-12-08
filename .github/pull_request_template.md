## Cosa cambia

<!-- Una descrizione breve. Se corregge una issue, scrivi "Closes #123". -->

## Tipo di modifica

- [ ] Firmware
- [ ] Hardware / PCB / Gerber
- [ ] Documentazione
- [ ] Tool o script
- [ ] Altro

## Controlli eseguiti

- [ ] `python tools/check_repo.py`
- [ ] `python -m compileall -q hardware tools satellite-ble/tools`
- [ ] `cd firmware && pio run -e esp32dev`
- [ ] `cd firmware && pio run -e xiao_esp32s3`
- [ ] Ho riallineato lo sketch Arduino IDE con `firmware_arduino_ide/aggiorna.ps1`
- [ ] Ho aggiornato `CHANGELOG.md`
- [ ] Ho aggiornato i documenti interessati
- [ ] Non ci sono credenziali, dati personali o file generati a mano

## Note per chi rivede

<!-- Misure, foto, limiti noti, parti non provate. -->

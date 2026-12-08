# Firmware per Arduino IDE

Questa cartella contiene lo stesso firmware di [`../firmware/`](../firmware/) già impacchettato come
sketch Arduino IDE (`SCS_ESP32/SCS_ESP32.ino` + sorgenti).

- Istruzioni passo passo: [`ISTRUZIONI.txt`](ISTRUZIONI.txt).
- **Non modificare i file dentro `SCS_ESP32/`**: sono una copia. La fonte è `../firmware/`.
- Dopo ogni modifica alle sorgenti PlatformIO, esegui:

  ```powershell
  .\aggiorna.ps1
  ```

  Lo script copia `main.cpp` in `SCS_ESP32.ino` e allinea gli altri file. La CI controlla che i due
  alberi restino identici.

Scheda consigliata: **ESP32 Dev Module**, partizione **Huge APP (3MB No OTA/1MB SPIFFS)** per la
KC868-A6; **XIAO_ESP32S3** con partizione di default per la XIAO.

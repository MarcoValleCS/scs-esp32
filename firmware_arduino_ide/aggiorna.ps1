# ============================================================================
#  aggiorna.ps1 — sincronizza lo sketch Arduino IDE con le sorgenti PlatformIO
#  Uso: tasto destro -> "Esegui con PowerShell"  (oppure:  ./aggiorna.ps1)
#  Dopo ogni modifica a ../firmware/ lancia questo script per aggiornare
#  la cartella dello sketch SCS_ESP32.
# ============================================================================
$base = Split-Path -Parent $PSScriptRoot
$src  = Join-Path $base "firmware"
$dst  = Join-Path $PSScriptRoot "SCS_ESP32"

Copy-Item (Join-Path $src "src\main.cpp")     (Join-Path $dst "SCS_ESP32.ino") -Force
Copy-Item (Join-Path $src "src\scs.cpp")      (Join-Path $dst "scs.cpp")       -Force
Copy-Item (Join-Path $src "src\scs.h")        (Join-Path $dst "scs.h")         -Force
Copy-Item (Join-Path $src "src\ble_uart.cpp") (Join-Path $dst "ble_uart.cpp")  -Force
Copy-Item (Join-Path $src "src\ble_uart.h")   (Join-Path $dst "ble_uart.h")    -Force
Copy-Item (Join-Path $src "src\devices.cpp")  (Join-Path $dst "devices.cpp")   -Force
Copy-Item (Join-Path $src "src\devices.h")    (Join-Path $dst "devices.h")     -Force
Copy-Item (Join-Path $src "src\hue.cpp")      (Join-Path $dst "hue.cpp")       -Force
Copy-Item (Join-Path $src "src\hue.h")        (Join-Path $dst "hue.h")         -Force
Copy-Item (Join-Path $src "include\config.h") (Join-Path $dst "config.h")      -Force

Write-Host "Sketch SCS_ESP32 aggiornato da $src" -ForegroundColor Green
Get-ChildItem $dst | Select-Object Name, Length | Format-Table -AutoSize

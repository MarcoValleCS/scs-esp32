# ============================================================================
#  console_seriale.ps1 — monitor seriale minimo per la scheda SCS-ESP32
#  Uso:  ./console_seriale.ps1 [-Port COM9]
#  Scrivi un comando e premi Invio (es. "wifipass ...", "mqttpass ...", "save",
#  "stat"). Scrivi "esci" per chiudere e liberare la porta.
#  Non tocca DTR/RTS: aprendo la porta la XIAO ESP32S3 non si riavvia.
# ============================================================================
param([string]$Port = "COM9")

$sp = New-Object System.IO.Ports.SerialPort $Port, 115200, 'None', 8, 'One'
$sp.DtrEnable = $false
$sp.RtsEnable = $false
$sp.Open()
Write-Host "Collegato a $Port (115200). Scrivi un comando e premi Invio; 'esci' per uscire." -ForegroundColor Green

$line = ""
try {
  :main while ($true) {
    $d = $sp.ReadExisting()
    if ($d) { [Console]::Write($d) }
    while ([Console]::KeyAvailable) {
      $k = [Console]::ReadKey($true)
      if ($k.Key -eq 'Enter') {
        [Console]::WriteLine()
        if ($line.Trim() -eq 'esci') { break main }
        $sp.Write("$line`n")
        $line = ""
      } elseif ($k.Key -eq 'Backspace') {
        if ($line.Length -gt 0) { $line = $line.Substring(0, $line.Length - 1); [Console]::Write("`b `b") }
      } elseif ($k.KeyChar -ne [char]0) {
        $line += $k.KeyChar
        [Console]::Write($k.KeyChar)
      }
    }
    Start-Sleep -Milliseconds 30
  }
} finally {
  $sp.Close()
  Write-Host "Porta $Port chiusa." -ForegroundColor Green
}

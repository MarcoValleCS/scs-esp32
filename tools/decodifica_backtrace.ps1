<#
  decodifica_backtrace.ps1 — traduce gli indirizzi di un Backtrace ESP32 in nomi di funzione/file/riga.

  Uso rapido (dal PC, dopo aver compilato lo sketch almeno una volta):
    powershell -ExecutionPolicy Bypass -File tools\decodifica_backtrace.ps1 0x4008bacc 0x4008ba91 0x40091f05 ...

  Trova automaticamente:
    - l'ultimo file .elf compilato (Arduino IDE oppure PlatformIO in ..\firmware\.pio)
    - l'addr2line della toolchain Xtensa ESP32 (Arduino15 o PlatformIO)

  Opzioni:
    -Elf <percorso.elf>   per usare un .elf specifico
#>
param(
  [string]$Elf = "",
  [Parameter(ValueFromRemainingArguments = $true)][string[]]$Indirizzi
)

function Find-Addr2Line {
  $roots = @(
    "$env:LOCALAPPDATA\Arduino15\packages\esp32\tools",
    "$env:USERPROFILE\.platformio\packages"
  )
  foreach ($r in $roots) {
    if (Test-Path $r) {
      $t = Get-ChildItem $r -Recurse -Filter "xtensa-esp32-elf-addr2line.exe" -ErrorAction SilentlyContinue |
           Select-Object -First 1
      if ($t) { return $t.FullName }
    }
  }
  return $null
}

function Find-Elf {
  $cands = @()
  $ard = "$env:LOCALAPPDATA\Temp\arduino\sketches"
  $pio = Join-Path (Split-Path -Parent $PSScriptRoot) "firmware\.pio\build"
  foreach ($r in @($ard, $pio)) {
    if (Test-Path $r) {
      $cands += Get-ChildItem $r -Recurse -Filter "*.elf" -ErrorAction SilentlyContinue
    }
  }
  if (-not $cands -or $cands.Count -eq 0) { return $null }
  return ($cands | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
}

if (-not $Indirizzi -or $Indirizzi.Count -eq 0) {
  Write-Host "Uso: decodifica_backtrace.ps1 [-Elf file.elf] 0x4008bacc 0x4008ba91 ..."
  exit 1
}
if (-not $Elf) { $Elf = Find-Elf }
$tool = Find-Addr2Line

if (-not $Elf) {
  Write-Host "[!] Nessun file .elf trovato: compila prima lo sketch (Arduino IDE o PlatformIO)." -ForegroundColor Red
  exit 1
}
if (-not $tool) {
  Write-Host "[!] Toolchain Xtensa ESP32 non trovata (Arduino IDE / PlatformIO non installati?)." -ForegroundColor Red
  exit 1
}

Write-Host "ELF : $Elf"
Write-Host "tool: $tool"
Write-Host "---------------- decodifica del backtrace ----------------"
& $tool -pfiaC -e $Elf @Indirizzi

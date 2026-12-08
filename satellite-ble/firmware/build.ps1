# Compila (e se chiesto carica) il firmware del satellite BLE.
#   .\build.ps1            compila
#   .\build.ps1 -Flash     compila e carica sulla XIAO nRF54L15 (CMSIS-DAP USB)
#   .\build.ps1 -Pristine  ricompila da zero
#
# Zephyr non accetta percorsi con spazi: i sorgenti vengono copiati in
# %LOCALAPPDATA%\satellite-ble-fw e compilati lì.
param(
    [switch]$Flash,
    [switch]$Pristine,
    [string]$NcsVersion = "v3.4.3",
    [string]$NcsRoot = "C:\ncs",
    [string]$Nrfutil = "C:\ncs-tools\nrfutil.exe",
    [string]$TflmDir = "C:\ncs-extra\tflite-micro",
    [string]$Stage = (Join-Path $env:LOCALAPPDATA "satellite-ble-fw")
)
$ErrorActionPreference = "Stop"

$src = Join-Path $Stage "app"
$build = Join-Path $Stage "build"
New-Item -ItemType Directory -Force $src | Out-Null
robocopy $PSScriptRoot $src /MIR /XD build /XF build.ps1 /NJH /NJS /NFL /NDL | Out-Null
if ($LASTEXITCODE -ge 8) { throw "copia dei sorgenti fallita" }

# Ambiente della toolchain Nordic (PATH, Python, Zephyr SDK)
$envScript = & $Nrfutil sdk-manager toolchain env --ncs-version $NcsVersion --as-script powershell
Invoke-Expression ($envScript -join "`n")
$env:ZEPHYR_BASE = Join-Path $NcsRoot "$NcsVersion\zephyr"
$env:TFLM_DIR = $TflmDir

$westArgs = @("build", "-b", "xiao_nrf54l15/nrf54l15/cpuapp", "-d", $build, $src)
if ($Pristine) { $westArgs += @("-p", "always") }

Push-Location (Join-Path $NcsRoot $NcsVersion)
try {
    west @westArgs
    if ($LASTEXITCODE -ne 0) { throw "compilazione fallita" }
    if ($Flash) {
        # La XIAO nRF54L15 ha un CMSIS-DAP a bordo: pyOCD (nella toolchain) lo usa
        # direttamente, OpenOCD invece non è installato con l'SDK su Windows.
        pyocd flash -t nrf54l (Join-Path $build "app\zephyr\zephyr.hex")
        if ($LASTEXITCODE -ne 0) { throw "caricamento fallito" }
    }
} finally {
    Pop-Location
}

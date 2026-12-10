param(
    [string]$BindHost = "0.0.0.0",
    [int]$Port = 8765,
    [int]$HttpsPort = 8766,
    [switch]$NoHttps,
    [switch]$NoQr,
    [switch]$NoAutoPlay,
    [switch]$SkipInstall
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Launcher = Join-Path $PSScriptRoot "no_camera_install.ps1"
if (-not (Test-Path -LiteralPath $Launcher)) {
    throw "no_camera_install.ps1 not found at: $Launcher"
}

& $Launcher `
    -BindHost $BindHost `
    -Port $Port `
    -HttpsPort $HttpsPort `
    -NoHttps:$NoHttps `
    -Tunnel `
    -NoQr:$NoQr `
    -NoAutoPlay:$NoAutoPlay `
    -SkipInstall:$SkipInstall
exit $LASTEXITCODE

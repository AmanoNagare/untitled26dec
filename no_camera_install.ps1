param(
    [string]$BindHost = "0.0.0.0",
    [int]$Port = 8765,
    [string]$Cert = "",
    [string]$Key = "",
    [switch]$SkipInstall
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# Ensure TLS 1.2 for HTTPS downloads on older Windows PowerShell 5.1 environments.
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$ProjectDir = $PSScriptRoot
$InstallScript = Join-Path $ProjectDir "install.ps1"
$BridgeScript = Join-Path $ProjectDir "camera_bridge.py"

function Add-UvPathsToSession {
    $candidates = @(
        (Join-Path $env:USERPROFILE ".local\bin"),
        (Join-Path $env:USERPROFILE ".cargo\bin")
    )
    $existing = @($env:PATH -split ";" | ForEach-Object { $_.Trim().TrimEnd("\") })
    foreach ($dir in $candidates) {
        $norm = $dir.TrimEnd("\")
        if ($existing -notcontains $norm) {
            $env:PATH = "$dir;$env:PATH"
            $existing += $norm
        }
    }
}

Write-Host "================================================" -ForegroundColor Cyan
Write-Host "  Untitled26Dec No-Camera Setup & Bridge Launcher" -ForegroundColor Cyan
Write-Host "================================================" -ForegroundColor Cyan
Write-Host ""

if (-not $SkipInstall) {
    if (-not (Test-Path -LiteralPath $InstallScript)) {
        throw "install.ps1 not found at: $InstallScript"
    }
    & $InstallScript -SkipOutro
}

Add-UvPathsToSession
$uvCmd = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uvCmd) {
    throw "uv was not found in PATH. Run install.ps1 first or re-run without -SkipInstall."
}

if (-not (Test-Path -LiteralPath $BridgeScript)) {
    throw "camera_bridge.py not found at: $BridgeScript"
}

Write-Host ""
Write-Host "================================================" -ForegroundColor Green
Write-Host "  Starting Camera Bridge Server (Port $Port)..." -ForegroundColor Green
Write-Host "================================================" -ForegroundColor Green
Write-Host "1) Open the Network URL shown below on your smartphone browser and tap 'Start Camera'."
Write-Host "   (If HTTP camera access is blocked on Android USB, run: adb reverse tcp:$Port tcp:$Port"
Write-Host "    and open http://localhost:$Port on your phone.)"
Write-Host "2) Keep this window open, then launch Untitled26Dec with: play_no_camera.bat (or play_no_camera.ps1)"
Write-Host ""

Set-Location -LiteralPath $ProjectDir
$bridgeArgs = @("run", "python", "camera_bridge.py", "--host", $BindHost, "--port", "$Port")
if (-not [string]::IsNullOrWhiteSpace($Cert)) {
    $bridgeArgs += @("--cert", $Cert)
}
if (-not [string]::IsNullOrWhiteSpace($Key)) {
    $bridgeArgs += @("--key", $Key)
}

& uv @bridgeArgs
exit $LASTEXITCODE

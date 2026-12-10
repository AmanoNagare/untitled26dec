param(
    [string]$BindHost = "0.0.0.0",
    [int]$Port = 8765,
    [int]$HttpsPort = 8766,
    [string]$Cert = "",
    [string]$Key = "",
    [switch]$NoHttps,
    [switch]$Tunnel,
    [ValidateSet("auto", "cloudflare", "localhost.run")]
    [string]$Provider = "auto",
    [switch]$NoQr,
    [switch]$NoAutoPlay,
    [switch]$SkipInstall
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# Ensure TLS 1.2 for HTTPS downloads on older Windows PowerShell 5.1 environments.
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
# Ensure UTF-8 console output so Unicode QR codes render cleanly.
try {
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
} catch {
    # Non-interactive hosts may not allow modifying console encoding.
}

$ProjectDir = $PSScriptRoot
$InstallScript = Join-Path $ProjectDir "install.ps1"
$BridgeScript = Join-Path $ProjectDir "camera_bridge.py"
$ToolsDir = Join-Path $ProjectDir ".tools"
$LocalCloudflared = Join-Path $ToolsDir "cloudflared.exe"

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

function Ensure-CloudflaredBinary {
    if ((Test-Path -LiteralPath $LocalCloudflared) -and ((Get-Item -LiteralPath $LocalCloudflared).Length -gt 0)) {
        Write-Host "  Found local cloudflared: $LocalCloudflared" -ForegroundColor Green
        return $LocalCloudflared
    }
    $existingCmd = Get-Command cloudflared -ErrorAction SilentlyContinue
    if ($existingCmd) {
        Write-Host "  Found cloudflared in PATH: $($existingCmd.Source)" -ForegroundColor Green
        return $existingCmd.Source
    }

    if (-not (Test-Path -LiteralPath $ToolsDir)) {
        [System.IO.Directory]::CreateDirectory($ToolsDir) | Out-Null
    }
    $arch = if ([Environment]::Is64BitOperatingSystem) { "amd64" } else { "386" }
    $downloadUrl = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-$arch.exe"
    Write-Host "  Downloading cloudflared ($arch) into .tools\cloudflared.exe (no admin required)..." -ForegroundColor Gray
    try {
        Invoke-WebRequest -Uri $downloadUrl -OutFile $LocalCloudflared -UseBasicParsing
    } catch {
        if (Test-Path -LiteralPath $LocalCloudflared) {
            Remove-Item -LiteralPath $LocalCloudflared -Force -ErrorAction SilentlyContinue
        }
        throw "Failed to download cloudflared from $downloadUrl. Check network/proxy settings."
    }
    if (-not ((Test-Path -LiteralPath $LocalCloudflared) -and ((Get-Item -LiteralPath $LocalCloudflared).Length -gt 0))) {
        throw "cloudflared download failed or resulted in an empty file."
    }
    Write-Host "  cloudflared downloaded: $LocalCloudflared" -ForegroundColor Green
    return $LocalCloudflared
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

$cloudflaredPath = ""
if ($Tunnel -and $Provider -ne "localhost.run") {
    Write-Host ""
    Write-Host "[Tunnel] Checking cloudflared binary for trusted HTTPS (Firefox / DuckDuckGo / Safari)..." -ForegroundColor Yellow
    $cloudflaredPath = Ensure-CloudflaredBinary
}

Write-Host ""
Write-Host "================================================" -ForegroundColor Green
if ($Tunnel) {
    Write-Host "  Starting Camera Bridge + Trusted HTTPS Tunnel..." -ForegroundColor Green
} else {
    Write-Host "  Starting Camera Bridge Server (HTTP:$Port / Auto-HTTPS:$HttpsPort)..." -ForegroundColor Green
}
Write-Host "================================================" -ForegroundColor Green
Write-Host "1) Scan the QR code or open the HTTPS URL shown below on your smartphone browser, then tap 'Start Camera'."
if (-not $Tunnel) {
    Write-Host "   * Using Firefox (Android) or DuckDuckGo? Run no_camera_tunnel.bat / .ps1 (or -Tunnel) for zero-warning trusted HTTPS."
}
if ($NoAutoPlay) {
    Write-Host "2) Press [P] in this window (or run play_no_camera.bat) to launch Untitled26Dec."
} else {
    Write-Host "2) Auto-Play ON: tapping 'Start Camera' launches Untitled26Dec automatically; 'Stop' closes it."
    Write-Host "   (You can also press [P] to launch, [S] to stop the game, or [Q] to quit.)"
}
Write-Host ""

Set-Location -LiteralPath $ProjectDir
$bridgeArgs = @("run", "python", "camera_bridge.py", "--host", $BindHost, "--port", "$Port", "--https-port", "$HttpsPort")
if (-not $NoAutoPlay) {
    $bridgeArgs += "--auto-play"
}
if (-not [string]::IsNullOrWhiteSpace($Cert)) {
    $bridgeArgs += @("--cert", $Cert)
}
if (-not [string]::IsNullOrWhiteSpace($Key)) {
    $bridgeArgs += @("--key", $Key)
}
if ($NoHttps) {
    $bridgeArgs += "--no-https"
}
if ($Tunnel) {
    $bridgeArgs += @("--tunnel", "--tunnel-provider", $Provider)
    if (-not [string]::IsNullOrWhiteSpace($cloudflaredPath)) {
        $bridgeArgs += @("--cloudflared", $cloudflaredPath)
    }
}
if ($NoQr) {
    $bridgeArgs += "--no-qr"
}

& uv @bridgeArgs
exit $LASTEXITCODE

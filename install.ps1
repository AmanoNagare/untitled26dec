param(
    [switch]$SkipOutro
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# Ensure TLS 1.2 for HTTPS downloads on older Windows PowerShell 5.1 environments.
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$ProjectDir = $PSScriptRoot
$ModelUrl = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task"
$ModelDir = Join-Path $ProjectDir "models"
$ModelPath = Join-Path $ModelDir "hand_landmarker.task"
$StagesDir = Join-Path $ProjectDir "stages"
$RequiredStages = @("easy.json", "normal.json", "hard.json")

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

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Untitled26Dec Setup Installer (No Admin)" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Step 1: Check or install uv in user space
Write-Host "[1/4] Checking uv installation..." -ForegroundColor Yellow
Add-UvPathsToSession
$uvCmd = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uvCmd) {
    Write-Host "  uv not found. Installing uv into user directory..." -ForegroundColor Gray
    powershell -NoProfile -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to install uv (exit code $LASTEXITCODE). Check network/proxy settings."
    }
    Add-UvPathsToSession
    $uvCmd = Get-Command uv -ErrorAction SilentlyContinue
    if (-not $uvCmd) {
        throw "uv was installed but could not be found in PATH. Please check $env:USERPROFILE\.local\bin."
    }
    Write-Host "  uv installed successfully: $($uvCmd.Source)" -ForegroundColor Green
} else {
    Write-Host "  Found uv: $($uvCmd.Source)" -ForegroundColor Green
}

# Step 2: Sync Python 3.12 and dependencies
Write-Host ""
Write-Host "[2/4] Syncing Python 3.12 and dependencies (uv sync)..." -ForegroundColor Yellow
Set-Location -LiteralPath $ProjectDir
& uv sync
if ($LASTEXITCODE -ne 0) {
    throw "uv sync failed (exit code $LASTEXITCODE). If behind a university proxy, set HTTP_PROXY / HTTPS_PROXY and retry."
}
Write-Host "  Environment synced successfully." -ForegroundColor Green

# Step 3: Verify MediaPipe HandLandmarker model
Write-Host ""
Write-Host "[3/4] Checking MediaPipe hand_landmarker.task model..." -ForegroundColor Yellow
if ((Test-Path -LiteralPath $ModelPath) -and ((Get-Item -LiteralPath $ModelPath).Length -gt 0)) {
    Write-Host "  Model already present: $ModelPath (skipped download)" -ForegroundColor Green
} else {
    if (-not (Test-Path -LiteralPath $ModelDir)) {
        [System.IO.Directory]::CreateDirectory($ModelDir) | Out-Null
    }
    Write-Host "  Downloading hand_landmarker.task..." -ForegroundColor Gray
    try {
        Invoke-WebRequest -Uri $ModelUrl -OutFile $ModelPath -UseBasicParsing
    } catch {
        if (Test-Path -LiteralPath $ModelPath) {
            Remove-Item -LiteralPath $ModelPath -Force -ErrorAction SilentlyContinue
        }
        throw "Failed to download hand_landmarker.task. Check network/proxy settings or place the model manually at: $ModelPath"
    }
    if (-not ((Test-Path -LiteralPath $ModelPath) -and ((Get-Item -LiteralPath $ModelPath).Length -gt 0))) {
        throw "Model download failed or resulted in an empty file."
    }
    Write-Host "  Model downloaded: $ModelPath" -ForegroundColor Green
}

# Step 4: Verify stage JSON files
Write-Host ""
Write-Host "[4/4] Checking stage JSON files..." -ForegroundColor Yellow
$missingStages = @()
foreach ($file in $RequiredStages) {
    $fullPath = Join-Path $StagesDir $file
    if (-not (Test-Path -LiteralPath $fullPath)) {
        $missingStages += $file
    }
}

if ($missingStages.Count -eq 0) {
    Write-Host "  All stage JSON files already exist (easy, normal, hard)." -ForegroundColor Green
} else {
    Write-Host "  Missing stage files ($($missingStages -join ', ')). Generating..." -ForegroundColor Gray
    & uv run python generate_stages.py
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to generate stage JSON files (exit code $LASTEXITCODE)."
    }
    Write-Host "  Stage JSON files generated successfully." -ForegroundColor Green
}

if (-not $SkipOutro) {
    Write-Host ""
    Write-Host "========================================" -ForegroundColor Green
    Write-Host "  Setup Complete!" -ForegroundColor Green
    Write-Host "========================================" -ForegroundColor Green
    Write-Host "To start the game, double-click: play.bat"
    Write-Host "Or run from terminal:            uv run python main.py"
    Write-Host ""
    Write-Host "Controls:"
    Write-Host "  Finger Hover (1.0s) / Mouse Click : Select difficulty, START, RETRY, MENU"
    Write-Host "  1 / 2 / 3  : Select or switch difficulty (EASY / NORMAL / HARD)"
    Write-Host "  Enter      : Start from menu"
    Write-Host "  R          : Retry current stage"
    Write-Host "  Esc        : Return to menu (or quit from menu)"
    Write-Host "  Q          : Quit"
    Write-Host ""
}

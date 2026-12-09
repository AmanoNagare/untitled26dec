param(
    [string]$Url = "http://localhost:8765",
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ExtraArgs
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ProjectDir = $PSScriptRoot
$VenvDir = Join-Path $ProjectDir ".venv"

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

Add-UvPathsToSession
$uvCmd = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uvCmd) {
    throw "uv is not installed yet. Please run no_camera_install.bat (or no_camera_install.ps1) first."
}

if (-not (Test-Path -LiteralPath $VenvDir)) {
    throw "Virtual environment (.venv) not found. Please run no_camera_install.bat (or no_camera_install.ps1) first."
}

Set-Location -LiteralPath $ProjectDir
$runArgs = @("run", "python", "main.py", "--network-cam", "--network-url", $Url)
if ($ExtraArgs) {
    $runArgs += $ExtraArgs
}

& uv @runArgs
exit $LASTEXITCODE

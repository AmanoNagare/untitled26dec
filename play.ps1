param(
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
    throw "uv is not installed yet. Please run install.bat (or install.ps1) first to set up Untitled26Dec."
}

if (-not (Test-Path -LiteralPath $VenvDir)) {
    throw "Virtual environment (.venv) not found. Please run install.bat (or install.ps1) first to set up Untitled26Dec."
}

Set-Location -LiteralPath $ProjectDir
$runArgs = @("run", "python", "main.py")
if ($ExtraArgs) {
    $runArgs += $ExtraArgs
}

& uv @runArgs
exit $LASTEXITCODE

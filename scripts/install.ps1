# Installs the companion in .venv. Run from PowerShell in the repository folder:
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1          (listening + translation)
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -Voice   (also your cloned voice)
param([switch]$Voice)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python not found. Install Python 3.11 from https://www.python.org/downloads/ and run this again."
}
if (-not (Test-Path .venv)) {
    Write-Host "Creating .venv with Python 3.11..."
    py -3.11 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Python 3.11 is required (py -3.11). Install it from python.org." }
}
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --upgrade pip

if ($Voice) {
    Write-Host "Installing PyTorch with CUDA (about 2.5 GB)..."
    & $py -m pip install torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124
    Write-Host "Installing Chatterbox (voice cloning)..."
    & $py -m pip install -r requirements-voice.txt
}

Write-Host "Installing the server and faster-whisper..."
& $py -m pip install -r requirements.txt

if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    if ($Voice) { (Get-Content .env) -replace '^VOICE_ENABLED=false', 'VOICE_ENABLED=true' | Set-Content .env }
}

Write-Host ""
Write-Host "Done. Start it with:  powershell -ExecutionPolicy Bypass -File scripts\start.ps1"

# Installs the companion in .venv. Run from PowerShell in the repository folder:
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1          (listening + translation)
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -Voice   (also your cloned voice)
# Without an NVIDIA GPU (or with -Cpu) it leaves out the CUDA libraries: about 3.5 GB less.
param([switch]$Voice, [switch]$Cpu)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

# Python 3.11: from the py launcher (python.org installer) or, failing that, from uv.
function Find-Python311 {
    # Windows PowerShell turns a native command's stderr into a terminating error under "Stop".
    $ErrorActionPreference = "Continue"
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $exe = & py -3.11 -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $exe) { return $exe.Trim() }
    }
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        $exe = & uv python find 3.11 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $exe) {
            Write-Host "Installing Python 3.11 with uv (about 25 MB, for this user only)..."
            & uv python install 3.11
            $exe = & uv python find 3.11
        }
        if ($LASTEXITCODE -eq 0 -and $exe) { return $exe.Trim() }
    }
    return $null
}

if (-not (Test-Path .venv)) {
    $python = Find-Python311
    if (-not $python) {
        throw "Python 3.11 not found. Install it from https://www.python.org/downloads/ (or install uv) and run this again."
    }
    Write-Host "Creating .venv with $python..."
    & $python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create .venv with $python." }
}
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --upgrade pip

if (-not $Cpu -and -not (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) {
    $Cpu = [switch]$true
    Write-Host "No NVIDIA GPU found: installing for the CPU (no CUDA libraries)."
}

if ($Voice) {
    if ($Cpu) {
        Write-Host "Installing PyTorch for the CPU (about 200 MB)..."
        & $py -m pip install torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cpu
    } else {
        Write-Host "Installing PyTorch with CUDA (about 2.5 GB)..."
        & $py -m pip install torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124
    }
    Write-Host "Installing Chatterbox (voice cloning)..."
    & $py -m pip install -r requirements-voice.txt
} elseif ($Cpu) {
    # Without the voice, OPUS-MT still needs PyTorch and transformers once, to convert its models.
    Write-Host "Installing PyTorch for the CPU and transformers (about 250 MB, for OPUS-MT)..."
    & $py -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu
    & $py -m pip install transformers==5.2.0
}

Write-Host "Installing the server and faster-whisper..."
& $py -m pip install -r requirements.txt
if (-not $Cpu) {
    Write-Host "Installing the CUDA libraries for Whisper (about 1 GB)..."
    & $py -m pip install -r requirements-cuda.txt
}

if (-not (Test-Path .env)) { Copy-Item .env.example .env }
if ($Voice) {
    # Also when .env already exists from an earlier install without -Voice.
    $lines = Get-Content .env
    if ($lines -match '^VOICE_ENABLED=') { $lines = $lines -replace '^VOICE_ENABLED=.*', 'VOICE_ENABLED=true' }
    else { $lines += 'VOICE_ENABLED=true' }
    $lines | Set-Content .env -Encoding UTF8
    Write-Host "Voice turned on in .env (VOICE_ENABLED=true)."
}

Write-Host ""
Write-Host "Done. Start it with:  powershell -ExecutionPolicy Bypass -File scripts\start.ps1"

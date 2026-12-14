# Run by the installer (Cicada-Companion-Setup.exe) after it copies the files, and runnable by hand:
#   powershell -ExecutionPolicy Bypass -File installer\install-deps.ps1 [-AppDir <folder>] [-NoVoice] [-VBCable] [-Cpu]
# Downloads what is too big to ship in the installer (Python 3.11, PyTorch, the models, llama.cpp), checks each
# download against a pinned SHA-256, writes .env, and loads every model once to prove the GPU works.
# Without an NVIDIA GPU (or with -Cpu) it installs for the CPU: no CUDA, no cloned voice, Whisper small and the
# Qwen3.5 2B notes model, about 3 GB in all instead of 10.
# Safe to run again: whatever is already there and correct is skipped, and an existing .env is left alone.
param(
    [string]$AppDir = (Split-Path $PSScriptRoot -Parent),
    [switch]$NoVoice,   # skip the cloned voice (PyTorch + Chatterbox, about 4 GB less)
    [switch]$VBCable,   # also install VB-Audio Virtual Cable if no CABLE device exists (asks Windows for admin)
    [switch]$Cpu        # install for the CPU even if there is an NVIDIA GPU
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # Invoke-WebRequest's progress bar makes downloads many times slower
Set-Location $AppDir
Start-Transcript -Path (Join-Path $AppDir "install.log") -Append | Out-Null

# --- what is downloaded: pinned, so an install today and one next year get the same files ---------------------
$Pins = @{
    Uv        = @{ Url = "https://github.com/astral-sh/uv/releases/download/0.13.13/uv-x86_64-pc-windows-msvc.zip"
                   Sha256 = "b656d0fee47bfac6d2656743c74131b248aaadcfa7359fa0b0c05b07d8ed576a" }
    LlamaCuda = @{ Url = "https://github.com/ggml-org/llama.cpp/releases/download/b13099/llama-b13099-bin-win-cuda-12.4-x64.zip"
                   Sha256 = "9580fadfb9e5c145d7b0e4778580c54e9a94037882f2f3cc3abc031208dd480a" }
    LlamaCpu  = @{ Url = "https://github.com/ggml-org/llama.cpp/releases/download/b13099/llama-b13099-bin-win-cpu-x64.zip"
                   Sha256 = "e660d64f19c5f6a4f777ce311823524a99ac642bd4c34c181c805ddee9dd7c4e" }
    CudaRt    = @{ Url = "https://github.com/ggml-org/llama.cpp/releases/download/b13099/cudart-llama-bin-win-cuda-12.4-x64.zip"
                   Sha256 = "8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6" }
    Model     = @{ Url = "https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/main/Qwen3.5-4B-Q4_K_M.gguf"
                   Sha256 = "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4" }
    # On the CPU the 2B writes about 3x as fast as the 4B (measured on 6 cores: 29 vs 13 tokens/s).
    ModelCpu  = @{ Url = "https://huggingface.co/bartowski/Qwen_Qwen3.5-2B-GGUF/resolve/main/Qwen_Qwen3.5-2B-Q4_K_M.gguf"
                   Sha256 = "57a1085840f497d764a7fc5d346922dbde961efb54cc792ea81d694fd846a1d8" }
    VBCable   = @{ Url = "https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack43.zip"
                   Sha256 = "66fd0a4d9f4896ff41632b7e3d53892c085c4561f53e8ae8d0f0bc10eedd1cdd" }
}
$MinCudaDriver = [version]"12.4"   # the CUDA 12.4 builds of PyTorch and llama.cpp need a driver this new

function Step([string]$text) { Write-Host ""; Write-Host "==> $text" -ForegroundColor Cyan }

function Get-Verified([string]$Name, [string]$Dest) {
    $pin = $Pins[$Name]
    if ((Test-Path $Dest) -and $pin.Sha256 -and ((Get-FileHash $Dest -Algorithm SHA256).Hash -eq $pin.Sha256)) {
        Write-Host "    $(Split-Path $Dest -Leaf) is already here and correct."
        return
    }
    New-Item -ItemType Directory -Force (Split-Path $Dest -Parent) | Out-Null
    Write-Host "    downloading $($pin.Url)"
    # curl.exe comes with Windows 10/11: it shows progress and resumes (-C -) a download that was cut.
    & curl.exe -L -# --fail --retry 5 --retry-delay 3 -C - -o $Dest $pin.Url
    if ($LASTEXITCODE -ne 0) { throw "Could not download $($pin.Url) (curl exit code $LASTEXITCODE). Check your connection and run the installer again." }
    if ($pin.Sha256) {
        $actual = (Get-FileHash $Dest -Algorithm SHA256).Hash
        if ($actual -ne $pin.Sha256) {
            Remove-Item $Dest -Force
            throw "$Name downloaded with the wrong checksum ($actual); it was deleted. Run the installer again."
        }
    }
}

function Set-EnvValue([string]$Key, [string]$Value) {
    $lines = @(Get-Content .env)
    $pattern = '^\s*#?\s*' + [regex]::Escape($Key) + '='
    $hit = $false
    $lines = $lines | ForEach-Object {
        if (-not $hit -and $_ -match $pattern) { $hit = $true; "$Key=$Value" } else { $_ }
    }
    if (-not $hit) { $lines += "$Key=$Value" }
    $lines | Set-Content .env -Encoding UTF8
}

# scripts\install.ps1 (step 3) creates .env from .env.example, so whether this is a first install has to be
# known before it runs: an .env that was there already is the user's and is never rewritten.
$freshEnv = -not (Test-Path .env)

try {
    # --- 1. the machine ---------------------------------------------------------------------------------------
    Step "[1/7] Checking the NVIDIA GPU"
    if (-not $Cpu -and -not (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) {
        $Cpu = [switch]$true
        Write-Host "    No NVIDIA GPU (nvidia-smi was not found): installing for the CPU."
        Write-Host "    Listening, translation and notes work; the cloned voice does not (Cicada uses the Windows voice)."
    }
    if ($Cpu) {
        $NoVoice = [switch]$true   # on the CPU the voice takes 3x as long as it speaks: not usable in a meeting
    } else {
        $smi = (& nvidia-smi) -join "`n"
        $gpu = (& nvidia-smi --query-gpu=name,memory.total --format=csv,noheader | Select-Object -First 1)
        # Older drivers print "CUDA Version: 12.4", newer ones "CUDA UMD Version: 13.3".
        if ($smi -match 'CUDA (?:UMD )?Version:\s*([\d.]+)') {
            $cuda = [version]$Matches[1]
            Write-Host "    $gpu, driver supports CUDA $cuda"
            if ($cuda -lt $MinCudaDriver) {
                throw "Your NVIDIA driver supports CUDA $cuda; this needs $MinCudaDriver or newer. Update it at https://www.nvidia.com/drivers and run the installer again."
            }
        } else {
            # Not fatal: step 7 loads Whisper on the GPU and fails clearly if the driver is too old.
            Write-Host "    $gpu (could not read the driver's CUDA version from nvidia-smi; step 7 will prove the GPU works)"
        }
    }

    # --- 2. uv, which brings Python 3.11 ----------------------------------------------------------------------
    Step "[2/7] Python 3.11 (through uv, for this user only)"
    $uvDir = Join-Path $AppDir "tools\uv"
    if (-not (Test-Path (Join-Path $uvDir "uv.exe"))) {
        $zip = Join-Path $env:TEMP "uv.zip"
        Get-Verified "Uv" $zip
        Expand-Archive $zip -DestinationPath $uvDir -Force
        # the zip holds a folder in some versions: bring uv.exe up to $uvDir
        $found = Get-ChildItem $uvDir -Recurse -Filter uv.exe | Select-Object -First 1
        if ($found.DirectoryName -ne $uvDir) { Copy-Item $found.FullName $uvDir -Force }
        Remove-Item $zip -Force
    }
    $env:Path = "$uvDir;$env:Path"

    # --- 3. the Python packages (scripts\install.ps1 makes .venv, installs PyTorch, Chatterbox and the server) ---
    if ($Cpu) { Step "[3/7] Python packages (for the CPU, about 0.5 GB)" }
    else { Step "[3/7] Python packages (PyTorch with CUDA alone is about 2.5 GB)" }
    $installArgs = @("-ExecutionPolicy", "Bypass", "-File", (Join-Path $AppDir "scripts\install.ps1"))
    if (-not $NoVoice) { $installArgs += "-Voice" }
    if ($Cpu) { $installArgs += "-Cpu" }
    & powershell.exe @installArgs
    if ($LASTEXITCODE -ne 0) { throw "scripts\install.ps1 failed (exit code $LASTEXITCODE); the lines above say why." }

    # --- 4. llama.cpp (the program that writes the meeting notes) ---------------------------------------------
    $llamaDir = Join-Path $AppDir "llama"
    if ($Cpu) { Step "[4/7] llama.cpp for the CPU (25 MB)"; $llamaZips = @("LlamaCpu") }
    else { Step "[4/7] llama.cpp with CUDA (about 0.7 GB)"; $llamaZips = @("LlamaCuda", "CudaRt") }
    if (-not (Test-Path (Join-Path $llamaDir "llama-server.exe"))) {
        foreach ($name in $llamaZips) {
            $zip = Join-Path $env:TEMP "$name.zip"
            Get-Verified $name $zip
            Expand-Archive $zip -DestinationPath $llamaDir -Force
            Remove-Item $zip -Force
        }
    } else { Write-Host "    already installed." }

    # --- 5. the notes model -----------------------------------------------------------------------------------
    if ($Cpu) {
        Step "[5/7] Notes model Qwen3.5 2B Q4_K_M (1.4 GB)"
        $modelPath = Join-Path $AppDir "models-llm\Qwen_Qwen3.5-2B-Q4_K_M.gguf"
        Get-Verified "ModelCpu" $modelPath
    } else {
        Step "[5/7] Notes model Qwen3.5 4B Q4_K_M (2.7 GB)"
        $modelPath = Join-Path $AppDir "models-llm\Qwen3.5-4B-Q4_K_M.gguf"
        Get-Verified "Model" $modelPath
    }

    # --- 6. .env -----------------------------------------------------------------------------------------------
    Step "[6/7] Settings (.env)"
    if (-not $freshEnv) {
        Write-Host "    .env was already there: left as it is."
    } else {
        if (-not (Test-Path .env)) { Copy-Item .env.example .env }
        Set-EnvValue "LLM_ENGINE" "llama-server"
        Set-EnvValue "LLAMA_SERVER_PATH" (Join-Path $llamaDir "llama-server.exe")
        Set-EnvValue "LLAMA_MODEL_PATH" $modelPath
        Set-EnvValue "NOTES_MODE" "final"
        Set-EnvValue "TRANSLATE_ENGINE" "opus-mt"
        # HARDWARE=cpu: Whisper small on the CPU and the voice off, even if a GPU appears later (its CUDA
        # libraries were not installed).
        if (-not $Cpu) { Set-EnvValue "WHISPER_COMPUTE_TYPE" "int8_float16" }
        else { Set-EnvValue "HARDWARE" "cpu" }
        if (-not $NoVoice) {
            Set-EnvValue "VOICE_ENABLED" "true"
            Set-EnvValue "VOICE_ENGINE" "turbo"
            Set-EnvValue "VOICE_DTYPE" "bfloat16"
        }
        Write-Host "    written: llama-server for the notes, OPUS-MT for translation, notes written when the meeting ends."
    }

    # --- 7. every model once: downloads Whisper, the voice and OPUS-MT, and proves the GPU works ----------------
    if ($Cpu) { Step "[7/7] Downloading and checking the models (Whisper small 0.5 GB, OPUS-MT)" }
    else { Step "[7/7] Downloading and checking the models (Whisper 1.6 GB, voice 3 GB, OPUS-MT)" }
    & (Join-Path $AppDir ".venv\Scripts\python.exe") -m companion --prefetch
    if ($LASTEXITCODE -ne 0) { throw "A model did not load (see the lines above). Run the installer again after fixing it." }

    # --- the virtual microphone Cicada speaks into -------------------------------------------------------------
    $cable = Get-PnpDevice -Class AudioEndpoint -ErrorAction SilentlyContinue | Where-Object FriendlyName -like "*CABLE*"
    if ($cable) {
        Write-Host ""; Write-Host "VB-Audio Virtual Cable is installed."
    } elseif ($VBCable) {
        Step "VB-Audio Virtual Cable (a driver: Windows will ask for administrator permission)"
        $zip = Join-Path $env:TEMP "vbcable.zip"; $dir = Join-Path $env:TEMP "vbcable"
        Get-Verified "VBCable" $zip
        Expand-Archive $zip -DestinationPath $dir -Force
        Start-Process (Join-Path $dir "VBCABLE_Setup_x64.exe") -ArgumentList "-i", "-h" -Verb RunAs -Wait
        Write-Host "    Restart Windows before using it."
    } else {
        Write-Host ""; Write-Host "VB-Audio Virtual Cable is not installed. Cicada's setup guides you, or get it at https://vb-audio.com/Cable/"
    }

    Write-Host ""; Write-Host "Done." -ForegroundColor Green
    Stop-Transcript | Out-Null
    exit 0
} catch {
    Write-Host ""; Write-Host "FAILED: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Details are in $AppDir\install.log"
    Stop-Transcript | Out-Null
    exit 1
}

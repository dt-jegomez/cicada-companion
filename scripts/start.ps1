# Starts the companion. Leave this window open while you use Cicada.
#   powershell -ExecutionPolicy Bypass -File scripts\start.ps1
param([switch]$Debug)
Set-Location (Split-Path $PSScriptRoot -Parent)
$extra = @()
if ($Debug) { $extra += "--debug" }
& .\.venv\Scripts\python.exe -m companion @extra

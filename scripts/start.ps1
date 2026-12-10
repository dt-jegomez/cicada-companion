# Starts the companion.
#   powershell -ExecutionPolicy Bypass -File scripts\start.ps1            icon next to the clock, no console (the panel
#                                                                         is at http://127.0.0.1:8765/)
#   powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Console   in this window, log on screen (Ctrl+C stops it)
param([switch]$Console, [switch]$Debug)
Set-Location (Split-Path $PSScriptRoot -Parent)
$extra = @()
if ($Debug) { $extra += "--debug" }
if ($Console) {
    & .\.venv\Scripts\python.exe -m companion @extra
} else {
    # The tray passes no options to the server; -Debug applies to the console mode only.
    Start-Process -FilePath .\.venv\Scripts\pythonw.exe -ArgumentList "-m", "companion.tray" -WorkingDirectory (Get-Location)
    Write-Host "Cicada Companion is starting: look for its icon next to the clock. Panel: http://127.0.0.1:8765/"
}

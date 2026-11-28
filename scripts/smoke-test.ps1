# Checks the running companion the way Cicada will. Start scripts\start.ps1 first, in another window.
$ErrorActionPreference = "Stop"
$base = "http://127.0.0.1:8765"
Write-Host "Health:"; Invoke-RestMethod "$base/health" | Format-List
Write-Host "Models:"; (Invoke-RestMethod "$base/v1/models").data | Select-Object id, input_modalities | Format-Table

$body = @{ model = "qwen3.5:4b"; max_tokens = 60; messages = @(
    @{ role = "system"; content = "Translate the text into English. Reply with the translation only." },
    @{ role = "user"; content = "Mañana enviamos el informe a las tres de la tarde." }) } | ConvertTo-Json -Depth 5
$t = Measure-Command { $r = Invoke-RestMethod "$base/v1/chat/completions" -Method Post -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body)) }
Write-Host ("Translation ({0:N1} s): {1}" -f $t.TotalSeconds, $r.choices[0].message.content)

# Checks the running companion the way Cicada's "Save and check" does for an Other (OpenAI-compatible) service
# (Ling.cs > Check). Start scripts\start.ps1 first, then in another window:
#   powershell -ExecutionPolicy Bypass -File scripts\smoke-test.ps1
param(
    [string]$Url = "http://127.0.0.1:8765/v1",
    [string]$Model = "qwen3.5:4b",
    [string]$HearModel = "local-hearing"
)
$ErrorActionPreference = "Stop"
$failed = 0

function Send-Chat($body, [int]$timeout) {
    $bytes = [System.Text.Encoding]::UTF8.GetBytes(($body | ConvertTo-Json -Depth 8))
    $clock = [System.Diagnostics.Stopwatch]::StartNew()
    $r = Invoke-WebRequest "$Url/chat/completions" -Method Post -Body $bytes -ContentType "application/json; charset=utf-8" `
        -UseBasicParsing -TimeoutSec $timeout
    $reader = New-Object System.IO.StreamReader($r.RawContentStream, [System.Text.Encoding]::UTF8)
    $json = $reader.ReadToEnd() | ConvertFrom-Json
    [pscustomobject]@{ Ms = $clock.ElapsedMilliseconds; Content = [string]$json.choices[0].message.content }
}

function Test-Step([string]$name, [scriptblock]$step) {
    try {
        $detail = & $step
        Write-Host ("  ok    {0,-12} {1}" -f $name, $detail) -ForegroundColor Green
    } catch {
        $script:failed++
        Write-Host ("  FAIL  {0,-12} {1}" -f $name, $_.Exception.Message) -ForegroundColor Red
    }
}

Write-Host "Checking $Url like Cicada's Save and check:"

Test-Step "models" {
    $data = (Invoke-RestMethod "$Url/models" -TimeoutSec 10).data
    $hear = $data | Where-Object { $_.input_modalities -contains "audio" } | ForEach-Object { $_.id }
    if (-not ($data.id -contains $Model)) { throw "$Model is not in Ollama. Run: ollama pull $Model" }
    if (-not ($hear -contains $HearModel)) { throw "$HearModel is not listed as able to hear" }
    "$($data.Count) models, hearing: $($hear -join ', ')"
}

Test-Step "translate" {
    # Cicada times this (and flags "thinks" when the reply carries reasoning); it allows 30 s.
    $r = Send-Chat @{ model = $Model; stream = $false; max_tokens = 120; messages = @(
        @{ role = "system"; content = "Translate the text into Simplified Chinese. Reply with the translation only.`n`nWe will ship the new version on Friday after the design review." },
        @{ role = "user"; content = "Translate." }) } 30
    if ($r.Content -match "<think>") { throw "the model is thinking first ($($r.Ms) ms)" }
    "$($r.Ms) ms"
}

Test-Step "json" {
    $r = Send-Chat @{ model = $Model; stream = $false; max_tokens = 20; response_format = @{ type = "json_object" }; messages = @(
        @{ role = "system"; content = 'Reply with the JSON object {"ok": true}.' },
        @{ role = "user"; content = "Reply." }) } 30
    $null = $r.Content | ConvertFrom-Json
    "$($r.Ms) ms: $($r.Content)"
}

Test-Step "hear" {
    # Half a second of silence, as Cicada sends it; any 200 passes, and the companion answers NONE.
    $silence = New-Object byte[] 16000
    $header = New-Object System.IO.MemoryStream
    $w = New-Object System.IO.BinaryWriter($header)
    $w.Write([Text.Encoding]::ASCII.GetBytes("RIFF")); $w.Write([int](36 + $silence.Length)); $w.Write([Text.Encoding]::ASCII.GetBytes("WAVEfmt "))
    $w.Write([int]16); $w.Write([int16]1); $w.Write([int16]1); $w.Write([int]16000); $w.Write([int]32000); $w.Write([int16]2); $w.Write([int16]16)
    $w.Write([Text.Encoding]::ASCII.GetBytes("data")); $w.Write([int]$silence.Length); $w.Write($silence); $w.Flush()
    $b64 = [Convert]::ToBase64String($header.ToArray())
    $r = Send-Chat @{ model = $HearModel; stream = $false; max_tokens = 10; messages = @(
        @{ role = "system"; content = "Transcribe the audio." },
        @{ role = "user"; content = @(
            @{ type = "input_audio"; input_audio = @{ data = $b64; format = "wav" } },
            @{ type = "text"; text = "Reply with what is said, or NONE." }) }) } 20
    "$($r.Ms) ms: $($r.Content)"
}

Write-Host ""
if ($failed) { Write-Host "$failed check(s) failed." -ForegroundColor Red; exit 1 }
Write-Host "All good: Cicada's check should pass." -ForegroundColor Green

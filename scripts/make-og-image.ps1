# Draws site/img/og.png (1200x630), the picture shown when the project page or the repository is shared on social
# networks and chats. Windows PowerShell 5.1 and System.Drawing only; run it again after changing the text below.
#
#   powershell -ExecutionPolicy Bypass -File scripts\make-og-image.ps1
#
# The same file can be uploaded as the repository's social preview (Settings > General > Social preview).
# It uses the project's own mark, never Cicada's logo: the companion is unofficial.

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

$root = Split-Path -Parent $PSScriptRoot
$out = Join-Path $root 'site\img\og.png'
New-Item -ItemType Directory -Force (Split-Path $out) | Out-Null

$W = 1200; $H = 630
$bmp = New-Object System.Drawing.Bitmap $W, $H
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = 'AntiAlias'
$g.TextRenderingHint = 'AntiAliasGridFit'

function Get-Color([string]$hex) { [System.Drawing.ColorTranslator]::FromHtml($hex) }

# Background: the site's accent green, darker toward the bottom.
$rect = New-Object System.Drawing.Rectangle 0, 0, $W, $H
$bg = New-Object System.Drawing.Drawing2D.LinearGradientBrush $rect, (Get-Color '#0f6b4f'), (Get-Color '#0a3d2e'), 90
$g.FillRectangle($bg, $rect)

# The project mark (sound bars in a rounded square), as in site/template.html.
$markX = 80; $markY = 80; $markS = 112
$path = New-Object System.Drawing.Drawing2D.GraphicsPath
$r = 24
$path.AddArc($markX, $markY, $r * 2, $r * 2, 180, 90)
$path.AddArc($markX + $markS - $r * 2, $markY, $r * 2, $r * 2, 270, 90)
$path.AddArc($markX + $markS - $r * 2, $markY + $markS - $r * 2, $r * 2, $r * 2, 0, 90)
$path.AddArc($markX, $markY + $markS - $r * 2, $r * 2, $r * 2, 90, 90)
$path.CloseFigure()
$g.FillPath((New-Object System.Drawing.SolidBrush (Get-Color '#ffffff')), $path)
$pen = New-Object System.Drawing.Pen (Get-Color '#127a5a'), 9.5
$pen.StartCap = 'Round'; $pen.EndCap = 'Round'
$k = $markS / 32
foreach ($bar in @(@(9, 12, 20), @(14, 9, 23), @(19, 11, 21), @(24, 14, 18))) {
    $x = $markX + $bar[0] * $k
    $g.DrawLine($pen, $x, $markY + $bar[1] * $k, $x, $markY + $bar[2] * $k)
}

$white = New-Object System.Drawing.SolidBrush (Get-Color '#ffffff')
$soft = New-Object System.Drawing.SolidBrush (Get-Color '#cfe9df')
function New-Font([string]$family, [float]$px, [string]$style = 'Regular') {
    New-Object System.Drawing.Font -ArgumentList $family, $px, ([System.Drawing.FontStyle]$style), ([System.Drawing.GraphicsUnit]::Pixel)
}

$g.DrawString('Cicada Companion', (New-Font 'Segoe UI' 60 'Bold'), $white, 220, 92)
$g.DrawString('Unofficial local companion for Cicada', (New-Font 'Segoe UI' 28), $soft, 224, 168)

$body = New-Object System.Drawing.RectangleF 80, 260, 1040, 180
$g.DrawString('Listening, translation and your own cloned voice, all on your PC. No cloud, no API keys.',
    (New-Font 'Segoe UI' 44 'Bold'), $white, $body)

# Windows PowerShell 5.1 reads a script without a BOM as ANSI, so the Chinese line is built from code points:
# "知了 Cicada 本地伴侣：本地听写、翻译和你自己的声音"
$zh = -join ([char[]]@(0x77E5,0x4E86,0x0020,0x0043,0x0069,0x0063,0x0061,0x0064,0x0061,0x0020,0x672C,0x5730,0x4F34,0x4FA3,0xFF1A,0x672C,0x5730,0x542C,0x5199,0x3001,0x7FFB,0x8BD1,0x548C,0x4F60,0x81EA,0x5DF1,0x7684,0x58F0,0x97F3))
$g.DrawString($zh, (New-Font 'Microsoft YaHei' 30), $soft, 80, 450)

$g.DrawString('Windows 10/11  -  NVIDIA GPU  -  Whisper  -  Ollama  -  Chatterbox  -  MIT', (New-Font 'Segoe UI' 26), $soft, 80, 540)

$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Host "wrote $out"

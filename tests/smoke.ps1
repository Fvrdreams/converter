# Runs a finished download the way a new user gets it: marked as downloaded, and with no FFmpeg on PATH.
param([Parameter(Mandatory)][string]$Zip)
$ErrorActionPreference = 'Stop'
$zipPath = (Resolve-Path $Zip).Path
$node = (Get-Command node).Source
$temp = Join-Path ([IO.Path]::GetTempPath()) ('converter smoke ' + [guid]::NewGuid().ToString('N').Substring(0, 8))
Expand-Archive $zipPath "$temp\app folder"
$root = "$temp\app folder\Converter"
$top = (Get-ChildItem $root | ForEach-Object Name | Sort-Object) -join ', '
if ($top -ne 'app, Converter.exe') { throw "Unexpected files at the top: $top" }
# The launcher itself stays unmarked, because Windows would ask about it and wait for a click.
Get-ChildItem "$root\app" -Recurse -File | ForEach-Object { Set-Content -LiteralPath $_.FullName -Stream Zone.Identifier -Value "[ZoneTransfer]`r`nZoneId=3" }
$files = New-Item -ItemType Directory "$temp\files"
$ff = "$root\app\_internal\ffmpeg\ffmpeg.exe"
& $ff -v error -f lavfi -i testsrc2=size=640x360:rate=25:duration=2 -f lavfi -i sine=440:duration=2 -pix_fmt yuv420p "$files\clip.mp4"
& $ff -v error -f lavfi -i sine=440:duration=2 "$files\tone.wav"
& $ff -v error -f lavfi -i testsrc2=size=400x300 -frames:v 1 "$files\one.jpg"
& $ff -v error -f lavfi -i testsrc2=size=300x400 -frames:v 1 "$files\two.png"
$old = $env:PATH
try {
    $env:PATH = "$env:WINDIR\System32;$env:WINDIR"
    $env:RECAST_DATA = "$temp\data"; $env:RECAST_DEBUG_PORT = '9391'
    Start-Process "$root\Converter.exe"
    & $node "$PSScriptRoot\smoke.mjs" 9391 $files.FullName
    $code = $LASTEXITCODE
} finally {
    $env:PATH = $old; $env:RECAST_DATA = $null; $env:RECAST_DEBUG_PORT = $null
    Get-Process Converter -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$temp\*" } | Stop-Process -Force
}
if ($code) { Get-Content "$temp\data\recast.log" -ErrorAction SilentlyContinue; throw 'The packaged app failed.' }
'Packaged app works.'

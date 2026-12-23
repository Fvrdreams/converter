# Puts a pinned, checksum-verified FFmpeg in .\ffmpeg, which build.ps1 then includes in the app.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$name = 'ffmpeg-9.1-essentials_build'
$url = "https://github.com/GyanD/codexffmpeg/releases/download/9.1/$name.zip"
$sha = 'B9BBBB3ACECE000CBEEC994F856649354E52C773807841E78908374B24D658FD'
$temp = Join-Path ([IO.Path]::GetTempPath()) ('converter-ffmpeg-' + [guid]::NewGuid())
New-Item -ItemType Directory $temp | Out-Null
try {
    Invoke-WebRequest $url -OutFile "$temp\ffmpeg.zip" -UseBasicParsing
    if ((Get-FileHash "$temp\ffmpeg.zip" -Algorithm SHA256).Hash -ne $sha) { throw 'The FFmpeg download does not match its checksum.' }
    Expand-Archive "$temp\ffmpeg.zip" $temp
    New-Item -ItemType Directory -Force "$PSScriptRoot\ffmpeg" | Out-Null
    foreach ($file in 'bin\ffmpeg.exe', 'bin\ffprobe.exe', 'LICENSE', 'README.txt') { Copy-Item "$temp\$name\$file" "$PSScriptRoot\ffmpeg" }
} finally { Remove-Item -Recurse -Force $temp }

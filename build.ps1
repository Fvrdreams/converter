# Builds dist\Converter\Converter.exe. Needs the packages in requirements-dev.txt.
param([string]$Python = "$env:USERPROFILE\.venvs\recast\Scripts\python.exe", [string]$Work = "$env:TEMP\converter-build")
Set-Location $PSScriptRoot
$extra = @()
if (Test-Path ffmpeg\ffmpeg.exe) { $extra = "--add-data", "$PSScriptRoot\ffmpeg;ffmpeg" }  # from get-ffmpeg.ps1: makes the app work on PCs without FFmpeg
& $Python -m PyInstaller app.py --name Converter --windowed --noconfirm --icon "$PSScriptRoot\ui\recast.ico" `
  --add-data "$PSScriptRoot\ui;ui" --workpath $Work --specpath $Work --distpath dist `
  --exclude-module pymupdf4llm --exclude-module pymupdf.layout --exclude-module onnxruntime --exclude-module numpy --exclude-module tkinter @extra
if ($LASTEXITCODE) { exit $LASTEXITCODE }
Copy-Item LICENSE, THIRD_PARTY.md, Converter.exe.config dist\Converter

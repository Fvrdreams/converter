# Builds dist\Converter: Converter.exe (packaging\launcher.cs) and an "app" folder with everything else.
# Needs the packages in requirements-dev.txt. Run get-components.ps1 first to make a download for other PCs.
param([string]$Python = "$env:USERPROFILE\.venvs\recast\Scripts\python.exe", [string]$Work = "$env:TEMP\converter-build")
Set-Location $PSScriptRoot
$extra = @()
if (Test-Path ffmpeg\ffmpeg.exe) { $extra = "--add-data", "$PSScriptRoot\ffmpeg;ffmpeg" }
& $Python -m PyInstaller app.py --name Converter --windowed --noconfirm --icon "$PSScriptRoot\ui\recast.ico" `
  --add-data "$PSScriptRoot\ui;ui" --workpath $Work --specpath $Work --distpath "$Work\out" `
  --exclude-module pymupdf4llm --exclude-module pymupdf.layout --exclude-module onnxruntime --exclude-module numpy --exclude-module tkinter @extra
if ($LASTEXITCODE) { exit $LASTEXITCODE }

$out = "$PSScriptRoot\dist\Converter"
if (Test-Path $out) { Remove-Item -Recurse -Force $out -ErrorAction Stop }
New-Item -ItemType Directory $out | Out-Null
Copy-Item -Recurse "$Work\out\Converter" "$out\app"
Copy-Item LICENSE, THIRD_PARTY.md "$out\app"
Copy-Item packaging\app.config "$out\app\Converter.exe.config"
if (Test-Path webview2) { Copy-Item webview2\* "$out\app" }
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 /optimize `
  "/win32icon:$PSScriptRoot\ui\recast.ico" /r:System.Windows.Forms.dll "/out:$out\Converter.exe" "$PSScriptRoot\packaging\launcher.cs"
exit $LASTEXITCODE

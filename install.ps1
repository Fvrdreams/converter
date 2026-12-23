# Adds Converter to the Start menu and the desktop. Safe to run again.
$exe = Join-Path $PSScriptRoot 'dist\Converter\Converter.exe'
if (-not (Test-Path $exe)) { throw "Build the app first: $exe is missing." }
$shell = New-Object -ComObject WScript.Shell
foreach ($place in 'Programs', 'Desktop') {
    $link = Join-Path ([Environment]::GetFolderPath($place)) 'Converter.lnk'
    if ((Test-Path $link) -and $shell.CreateShortcut($link).TargetPath -ne $exe) {
        "Skipped, another shortcut has this name: $link"
        continue
    }
    $s = $shell.CreateShortcut($link)
    $s.TargetPath = $exe
    $s.WorkingDirectory = Split-Path $exe
    $s.Description = 'Convert images, PDFs, video and audio'
    $s.Save()
    "Created $link"
}
Start-Sleep 3
Get-StartApps | Where-Object Name -eq 'Converter' | Format-List

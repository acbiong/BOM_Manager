# Run once in the logged-in Windows desktop. Explorer handles the hotkey;
# no background watcher, service, credentials or administrator access required.
$ErrorActionPreference = 'Stop'
$share = Split-Path -Parent $MyInvocation.MyCommand.Path
$shell = New-Object -ComObject WScript.Shell
$shortcutPath = Join-Path ([Environment]::GetFolderPath('Programs')) 'BOM Windows Build.lnk'
$link = $shell.CreateShortcut($shortcutPath)
$link.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$link.Arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + (Join-Path $share 'run.ps1') + '"'
$link.WorkingDirectory = $env:LOCALAPPDATA
$link.Hotkey = 'CTRL+SHIFT+F11'
$link.Description = 'Build the requested BOM commit once and archive test results'
$link.Save()
@{shortcut=$shortcutPath; hotkey='CTRL+SHIFT+F11'; user=$env:USERNAME} |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $share 'initialized.json') -Encoding UTF8
Write-Host 'BOM build hotkey installed: Ctrl+Shift+F11'

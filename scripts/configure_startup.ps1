# Install/remove the current user's silent sign-in launcher.
param([switch]$Disable)
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$startup = [Environment]::GetFolderPath('Startup')
if (-not $startup) { throw 'Windows Startup folder is unavailable.' }
$shortcutPath = Join-Path $startup 'Light bar background.lnk'
if ($Disable) {
    if (Test-Path -LiteralPath $shortcutPath) { Remove-Item -LiteralPath $shortcutPath }
    Write-Output 'Light bar automatic startup disabled. The running controller is unchanged.'
    exit 0
}
$python = Join-Path $project '.venv\Scripts\pythonw.exe'
$launcher = Join-Path $project 'launch_web.py'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run setup.bat first.' }
if (-not (Test-Path -LiteralPath $launcher)) { throw 'Web launcher is missing.' }
if (-not (Test-Path -LiteralPath $startup)) { New-Item -ItemType Directory -Path $startup | Out-Null }
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $python
$shortcut.Arguments = '"' + $launcher + '" --background'
$shortcut.WorkingDirectory = $project
$shortcut.Description = 'Start the Light bar controller and voice listener silently at Windows sign-in.'
$shortcut.IconLocation = (Join-Path $project 'web\lightbar-hue.ico') + ',0'
$shortcut.WindowStyle = 7
$shortcut.Save()
Write-Output "Automatic startup enabled: $shortcutPath"

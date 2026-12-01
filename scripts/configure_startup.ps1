# Install the current user's silent sign-in launcher.
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$startup = [Environment]::GetFolderPath('Startup')
if (-not $startup) { throw 'Windows Startup folder is unavailable.' }
$shortcutPath = Join-Path $startup 'Light bar background.lnk'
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
# Re-enable this app if it was previously disabled in Windows Startup Apps.
$approved = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder'
$entryName = 'Light bar background.lnk'
$approval = Get-ItemProperty -LiteralPath $approved -Name $entryName -ErrorAction SilentlyContinue
if ($approval -and $approval.$entryName -and $approval.$entryName[0] -eq 3) {
    Remove-ItemProperty -LiteralPath $approved -Name $entryName
}
Write-Output "Automatic startup enabled: $shortcutPath"

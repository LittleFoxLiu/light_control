# Install per-user Desktop and Start menu shortcuts (Windows Search discovers Start menu apps).
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\pythonw.exe'
$launcher = Join-Path $project 'launch_web.py'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run setup.bat first.' }
if (-not (Test-Path -LiteralPath $launcher)) { throw 'Web launcher is missing.' }
$shell = New-Object -ComObject WScript.Shell
$destinations = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))
$signature = '[DllImport("shell32.dll", CharSet = CharSet.Unicode)] public static extern void SHChangeNotify(uint eventId, uint flags, string item1, IntPtr item2);'
if (-not ('LightBar.ShortcutNotify' -as [type])) { Add-Type -MemberDefinition $signature -Name ShortcutNotify -Namespace LightBar }
foreach ($folder in $destinations) {
    if (-not (Test-Path -LiteralPath $folder)) { New-Item -ItemType Directory -Path $folder | Out-Null }
    $shortcutPath = Join-Path $folder 'Light bar.lnk'
    $alreadyExists = Test-Path -LiteralPath $shortcutPath
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $python
    $shortcut.Arguments = '"' + $launcher + '"'
    $shortcut.WorkingDirectory = $project
    $shortcut.Description = 'Lightbar LED controller: colors, effects, brightness, chunks and music.'
    $shortcut.IconLocation = (Join-Path $project 'web\lightbar-hue.ico') + ',0'
    $shortcut.WindowStyle = 7
    $shortcut.Save()
    $notification = if ($alreadyExists) { 0x2000 } else { 0x0002 }
    [LightBar.ShortcutNotify]::SHChangeNotify($notification, 0x0005, $shortcutPath, [IntPtr]::Zero)
    Write-Output "Installed: $shortcutPath"
}

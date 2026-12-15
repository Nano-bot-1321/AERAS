$WshShell = New-Object -ComObject WScript.Shell
$DesktopPath = [Environment]::GetFolderPath("Desktop")
$ShortcutPath = Join-Path $DesktopPath "AERAS Emergency Hub.lnk"
$TargetBatch = "D:\AERAS\start_aeras.bat"

$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $TargetBatch
$Shortcut.WorkingDirectory = "D:\AERAS"
$Shortcut.Description = "Launch AERAS Emergency Resource Allocation System"
$Shortcut.Save()
Write-Host "Desktop shortcut created: $ShortcutPath"

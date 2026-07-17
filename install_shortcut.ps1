# AstraMind Agent desktop shortcut installer.
# Right-click this file and choose "Run with PowerShell".

$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$DesktopPath = [Environment]::GetFolderPath("Desktop")
$ShortcutPath = Join-Path $DesktopPath "AstraMind Agent.lnk"
$ExePath = Join-Path $ProjectDir "dist\AstraMindAgent.exe"
$BatPath = Join-Path $ProjectDir "launch_astramind.bat"

# Prefer the packaged executable, then fall back to the launch script.
if (Test-Path $ExePath) {
    $TargetPath = $ExePath
    $Desc = "AstraMind Agent v2.0 desktop app"
    $IconLocation = $ExePath + ",0"
} elseif (Test-Path $BatPath) {
    $TargetPath = $BatPath
    $Desc = "AstraMind Agent v2.0 launch script"
    # Use a standard shell icon for batch-file shortcuts.
    $IconLocation = "$env:SystemRoot\system32\shell32.dll,21"
} else {
    Write-Host "No executable found. Run build.bat first." -ForegroundColor Red
    pause
    exit 1
}

$WScript = New-Object -ComObject WScript.Shell
$Shortcut = $WScript.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $TargetPath
$Shortcut.WorkingDirectory = $ProjectDir
$Shortcut.Description = $Desc
$Shortcut.IconLocation = $IconLocation
$Shortcut.Save()

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "  AstraMind Agent shortcut created." -ForegroundColor Green
Write-Host "  Desktop shortcut: $ShortcutPath" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Double-click the AstraMind Agent desktop icon to start." -ForegroundColor Yellow

pause

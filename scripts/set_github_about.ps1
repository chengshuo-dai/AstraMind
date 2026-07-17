# Settings GitHub ( gh Sign in)
# Usage: initems PowerShell Execute: 
#   .\scripts\set_github_about.ps1

$ErrorActionPreference = "Stop"

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    Write-Host " gh. GitHub CLI: " -ForegroundColor Yellow
    Write-Host "  winget install GitHub.cli"
    Write-Host "Closeopen PowerShell, row: "
    Write-Host "  gh auth login"
    Write-Host "  .\scripts\set_github_about.ps1"
    exit 1
}

$desc = "Windows /LAN AI assistant: Web Chat, Userrolepermission, Team FilesWorkspace.Python 3.12 key, including(Git LFS)."

gh repo edit Zuofeng198/astramind `
    --description $desc `
    --homepage "https://github.com/Zuofeng198/astramind#readme" `
    --add-topic ai-agent `
    --add-topic fastapi `
    --add-topic deepseek `
    --add-topic windows `
    --add-topic multi-user

Write-Host "updated About / Description." -ForegroundColor Green
gh repo view Zuofeng198/astramind --json description,url

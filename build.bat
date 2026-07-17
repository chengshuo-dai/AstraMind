@echo off
chcp 65001 >nul
title Build AstraMind Agent

echo ============================================
echo     AstraMind Agent - Build Script
echo ============================================
echo.

cd /d "%~dp0"

:: Check virtual environment
if not exist "venv\Scripts\python.exe" (
    echo [1/3] Creating virtual environment...
    python -m venv venv
)

echo [1/3] Installing dependencies...
"venv\Scripts\pip.exe" install -q pyinstaller 2>nul

echo [2/3] Packaging application...
"venv\Scripts\pyinstaller.exe" --onefile --name "AstraMindAgent" ^
  --add-data "web;web" ^
  --add-data "knowledge;knowledge" ^
  --add-data "config.yaml;." ^
  --hidden-import "uvicorn" ^
  --hidden-import "uvicorn.logging" ^
  --hidden-import "uvicorn.loops.auto" ^
  --hidden-import "uvicorn.protocols.http.auto" ^
  --hidden-import "chromadb" ^
  --hidden-import "yaml" ^
  --hidden-import "docx" ^
  --hidden-import "openpyxl" ^
  --hidden-import "pdfplumber" ^
  --hidden-import "webview" ^
  --hidden-import "requests" ^
  --hidden-import "fastapi" ^
  --hidden-import "python_multipart" ^
  --hidden-import "py7zr" ^
  --hidden-import "rarfile" ^
  --hidden-import "extract_msg" ^
  --collect-all "chromadb" ^
  --collect-all "uvicorn" ^
  --noconfirm ^
  --log-level "WARN" ^
  desktop.py

if %errorlevel% neq 0 (
    echo [ERROR] Packaging failed.
    pause
    exit /b 1
)

echo [3/3] Creating desktop shortcut...
powershell -ExecutionPolicy Bypass -File "install_shortcut.ps1"

echo.
echo ============================================
echo     Build complete.
echo     Executable: dist\AstraMindAgent.exe
echo     Desktop shortcut created.
echo ============================================
echo.

pause

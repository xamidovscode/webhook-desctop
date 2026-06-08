@echo off
chcp 65001 >nul
echo ============================================
echo   QR -^> Webhook ORNATISH
echo ============================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
echo.
echo Tugatish uchun istalgan tugmani bosing...
pause >nul

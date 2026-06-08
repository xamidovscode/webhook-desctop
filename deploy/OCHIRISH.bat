@echo off
chcp 65001 >nul
echo ============================================
echo   QR -^> Webhook OCHIRISH
echo ============================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1"
echo.
echo Tugatish uchun istalgan tugmani bosing...
pause >nul

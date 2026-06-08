<#
    QR -> Webhook ni "login'da avtomatik ishga tushir" Task Scheduler vazifasi sifatida o'rnatadi.

    Xususiyatlari:
      - Foydalanuvchi tizimga KIRGANDA o'zi ishga tushadi (interaktiv sessiya -> skaner o'qiladi).
      - Kompyuter o'chirib-yoqilsa ham, har login'da qayta ishga tushadi.
      - Agar to'xtab qolsa, har 1 daqiqada qayta urinadi.
      - Ko'rinmas ishlaydi (pythonw / console=False exe).

    Ishlatish (oddiy foydalanuvchi huquqi yetarli):
        powershell -ExecutionPolicy Bypass -File .\install_task.ps1
#>

$ErrorActionPreference = "Stop"
$TaskName = "QRWebhookScanner"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

# --- 1. Ishga tushiruvchini aniqlaymiz: avval tayyor .exe, keyin venv pythonw ---
$ExePath    = Join-Path $ScriptDir "dist\qr_webhook.exe"
$PythonwW   = Join-Path $ScriptDir ".venv\Scripts\pythonw.exe"
$ScanerPy   = Join-Path $ScriptDir "scaner.py"

if (Test-Path $ExePath) {
    $Execute  = $ExePath
    $Argument = $null
    Write-Host "Ishga tushiruvchi: $ExePath"
}
elseif ((Test-Path $PythonwW) -and (Test-Path $ScanerPy)) {
    $Execute  = $PythonwW
    $Argument = "`"$ScanerPy`""
    Write-Host "Ishga tushiruvchi: $PythonwW `"$ScanerPy`""
}
else {
    throw "Na dist\qr_webhook.exe, na .venv\Scripts\pythonw.exe topildi. Loyiha papkasidan ishga tushiring."
}

# --- 2. Vazifa bo'laklarini quramiz ---
$action = if ($Argument) {
    New-ScheduledTaskAction -Execute $Execute -Argument $Argument -WorkingDirectory $ScriptDir
} else {
    New-ScheduledTaskAction -Execute $Execute -WorkingDirectory $ScriptDir
}

# Login'da ishga tushadi (joriy foydalanuvchi uchun)
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"

# Joriy foydalanuvchi nomidan, interaktiv (skanerni o'qishi uchun SHART)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive -RunLevel Limited

# Sozlamalar: vaqt limiti yo'q, to'xtasa qayta yoq, batareyada ham ishlasin
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -MultipleInstances IgnoreNew

# --- 3. Avvalgisini o'chirib, qaytadan ro'yxatdan o'tkazamiz ---
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Write-Host "Avvalgi '$TaskName' vazifasi o'chirilmoqda..."
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings `
    -Description "QR skaner -> webhook. Login'da avtomatik ishga tushadi." | Out-Null

Write-Host ""
Write-Host "TAYYOR. '$TaskName' vazifasi o'rnatildi." -ForegroundColor Green
Write-Host "Endi darhol ishga tushiramiz (login'ni kutmasdan)..."
Start-ScheduledTask -TaskName $TaskName

Start-Sleep -Seconds 2
$state = (Get-ScheduledTask -TaskName $TaskName).State
Write-Host "Holat: $state"
Write-Host "Log fayl: $env:LOCALAPPDATA\QRWebhook\qr_webhook.log"

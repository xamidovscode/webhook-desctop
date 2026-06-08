<#
    QR -> Webhook ni shu kompyuterga o'rnatadi (login'da avtomatik ishga tushadigan vazifa).
    qr_webhook.exe SHU PAPKADA bo'lishi kerak. Admin huquqi shart emas.
#>
$ErrorActionPreference = "Stop"
$TaskName  = "QRWebhookScanner"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

# --- exe'ni topamiz (avval shu papka, keyin dist\) ---
$Exe = Join-Path $ScriptDir "qr_webhook.exe"
if (-not (Test-Path $Exe)) { $Exe = Join-Path $ScriptDir "dist\qr_webhook.exe" }
if (-not (Test-Path $Exe)) {
    throw "qr_webhook.exe topilmadi! Uni shu papkaga (install.ps1 yoniga) qo'ying."
}
Write-Host "Ishga tushiruvchi: $Exe"

# --- Vazifa bo'laklari ---
$action    = New-ScheduledTaskAction -Execute $Exe -WorkingDirectory (Split-Path $Exe)
$trigger   = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" `
                -LogonType Interactive -RunLevel Limited
$settings  = New-ScheduledTaskSettingsSet `
                -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
                -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
                -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew

# --- Avvalgisini o'chirib, qaytadan ro'yxatdan o'tkazamiz ---
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Write-Host "Avvalgi vazifa yangilanmoqda..."
    Stop-ScheduledTask  -TaskName $TaskName -ErrorAction SilentlyContinue
    Get-Process qr_webhook -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings `
    -Description "QR skaner -> webhook. Login'da avtomatik ishga tushadi." | Out-Null

Write-Host ""
Write-Host "TAYYOR. Vazifa o'rnatildi va ishga tushirilmoqda..." -ForegroundColor Green
Start-ScheduledTask -TaskName $TaskName
Start-Sleep -Seconds 2

$state = (Get-ScheduledTask -TaskName $TaskName).State
Write-Host "Holat   : $state"
Write-Host "Log fayl: $env:LOCALAPPDATA\QRWebhook\qr_webhook.log"
Write-Host ""
Write-Host "Endi QR skanlab tekshiring. Skan logda [SKAN] va POST OK bo'lib chiqishi kerak."

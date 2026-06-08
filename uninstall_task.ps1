<#
    QR -> Webhook avtomatik ishga tushirish vazifasini o'chiradi va ishlayotgan jarayonni to'xtatadi.

    Ishlatish:
        powershell -ExecutionPolicy Bypass -File .\uninstall_task.ps1
#>

$ErrorActionPreference = "Stop"
$TaskName = "QRWebhookScanner"

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "'$TaskName' vazifasi o'chirildi." -ForegroundColor Green
} else {
    Write-Host "'$TaskName' vazifasi topilmadi (allaqachon o'chirilgan)."
}

# Ehtiyot uchun ishlab turgan jarayonni ham to'xtatamiz
Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe' OR Name = 'qr_webhook.exe'" |
    Where-Object { $_.CommandLine -match 'scaner\.py|qr_webhook' } |
    ForEach-Object {
        Write-Host "Jarayon to'xtatilmoqda: PID $($_.ProcessId)"
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }

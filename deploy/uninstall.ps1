<#
    QR -> Webhook ni shu kompyuterdan o'chiradi (vazifa + ishlayotgan jarayon).
#>
$ErrorActionPreference = "Stop"
$TaskName = "QRWebhookScanner"

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Vazifa o'chirildi." -ForegroundColor Green
} else {
    Write-Host "Vazifa topilmadi (allaqachon o'chirilgan)."
}

# Ishlayotgan jarayonni ham to'xtatamiz (ota + bola)
Get-Process qr_webhook -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Write-Host "Bajarildi."

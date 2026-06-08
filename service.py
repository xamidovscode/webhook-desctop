import win32serviceutil
import win32service
import win32event
import servicemanager

from scaner import run


class QRWebhookService(win32serviceutil.ServiceFramework):
    _svc_name_ = "QRWebhookService"
    _svc_display_name_ = "QR Webhook Service"

    def __init__(self, args):
        super().__init__(args)

        self.stop_event = win32event.CreateEvent(
            None,
            0,
            0,
            None
        )

    def SvcStop(self):
        self.ReportServiceStatus(
            win32service.SERVICE_STOP_PENDING
        )

        win32event.SetEvent(
            self.stop_event
        )

    def SvcDoRun(self):
        servicemanager.LogInfoMsg(
            "QRWebhookService started"
        )

        run()


if __name__ == "__main__":
    win32serviceutil.HandleCommandLine(
        QRWebhookService
    )
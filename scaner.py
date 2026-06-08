#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
QR -> Webhook (Windows, Raw Input)
==================================

Kompyuterga ulangan QR / barcode skaner (HID-klaviatura) bir narsa skanlaganida,
o'qilgan matnni webhook sifatida serverga POST qiladi.

Windows **Raw Input API** ishlatadi (RIDEV_INPUTSINK):
  - fokusda bo'lmasa ham, FONDA ishlaydi;
  - skanerni EGALLAB OLMAYDI -> boshqa dastur (masalan DYSOFT) baravar o'qiyveradi;
  - har bosilgan tugma qaysi qurilmadan kelganini biladi (hDevice).

Faqat Windows. Tashqi kutubxona KERAK EMAS (toza ctypes + urllib).
Ishga tushirish (Windows):   python scaner.py

Eslatma (macOS/Linux'da import xatosi beradi - bu normal, dastur Windows uchun).
"""

import ctypes
import json
import logging
import os
import sys
import threading
import time
import urllib.request
from ctypes import wintypes
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler

# ============================ SOZLAMALAR ============================
WEBHOOK_URL = "https://dahua.imb-api.uz/api/v1/fdb/backup/"

# Bo'sh = kompyuterdagi BARCHA klaviatura/skanerlarni tinglaydi (tavsiya).
# Aniq bir skaner uchun: uning qurilma yo'lidan bir bo'lakni yozing
# (har skanda log'da "device=..." ko'rinadi, masalan "VID_05E0" = Zebra/Symbol).
DEVICE_FILTER = ""      # bo'sh = barcha qurilmalar; ajratishni tezlik detektori qiladi

MIN_LENGTH = 2          # bundan qisqa (tasodifiy) kiritishni yubormaydi
SEND_TIMEOUT = 10       # webhook so'rovi timeout (sekund)

# --- Skaner / qo'lda yozishni tezlik bo'yicha ajratish ---
# QR/barcode skaner belgilarni juda tez "yozadi" (har biri millisekundlarda),
# odam esa sekin. Agar belgilararo ENG KATTA tanaffus shu chegaradan kichik bo'lsa,
# bu skaner deb hisoblanadi va webhook yuboriladi. Aks holda (odam yozgani) - yo'q.
SCAN_MAX_GAP = 0.06     # belgilararo eng katta ruxsat etilgan tanaffus (sekund). Katta = kengroq
IDLE_RESET = 0.5        # shu vaqtdan uzoq tanaffusdan keyin yangi kiritish boshlanadi (sekund)

# --- Klaviatura tartibi (til) ---
# Skaner belgilari TIZIMDAGI faol til tartibiga qarab o'qiladi. Agar Kirill/Ruscha
# tartib faol bo'lsa, skan KIRILCHADA chiqadi. Buni DOIMO ingliz (lotin) qilish uchun
# en-US tartibini majburlaymiz - tizimda qaysi til faolligidan qat'i nazar.
FORCE_KEYBOARD_LAYOUT = "00000409"   # en-US. Bo'sh "" = tizimning joriy tartibi
# ===================================================================


# --- Loglash (ko'rinmas/pythonw rejimida print ko'rinmaydi, shuning uchun faylga yozamiz) ---
def _setup_logging():
    """%LOCALAPPDATA%\\QRWebhook\\qr_webhook.log fayliga loglaydi (har bir PC'da ishlaydi)."""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    log_dir = os.path.join(base, "QRWebhook")
    try:
        os.makedirs(log_dir, exist_ok=True)
    except OSError:
        log_dir = os.path.dirname(os.path.abspath(__file__))
    log_path = os.path.join(log_dir, "qr_webhook.log")

    logger = logging.getLogger("qr_webhook")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
        # 1 MB x 3 fayl = log cheksiz o'smaydi
        fh = RotatingFileHandler(log_path, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
        # Konsol ochiq bo'lsa (python scaner.py), terminalga ham chiqarsin
        if sys.stdout is not None:
            sh = logging.StreamHandler(sys.stdout)
            sh.setFormatter(fmt)
            logger.addHandler(sh)
    return logger


log = _setup_logging()


# --- Faqat Windows tekshiruvi (boshqa OS'da tushunarli xato bersin) ---
if not sys.platform.startswith("win"):
    sys.exit("Bu dastur faqat Windows uchun (Raw Input API). Windows PC'da ishga tushiring.")

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
ULONG_PTR = ctypes.c_size_t

# ---- Windows konstantalari ----
WM_INPUT = 0x00FF
WM_DESTROY = 0x0002
RID_INPUT = 0x10000003
RIDI_DEVICENAME = 0x20000007
RIDEV_INPUTSINK = 0x00000100
RI_KEY_BREAK = 0x01           # 0 = key down, 1 = key up
HWND_MESSAGE = wintypes.HWND(-3)
KLF_NOTELLSHELL = 0x00000080  # tartibni yuklaganda Shell'ga xabar bermaslik

VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_LSHIFT = 0xA0
VK_RSHIFT = 0xA1
VK_CAPITAL = 0x14


# ---- Strukturalar ----
class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [
        ("usUsagePage", wintypes.USHORT),
        ("usUsage", wintypes.USHORT),
        ("dwFlags", wintypes.DWORD),
        ("hwndTarget", wintypes.HWND),
    ]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [
        ("dwType", wintypes.DWORD),
        ("dwSize", wintypes.DWORD),
        ("hDevice", wintypes.HANDLE),
        ("wParam", wintypes.WPARAM),
    ]


class RAWKEYBOARD(ctypes.Structure):
    _fields_ = [
        ("MakeCode", wintypes.USHORT),
        ("Flags", wintypes.USHORT),
        ("Reserved", wintypes.USHORT),
        ("VKey", wintypes.USHORT),
        ("Message", wintypes.UINT),
        ("ExtraInformation", wintypes.ULONG),
    ]


class RAWINPUT(ctypes.Structure):
    # Faqat klaviatura uchun ro'yxatdan o'tamiz, shuning uchun shu yetarli.
    _fields_ = [
        ("header", RAWINPUTHEADER),
        ("keyboard", RAWKEYBOARD),
    ]


WNDPROCTYPE = ctypes.WINFUNCTYPE(
    LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROCTYPE),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


# ---- API prototiplari (64-bit'da handle/pointer kesilmasligi uchun MUHIM) ----
user32.DefWindowProcW.restype = LRESULT
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

user32.RegisterClassW.restype = wintypes.ATOM
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]

user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]

user32.RegisterRawInputDevices.restype = wintypes.BOOL
user32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(RAWINPUTDEVICE), wintypes.UINT, wintypes.UINT]

user32.GetRawInputData.restype = wintypes.UINT
user32.GetRawInputData.argtypes = [
    wintypes.LPVOID, wintypes.UINT, wintypes.LPVOID,
    ctypes.POINTER(wintypes.UINT), wintypes.UINT,
]

user32.GetRawInputDeviceInfoW.restype = wintypes.UINT
user32.GetRawInputDeviceInfoW.argtypes = [
    wintypes.HANDLE, wintypes.UINT, wintypes.LPVOID, ctypes.POINTER(wintypes.UINT),
]

user32.ToUnicode.restype = ctypes.c_int
user32.ToUnicode.argtypes = [
    wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_ubyte),
    wintypes.LPWSTR, ctypes.c_int, wintypes.UINT,
]

# ToUnicodeEx - belgini ANIQ bir klaviatura tartibi (HKL) bilan o'qiydi (en-US majburlash uchun)
user32.ToUnicodeEx.restype = ctypes.c_int
user32.ToUnicodeEx.argtypes = [
    wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_ubyte),
    wintypes.LPWSTR, ctypes.c_int, wintypes.UINT, wintypes.HKL,
]

user32.LoadKeyboardLayoutW.restype = wintypes.HKL
user32.LoadKeyboardLayoutW.argtypes = [wintypes.LPCWSTR, wintypes.UINT]

user32.GetMessageW.argtypes = [wintypes.LPVOID, wintypes.HWND, wintypes.UINT, wintypes.UINT]

user32_GetModuleHandleW = kernel32.GetModuleHandleW
user32_GetModuleHandleW.restype = wintypes.HMODULE
user32_GetModuleHandleW.argtypes = [wintypes.LPCWSTR]


# ---- Holat ----
_buffers = {}                 # hDevice -> yig'ilayotgan matn
_char_times = {}              # hDevice -> har bir belgi bosilgan vaqt (perf_counter)
_device_names = {}            # hDevice -> qurilma yo'li (cache)
_kbd_state = (ctypes.c_ubyte * 256)()
_shift_down = False
_caps_on = False
_forced_hkl = None            # en-US klaviatura tartibi (HKL), bir marta yuklanadi


def get_layout():
    """Belgilarni o'qish uchun majburlangan klaviatura tartibini (HKL) qaytaradi.

    FORCE_KEYBOARD_LAYOUT belgilangan bo'lsa, o'sha tartibni (masalan en-US) yuklab
    keshlaydi. Bo'sh bo'lsa None qaytaradi (tizimning joriy tartibi ishlatiladi).
    """
    global _forced_hkl
    if not FORCE_KEYBOARD_LAYOUT:
        return None
    if _forced_hkl is None:
        _forced_hkl = user32.LoadKeyboardLayoutW(FORCE_KEYBOARD_LAYOUT, KLF_NOTELLSHELL)
        if not _forced_hkl:
            log.error("en-US tartibini (%s) yuklab bo'lmadi - joriy tartib ishlatiladi",
                      FORCE_KEYBOARD_LAYOUT)
    return _forced_hkl


def device_name(hDevice):
    r"""hDevice -> qurilma yo'li (\\?\HID#VID_xxxx...). Loglash/filtr uchun."""
    if hDevice in _device_names:
        return _device_names[hDevice]
    size = wintypes.UINT(0)
    user32.GetRawInputDeviceInfoW(hDevice, RIDI_DEVICENAME, None, ctypes.byref(size))
    name = "?"
    if size.value:
        buf = ctypes.create_unicode_buffer(size.value + 1)
        if user32.GetRawInputDeviceInfoW(hDevice, RIDI_DEVICENAME, buf, ctypes.byref(size)) != 0xFFFFFFFF:
            name = buf.value
    _device_names[hDevice] = name
    return name


def vk_to_char(vkey, scancode):
    """Virtual key -> belgi (majburlangan/joriy klaviatura tartibi + shift/caps bilan)."""
    _kbd_state[VK_SHIFT] = 0x80 if _shift_down else 0x00
    _kbd_state[VK_CAPITAL] = 0x01 if _caps_on else 0x00
    out = ctypes.create_unicode_buffer(8)
    hkl = get_layout()
    if hkl:
        # en-US tartibini majburlaymiz - skan tizim tilidan qat'i nazar lotin/ingliz bo'ladi
        n = user32.ToUnicodeEx(vkey, scancode, _kbd_state, out, len(out), 0, hkl)
    else:
        n = user32.ToUnicode(vkey, scancode, _kbd_state, out, len(out), 0)
    if n == 1:
        return out.value
    return ""


def send_webhook(text, dev):
    """Skan natijasini serverga POST qiladi (alohida thread'da)."""
    payload = {
        "event": "qr_scan",
        "data": text,
        "device": dev,
        "scanned_at": datetime.now(timezone.utc).isoformat(),
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        WEBHOOK_URL, data=body, method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(req, timeout=SEND_TIMEOUT) as resp:
            log.info("POST OK  HTTP %s  (%d bayt)", resp.status, len(body))
    except Exception as exc:  # noqa: BLE001 - birinchi versiyada hamma xatoni ko'rsatamiz
        log.error("POST XATO: %s", exc)


def looks_like_scanner(times):
    """Belgilar tezligiga qarab: skaner (True) yoki qo'lda yozilgan (False)?

    Skaner butun kodni millisekundlarda "yozadi", shuning uchun belgilararo ENG KATTA
    tanaffus ham juda kichik bo'ladi. Odam esa hech bo'lmaganda bir joyda to'xtaydi.
    """
    if len(times) < 2:
        return False  # bitta belgi - tezlikni o'lchab bo'lmaydi, skaner kodlari uzun
    max_gap = max(times[i + 1] - times[i] for i in range(len(times) - 1))
    return max_gap <= SCAN_MAX_GAP


def handle_key(hDevice, vkey, flags, scancode):
    global _shift_down, _caps_on

    key_up = bool(flags & RI_KEY_BREAK)

    # Modifikatorlarni kuzatamiz
    if vkey in (VK_SHIFT, VK_LSHIFT, VK_RSHIFT):
        _shift_down = not key_up
        return
    if vkey == VK_CAPITAL:
        if not key_up:
            _caps_on = not _caps_on
        return

    if key_up:
        return  # faqat key-down'ni qayta ishlaymiz

    if vkey == VK_RETURN:
        text = _buffers.pop(hDevice, "")
        times = _char_times.pop(hDevice, [])
        dev = device_name(hDevice)
        if DEVICE_FILTER and DEVICE_FILTER not in dev:
            return
        if len(text) < MIN_LENGTH:
            return
        # Faqat skaner tezligida kiritilgani yuboriladi (qo'lda yozilgani - yo'q)
        if not looks_like_scanner(times):
            log.info("[O'TKAZILMADI] qo'lda yozilgan ko'rinadi (%d belgi)", len(text))
            return
        log.info("[SKAN] device=%s data=%r", dev, text)
        threading.Thread(target=send_webhook, args=(text, dev), daemon=True).start()
        return

    ch = vk_to_char(vkey, scancode)
    if ch:
        now = time.perf_counter()
        # Uzoq tanaffusdan keyin (>IDLE_RESET) eski yarim kiritishni tashlab, yangidan boshlaymiz
        prev = _char_times.get(hDevice)
        if prev and now - prev[-1] > IDLE_RESET:
            _buffers[hDevice] = ""
            _char_times[hDevice] = []
        _buffers[hDevice] = _buffers.get(hDevice, "") + ch
        _char_times.setdefault(hDevice, []).append(now)


@WNDPROCTYPE
def wnd_proc(hwnd, msg, wparam, lparam):
    if msg == WM_INPUT:
        size = wintypes.UINT(0)
        hdr = ctypes.sizeof(RAWINPUTHEADER)
        user32.GetRawInputData(lparam, RID_INPUT, None, ctypes.byref(size), hdr)
        buf = (ctypes.c_byte * size.value)()
        if user32.GetRawInputData(lparam, RID_INPUT, buf, ctypes.byref(size), hdr) == size.value:
            ri = ctypes.cast(buf, ctypes.POINTER(RAWINPUT)).contents
            if ri.header.dwType == 1:  # RIM_TYPEKEYBOARD
                kb = ri.keyboard
                handle_key(ri.header.hDevice, kb.VKey, kb.Flags, kb.MakeCode)
        return 0
    if msg == WM_DESTROY:
        user32.PostQuitMessage(0)
        return 0
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def main():
    hinst = kernel32.GetModuleHandleW(None)
    class_name = "QRWebhookWindow"

    wc = WNDCLASSW()
    wc.lpfnWndProc = wnd_proc
    wc.hInstance = hinst
    wc.lpszClassName = class_name
    if not user32.RegisterClassW(ctypes.byref(wc)):
        raise ctypes.WinError(ctypes.get_last_error())

    # "Message-only" oyna (ko'rinmaydi, faqat xabar oladi)
    hwnd = user32.CreateWindowExW(
        0, class_name, "QR Webhook", 0, 0, 0, 0, 0,
        HWND_MESSAGE, None, hinst, None,
    )
    if not hwnd:
        raise ctypes.WinError(ctypes.get_last_error())

    rid = RAWINPUTDEVICE()
    rid.usUsagePage = 0x01      # Generic Desktop
    rid.usUsage = 0x06          # Keyboard
    rid.dwFlags = RIDEV_INPUTSINK
    rid.hwndTarget = hwnd
    if not user32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(RAWINPUTDEVICE)):
        raise ctypes.WinError(ctypes.get_last_error())

    log.info("=" * 60)
    log.info("QR -> Webhook ishga tushdi.")
    log.info("  Endpoint : %s", WEBHOOK_URL)
    log.info("  Filtr    : %s", DEVICE_FILTER or "(barcha qurilmalar)")
    log.info("  To'xtatish: Ctrl+C")
    log.info("=" * 60)

    # Xabar tsikli
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))


def run():
    try:
        main()
    except Exception:  # noqa: BLE001 - ko'rinmas rejimda xato yo'qolib ketmasin
        log.exception("Fatal xato - dastur to'xtadi")
        raise


if __name__ == "__main__":
    run()

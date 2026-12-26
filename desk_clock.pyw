# -*- coding: utf-8 -*-
"""副屏极简时钟：纯 Win32/GDI+ 软件渲染 + 原生 GUI 控制面板 + 托盘交互。

无浏览器内核、无 GPU 合成、无第三方依赖。背景与文字透明度独立可调。
热键：Ctrl+Alt+S 显示/隐藏面板；Ctrl+Alt+T 切换置顶；Ctrl+Alt+Q 退出。
配置持久化在同目录 clock.ini。
"""

import configparser
import ctypes
import os
import sys
import uuid
from ctypes import wintypes
from datetime import datetime

FROZEN = getattr(sys, "frozen", False)
BASE_DIR = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.abspath(__file__))
SELF_PATH = sys.executable if FROZEN else os.path.abspath(__file__)
INI_PATH = os.path.join(BASE_DIR, "clock.ini")

BASE_W, BASE_H, BASE_TIME, BASE_DATE = 1400, 540, 248, 56
ASPECTS = ("default", "4:3", "16:9", "16:10")
ASPECT_LABELS = ("默认宽屏", "4:3", "16:9", "16:10")
ASPECT_RATIO = {"4:3": 4.0 / 3.0, "16:9": 16.0 / 9.0, "16:10": 16.0 / 10.0}

DEFAULTS = {
    "aspect": "default",
    "width": str(BASE_W),
    "height": str(BASE_H),
    "time_size": str(BASE_TIME),
    "date_size": str(BASE_DATE),
    "time_font": "Bahnschrift Light",
    "date_font": "Microsoft YaHei UI Light",
    "bg_color": "#101826",
    "time_color": "#EFF6FF",
    "date_color": "#8BD8D0",
    "border_color": "#27405A",
    "alpha": "255",
    "text_alpha": "255",
    "show_seconds": "1",
    "topmost": "1",
    "click_through": "1",
    "offset_x": "0",
    "offset_y": "0",
    "pos_x": "",
    "pos_y": "",
}

config = configparser.ConfigParser()
if os.path.exists(INI_PATH):
    config.read(INI_PATH, encoding="utf-8")
if not config.has_section("Clock"):
    config["Clock"] = {}
for key, val in DEFAULTS.items():
    if key not in config["Clock"]:
        config["Clock"][key] = val


def save_config():
    with open(INI_PATH, "w", encoding="utf-8") as f:
        config.write(f)


save_config()
cfg = config["Clock"]

ASPECT = cfg.get("aspect", "default")
if ASPECT not in ASPECTS:
    ASPECT = "default"
WIDTH = max(320, cfg.getint("width"))
HEIGHT = max(180, cfg.getint("height"))
TIME_SIZE = max(24, cfg.getint("time_size"))
DATE_SIZE = max(16, cfg.getint("date_size"))
TIME_FONT = cfg.get("time_font")
DATE_FONT = cfg.get("date_font")
ALPHA = max(20, min(255, cfg.getint("alpha")))
TEXT_ALPHA = max(20, min(255, cfg.getint("text_alpha")))
SHOW_SECONDS = cfg.getboolean("show_seconds")
TOPMOST = cfg.getboolean("topmost")
CLICK_THROUGH = cfg.getboolean("click_through")
OFFSET_X = cfg.getint("offset_x")
OFFSET_Y = cfg.getint("offset_y")


def parse_abs_pos():
    try:
        return True, int(cfg["pos_x"]), int(cfg["pos_y"])
    except (KeyError, ValueError):
        return False, 0, 0


USE_ABS_POS, POS_X, POS_Y = parse_abs_pos()


def hex_to_rgb(value):
    s = value.strip().lstrip("#")
    if len(s) != 6:
        return (0x10, 0x18, 0x26)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def argb(alpha, rgb):
    return (alpha << 24) | (rgb[2] << 16) | (rgb[1] << 8) | rgb[0]


BG_RGB = hex_to_rgb(cfg.get("bg_color"))
TIME_RGB = hex_to_rgb(cfg.get("time_color"))
DATE_RGB = hex_to_rgb(cfg.get("date_color"))
BORDER_RGB = hex_to_rgb(cfg.get("border_color"))

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32
shell32 = ctypes.windll.shell32
comctl32 = ctypes.windll.comctl32
msimg32 = ctypes.windll.msimg32
gdiplus = ctypes.windll.gdiplus

user32.SetProcessDPIAware()
H = ctypes.c_void_p

# ---- Win32 结构 ----
class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long), ("top", ctypes.c_long),
        ("right", ctypes.c_long), ("bottom", ctypes.c_long),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND), ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM), ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD), ("pt", POINT),
    ]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT), ("style", wintypes.UINT),
        ("lpfnWndProc", ctypes.c_void_p), ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON), ("hCursor", H),
        ("hbrBackground", H), ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD), ("rcMonitor", RECT),
        ("rcWork", RECT), ("dwFlags", wintypes.DWORD),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD), ("hWnd", H), ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT),
        ("hIcon", H), ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256), ("uTimeout", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_ubyte * 16), ("hBalloonIcon", H),
    ]


class INITCOMMONCONTROLSEX(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("dwICC", wintypes.DWORD)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long), ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 1)]


class GdiplusStartupInput(ctypes.Structure):
    _fields_ = [
        ("GdiplusVersion", wintypes.UINT),
        ("DebugEventCallback", ctypes.c_void_p),
        ("SuppressBackgroundThread", wintypes.BOOL),
        ("SuppressExternalCodecs", wintypes.BOOL),
    ]


class RectF(ctypes.Structure):
    _fields_ = [
        ("X", ctypes.c_float), ("Y", ctypes.c_float),
        ("Width", ctypes.c_float), ("Height", ctypes.c_float),
    ]


WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)
MONITORENUMPROC = ctypes.WINFUNCTYPE(
    wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(RECT), wintypes.LPARAM
)

# ---- 常量 ----
WS_POPUP = 0x80000000
WS_CAPTION = 0x00C00000
WS_SYSMENU = 0x00080000
WS_CHILD = 0x40000000
WS_VISIBLE = 0x10000000
WS_TABSTOP = 0x00010000
WS_BORDER = 0x00800000
ES_AUTOHSCROLL = 0x00000080
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
GWL_EXSTYLE = -20
HWND_TOPMOST = H(-1)
HWND_NOTOPMOST = H(-2)
HWND_TOP = H(0)
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SW_HIDE = 0
SW_SHOW = 5
SW_RESTORE = 9

WM_NULL = 0x0000
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_SETTEXT = 0x000C
WM_SETFONT = 0x0030
WM_TIMER = 0x0113
WM_COMMAND = 0x0111
WM_HSCROLL = 0x0114
WM_HOTKEY = 0x0312
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_CTLCOLORSTATIC = 0x0138
ULW_ALPHA = 0x00000002
AC_SRC_ALPHA = 0x01
BI_RGB = 0
TRANSPARENT = 1

BS_AUTOCHECKBOX = 0x00000003
BS_PUSHBUTTON = 0x00000000
SS_LEFT = 0x00000000
CBS_DROPDOWNLIST = 0x00000003
CBN_SELCHANGE = 1
TBS_HORZ = 0x0000
TBS_AUTOTICKS = 0x0001
TBS_BOTH = 0x0008
TBM_GETPOS = 0x0400
TBM_SETPOS = 0x0405
TBM_SETRANGE = 0x0406
TBM_SETTICFREQ = 0x0414
CB_ADDSTRING = 0x0143
CB_SETCURSEL = 0x014E
CB_GETCURSEL = 0x0147
BM_GETCHECK = 0x00F0
BM_SETCHECK = 0x00F1
BM_CLICK = 0x00F5
BST_CHECKED = 1

MF_STRING = 0x0000
TPM_RIGHTBUTTON = 0x0002
NIM_ADD = 0x0000
NIM_DELETE = 0x0002
NIF_MESSAGE = 0x0001
NIF_ICON = 0x0002
NIF_TIP = 0x0004
IDI_APPLICATION = 32512
ICC_BAR_CLASSES = 0x00000004
COLOR_WINDOW = 5
COLOR_WINDOWTEXT = 8
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
VK_Q, VK_T, VK_S = 0x51, 0x54, 0x53

# GDI+ 常量
FONT_STYLE_REGULAR = 0
UNIT_PIXEL = 2
STRING_ALIGN_CENTER = 1

TRAY_MSG = 0x8001

# 控件 ID
ID_ASPECT_COMBO = 105
ID_SIZE_SLIDER = 101
ID_ALPHA_SLIDER = 102
ID_TEXT_ALPHA_SLIDER = 106
ID_SIZE_LABEL = 103
ID_ALPHA_LABEL = 104
ID_TEXT_ALPHA_LABEL = 107
ID_EDIT_X = 108
ID_EDIT_Y = 109
ID_CHK_SECONDS = 201
ID_CHK_TOPMOST = 202
ID_CHK_CLICK = 203
ID_CHK_AUTOSTART = 204
ID_CHK_STARTMENU = 205
ID_BTN_HIDE = 301
ID_BTN_QUIT = 302
ID_BTN_APPLY_POS = 303
ID_BTN_CENTER = 304
ID_MENU_SETTINGS = 1001
ID_MENU_QUIT = 1002

# ---- 函数声明 ----
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
]
user32.RegisterClassExW.restype = wintypes.ATOM
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.DefWindowProcW.argtypes = [H, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), H, wintypes.UINT, wintypes.UINT]
user32.DrawTextW.argtypes = [H, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(RECT), wintypes.UINT]
user32.GetClientRect.argtypes = [H, ctypes.POINTER(RECT)]
user32.InvalidateRect.argtypes = [H, ctypes.POINTER(RECT), wintypes.BOOL]
user32.GetMonitorInfoW.argtypes = [H, ctypes.POINTER(MONITORINFO)]
user32.SetWindowPos.argtypes = [H, H, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.GetWindowRect.argtypes = [H, ctypes.POINTER(RECT)]
user32.GetWindowTextW.argtypes = [H, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [H, ctypes.c_int]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [H, ctypes.c_int, ctypes.c_ssize_t]
user32.RegisterHotKey.argtypes = [H, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.SetTimer.argtypes = [H, ctypes.c_uint, wintypes.UINT, ctypes.c_void_p]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.SendMessageW.argtypes = [H, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.ShowWindow.argtypes = [H, ctypes.c_int]
user32.IsWindowVisible.argtypes = [H]
user32.SetForegroundWindow.argtypes = [H]
user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.CreatePopupMenu.restype = H
user32.AppendMenuW.argtypes = [H, wintypes.UINT, ctypes.c_uint, wintypes.LPCWSTR]
user32.TrackPopupMenu.argtypes = [H, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, H, ctypes.c_void_p]
user32.DestroyMenu.argtypes = [H]
user32.LoadIconW.restype = H
user32.LoadIconW.argtypes = [H, H]
user32.LoadImageW.restype = H
user32.LoadImageW.argtypes = [H, wintypes.LPCWSTR, wintypes.UINT,
                              ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.GetSysColorBrush.restype = H
user32.GetSysColorBrush.argtypes = [ctypes.c_int]
user32.GetSysColor.restype = wintypes.DWORD
user32.GetSysColor.argtypes = [ctypes.c_int]
user32.UpdateLayeredWindow.argtypes = [
    H, H, ctypes.POINTER(POINT), ctypes.POINTER(SIZE), H,
    ctypes.POINTER(POINT), wintypes.DWORD, ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
]
user32.GetDC.argtypes = [H]
user32.GetDC.restype = H
user32.ReleaseDC.argtypes = [H, H]
user32.RegisterWindowMessageW.restype = wintypes.UINT
user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]

shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
comctl32.InitCommonControlsEx.argtypes = [ctypes.POINTER(INITCOMMONCONTROLSEX)]

gdi32.CreateFontW.restype = wintypes.HFONT
gdi32.CreateFontW.argtypes = [
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
    wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
    wintypes.LPCWSTR,
]
gdi32.SelectObject.argtypes = [H, H]
gdi32.SetTextColor.argtypes = [H, wintypes.COLORREF]
gdi32.SetBkMode.argtypes = [H, ctypes.c_int]
gdi32.DeleteObject.argtypes = [H]
gdi32.CreateCompatibleDC.argtypes = [H]
gdi32.CreateCompatibleDC.restype = H
gdi32.CreateDIBSection.argtypes = [
    H, ctypes.POINTER(BITMAPINFO), wintypes.UINT, ctypes.POINTER(H), H, wintypes.DWORD
]
gdi32.CreateDIBSection.restype = H
gdi32.DeleteDC.argtypes = [H]
msimg32.AlphaBlend.argtypes = [
    H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, BLENDFUNCTION
]

# GDI+ 函数
gdiplus.GdiplusStartup.argtypes = [ctypes.POINTER(ctypes.c_size_t),
                                   ctypes.POINTER(GdiplusStartupInput), ctypes.c_void_p]
gdiplus.GdiplusShutdown.argtypes = [ctypes.c_size_t]
gdiplus.GdipCreateFromHDC.argtypes = [H, ctypes.POINTER(H)]
gdiplus.GdipDeleteGraphics.argtypes = [H]
gdiplus.GdipGraphicsClear.argtypes = [H, wintypes.DWORD]
gdiplus.GdipCreateSolidFill.argtypes = [wintypes.DWORD, ctypes.POINTER(H)]
gdiplus.GdipDeleteBrush.argtypes = [H]
gdiplus.GdipCreatePen1.argtypes = [wintypes.DWORD, ctypes.c_float, ctypes.c_int, ctypes.POINTER(H)]
gdiplus.GdipDeletePen.argtypes = [H]
gdiplus.GdipDrawRectangle.argtypes = [H, H, ctypes.c_float, ctypes.c_float,
                                      ctypes.c_float, ctypes.c_float]
gdiplus.GdipCreateFontFamilyFromName.argtypes = [wintypes.LPCWSTR, H, ctypes.POINTER(H)]
gdiplus.GdipDeleteFontFamily.argtypes = [H]
gdiplus.GdipCreateFont.argtypes = [H, ctypes.c_float, ctypes.c_int, ctypes.c_int, ctypes.POINTER(H)]
gdiplus.GdipDeleteFont.argtypes = [H]
gdiplus.GdipCreateStringFormat.argtypes = [ctypes.c_int, wintypes.WORD, ctypes.POINTER(H)]
gdiplus.GdipDeleteStringFormat.argtypes = [H]
gdiplus.GdipSetStringFormatAlign.argtypes = [H, ctypes.c_int]
gdiplus.GdipSetStringFormatLineAlign.argtypes = [H, ctypes.c_int]
gdiplus.GdipDrawString.argtypes = [H, wintypes.LPCWSTR, ctypes.c_int, H,
                                   ctypes.POINTER(RectF), H, H]

iccex = INITCOMMONCONTROLSEX()
iccex.dwSize = ctypes.sizeof(INITCOMMONCONTROLSEX)
iccex.dwICC = ICC_BAR_CLASSES
comctl32.InitCommonControlsEx(ctypes.byref(iccex))

_gdiplus_token = ctypes.c_size_t()
_gp_input = GdiplusStartupInput()
_gp_input.GdiplusVersion = 1
gdiplus.GdiplusStartup(ctypes.byref(_gdiplus_token), ctypes.byref(_gp_input), None)

CLOCK_HWND = None
PANEL_HWND = None
TRAY_HWND = None
TASKBAR_CREATED_MSG = user32.RegisterWindowMessageW("TaskbarCreated")

UI_FONT = gdi32.CreateFontW(
    -15, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 0, 0, "Microsoft YaHei UI"
)
CTRL = {}

# 分层绘制用的内存 DC / DIB
MEM_DC = None
MEM_BMP = None
MEM_OLD_BMP = None
MEM_W = 0
MEM_H = 0
BLEND = BLENDFUNCTION(0, 0, 255, AC_SRC_ALPHA)
FAMILY_CACHE = {}


def get_font_family(name, fallbacks):
    for candidate in (name,) + tuple(fallbacks):
        if candidate in FAMILY_CACHE:
            fam = FAMILY_CACHE[candidate]
            if fam:
                return fam
            continue
        fam = H()
        status = gdiplus.GdipCreateFontFamilyFromName(candidate, None, ctypes.byref(fam))
        FAMILY_CACHE[candidate] = fam if status == 0 else None
        if status == 0:
            return fam
    return None


def ensure_mem_surface(w, h):
    global MEM_DC, MEM_BMP, MEM_OLD_BMP, MEM_W, MEM_H
    if MEM_DC and MEM_W == w and MEM_H == h:
        return True
    if MEM_DC:
        if MEM_OLD_BMP:
            gdi32.SelectObject(MEM_DC, MEM_OLD_BMP)
            MEM_OLD_BMP = None
        if MEM_BMP:
            gdi32.DeleteObject(MEM_BMP)
            MEM_BMP = None
        gdi32.DeleteDC(MEM_DC)
        MEM_DC = None
    MEM_DC = gdi32.CreateCompatibleDC(None)
    if not MEM_DC:
        return False
    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = w
    bmi.bmiHeader.biHeight = -h  # top-down
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = BI_RGB
    bits = H()
    MEM_BMP = gdi32.CreateDIBSection(MEM_DC, ctypes.byref(bmi), BI_RGB,
                                     ctypes.byref(bits), None, 0)
    if not MEM_BMP:
        return False
    MEM_OLD_BMP = gdi32.SelectObject(MEM_DC, MEM_BMP)
    MEM_W, MEM_H = w, h
    return True


def draw_gdiplus_text(graphics, text, font_family, size_px, color_argb, rect):
    if not font_family or size_px < 8:
        return
    font = H()
    brush = H()
    sf = H()
    if gdiplus.GdipCreateFont(font_family, float(size_px), FONT_STYLE_REGULAR,
                              UNIT_PIXEL, ctypes.byref(font)) != 0:
        return
    if gdiplus.GdipCreateSolidFill(color_argb, ctypes.byref(brush)) != 0:
        gdiplus.GdipDeleteFont(font)
        return
    if gdiplus.GdipCreateStringFormat(0, 0, ctypes.byref(sf)) == 0:
        gdiplus.GdipSetStringFormatAlign(sf, STRING_ALIGN_CENTER)
        gdiplus.GdipSetStringFormatLineAlign(sf, STRING_ALIGN_CENTER)
    layout = RectF(float(rect[0]), float(rect[1]), float(rect[2]), float(rect[3]))
    buf = ctypes.create_unicode_buffer(text)
    gdiplus.GdipDrawString(graphics, buf, -1, font, ctypes.byref(layout), sf or None, brush)
    if sf:
        gdiplus.GdipDeleteStringFormat(sf)
    gdiplus.GdipDeleteBrush(brush)
    gdiplus.GdipDeleteFont(font)


def render_clock(hwnd):
    if not ensure_mem_surface(WIDTH, HEIGHT):
        return
    graphics = H()
    if gdiplus.GdipCreateFromHDC(MEM_DC, ctypes.byref(graphics)) != 0:
        return
    try:
        gdiplus.GdipGraphicsClear(graphics, argb(ALPHA, BG_RGB))
        pen = H()
        if gdiplus.GdipCreatePen1(argb(min(255, ALPHA + 30), BORDER_RGB), 1.0,
                                  UNIT_PIXEL, ctypes.byref(pen)) == 0:
            gdiplus.GdipDrawRectangle(graphics, pen, 0.5, 0.5,
                                      float(WIDTH - 1), float(HEIGHT - 1))
            gdiplus.GdipDeletePen(pen)

        now = datetime.now()
        time_text = now.strftime("%H:%M:%S") if SHOW_SECONDS else now.strftime("%H:%M")
        week = "星期" + "一二三四五六日"[now.weekday()]
        date_text = f"{now.year}年{now.month}月{now.day}日   {week}"

        time_family = get_font_family(TIME_FONT, ("Bahnschrift", "Segoe UI Light", "Segoe UI"))
        date_family = get_font_family(DATE_FONT, ("Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"))

        draw_gdiplus_text(
            graphics, time_text, time_family, TIME_SIZE,
            argb(TEXT_ALPHA, TIME_RGB),
            (0, HEIGHT * 0.06, WIDTH, HEIGHT * 0.58),
        )
        draw_gdiplus_text(
            graphics, date_text, date_family, DATE_SIZE,
            argb(TEXT_ALPHA, DATE_RGB),
            (0, HEIGHT * 0.64, WIDTH, HEIGHT * 0.30),
        )
    finally:
        gdiplus.GdipDeleteGraphics(graphics)

    hdc = user32.GetDC(hwnd)
    if hdc:
        sz = SIZE(WIDTH, HEIGHT)
        src = POINT(0, 0)
        user32.UpdateLayeredWindow(hwnd, hdc, None, ctypes.byref(sz),
                                   MEM_DC, ctypes.byref(src), 0,
                                   ctypes.byref(BLEND), ULW_ALPHA)
        user32.ReleaseDC(hwnd, hdc)


def find_monitor(prefer_secondary=True, want_1920x1200=False):
    monitors = []

    @MONITORENUMPROC
    def cb(hm, hdc, rc, lp):
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hm, ctypes.byref(info)):
            r = info.rcMonitor
            monitors.append((bool(info.dwFlags & 1), r.right - r.left,
                             r.bottom - r.top, r.left, r.top))
        return True

    user32.EnumDisplayMonitors(None, None, cb, 0)
    if not monitors:
        return (0, 0, 1920, 1200)
    if want_1920x1200:
        for m in monitors:
            if m[1] == 1920 and m[2] == 1200:
                return (m[3], m[4], m[1], m[2])
    pool = [m for m in monitors if (not m[0])] if prefer_secondary else [m for m in monitors if m[0]]
    if not pool:
        pool = monitors
    m = pool[0]
    return (m[3], m[4], m[1], m[2])


def centered_on_secondary(w, h):
    mx, my, mw, mh = find_monitor(True, True)
    return mx + (mw - w) // 2 + OFFSET_X, my + (mh - h) // 2 + OFFSET_Y


def add_control(parent, class_name, text, style, x, y, w, h, cid):
    ctrl = user32.CreateWindowExW(
        0, class_name, text, WS_CHILD | WS_VISIBLE | style,
        x, y, w, h, parent, H(cid), None, None
    )
    if ctrl:
        user32.SendMessageW(ctrl, WM_SETFONT, UI_FONT, 1)
    return ctrl


def set_text(hwnd, text):
    buf = ctypes.create_unicode_buffer(text)
    user32.SendMessageW(hwnd, WM_SETTEXT, 0, ctypes.addressof(buf))


def tray_add():
    # 挂在始终可见的时钟主窗口：屏幕外/隐藏窗口在 Win11 下收不到 Shell 回调
    nid = NOTIFYICONDATAW()
    nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
    nid.hWnd = CLOCK_HWND
    nid.uID = 1
    nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
    nid.uCallbackMessage = TRAY_MSG
    ico_path = os.path.join(BASE_DIR, "clock.ico")
    if not os.path.isfile(ico_path):
        ico_path = os.path.join(getattr(sys, "_MEIPASS", BASE_DIR), "clock.ico")
    nid.hIcon = user32.LoadImageW(None, ico_path, 1, 32, 32, 0x10) or user32.LoadIconW(None, H(IDI_APPLICATION))
    nid.szTip = "副屏时钟 · Ctrl+Alt+S 打开设置"
    shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))


def tray_remove():
    nid = NOTIFYICONDATAW()
    nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
    nid.hWnd = CLOCK_HWND
    nid.uID = 1
    shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))


def show_tray_menu():
    menu = user32.CreatePopupMenu()
    user32.AppendMenuW(menu, MF_STRING, ID_MENU_SETTINGS, "设置...")
    user32.AppendMenuW(menu, MF_STRING, ID_MENU_QUIT, "退出时钟")
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    user32.SetForegroundWindow(CLOCK_HWND)
    user32.TrackPopupMenu(menu, TPM_RIGHTBUTTON, pt.x, pt.y, 0, CLOCK_HWND, None)
    user32.PostMessageW(CLOCK_HWND, WM_NULL, 0, 0)
    user32.DestroyMenu(menu)


def toggle_panel():
    if user32.IsWindowVisible(PANEL_HWND):
        user32.ShowWindow(PANEL_HWND, SW_HIDE)
    else:
        user32.ShowWindow(PANEL_HWND, SW_RESTORE)
        user32.SetForegroundWindow(PANEL_HWND)


def scale_percent():
    return max(50, min(140, round(WIDTH * 100 / BASE_W / 5) * 5))


def compute_size(scale, aspect):
    base_w = BASE_W * scale / 100.0
    if aspect == "default":
        w = max(320, round(base_w / 10) * 10)
        h = max(180, round(BASE_H * scale / 100.0))
        time_size = max(40, min(round(BASE_TIME * scale / 100.0), int(h * 0.48)))
        date_size = max(18, min(round(BASE_DATE * scale / 100.0), int(h * 0.12)))
    else:
        ratio = ASPECT_RATIO[aspect]
        w, h = base_w, base_w / ratio
        if w > 1840:
            w, h = 1840.0, 1840.0 / ratio
        if h > 1120:
            h, w = 1120.0, 1120.0 * ratio
        w = max(320, round(w / 10) * 10)
        h = max(180, round(h))
        time_size = max(40, min(int(w * 0.18), int(h * 0.50)))
        date_size = max(18, min(int(h * 0.09), 72))
    return w, h, time_size, date_size


def clock_position(w, h):
    return (POS_X, POS_Y) if USE_ABS_POS else centered_on_secondary(w, h)


def apply_layout(scale=None, aspect=None):
    global WIDTH, HEIGHT, TIME_SIZE, DATE_SIZE, ASPECT
    if scale is None:
        scale = scale_percent()
    if aspect is None:
        aspect = ASPECT
    ASPECT = aspect
    WIDTH, HEIGHT, TIME_SIZE, DATE_SIZE = compute_size(scale, aspect)
    x, y = clock_position(WIDTH, HEIGHT)
    ex_is_top = user32.GetWindowLongPtrW(CLOCK_HWND, GWL_EXSTYLE) & WS_EX_TOPMOST
    user32.SetWindowPos(CLOCK_HWND, HWND_TOPMOST if ex_is_top else HWND_NOTOPMOST,
                        x, y, WIDTH, HEIGHT, SWP_NOACTIVATE)
    cfg["aspect"], cfg["width"], cfg["height"] = ASPECT, str(WIDTH), str(HEIGHT)
    cfg["time_size"], cfg["date_size"] = str(TIME_SIZE), str(DATE_SIZE)
    save_config()
    render_clock(CLOCK_HWND)


def apply_alpha(alpha):
    global ALPHA
    ALPHA = max(20, min(255, int(alpha)))
    cfg["alpha"] = str(ALPHA)
    save_config()
    render_clock(CLOCK_HWND)


def apply_text_alpha(alpha):
    global TEXT_ALPHA
    TEXT_ALPHA = max(20, min(255, int(alpha)))
    cfg["text_alpha"] = str(TEXT_ALPHA)
    save_config()
    render_clock(CLOCK_HWND)


def apply_topmost(enabled):
    global TOPMOST
    TOPMOST = bool(enabled)
    user32.SetWindowPos(CLOCK_HWND, HWND_TOPMOST if TOPMOST else HWND_NOTOPMOST,
                        0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    cfg["topmost"] = "1" if TOPMOST else "0"
    save_config()


def apply_click_through(enabled):
    global CLICK_THROUGH
    CLICK_THROUGH = bool(enabled)
    ex = user32.GetWindowLongPtrW(CLOCK_HWND, GWL_EXSTYLE)
    ex = (ex | WS_EX_TRANSPARENT) if CLICK_THROUGH else (ex & ~WS_EX_TRANSPARENT)
    user32.SetWindowLongPtrW(CLOCK_HWND, GWL_EXSTYLE, ex)
    user32.SetWindowPos(CLOCK_HWND, None, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED)
    cfg["click_through"] = "1" if CLICK_THROUGH else "0"
    save_config()


def get_edit_int(hwnd):
    buf = ctypes.create_unicode_buffer(64)
    user32.GetWindowTextW(hwnd, buf, 64)
    return int(buf.value.strip())


def apply_position(x, y):
    global USE_ABS_POS, POS_X, POS_Y
    USE_ABS_POS, POS_X, POS_Y = True, int(x), int(y)
    user32.SetWindowPos(CLOCK_HWND, None, POS_X, POS_Y, 0, 0,
                        SWP_NOSIZE | SWP_NOACTIVATE)
    cfg["pos_x"], cfg["pos_y"] = str(POS_X), str(POS_Y)
    save_config()


def reset_position():
    global USE_ABS_POS, POS_X, POS_Y
    USE_ABS_POS = False
    x, y = centered_on_secondary(WIDTH, HEIGHT)
    user32.SetWindowPos(CLOCK_HWND, None, x, y, 0, 0,
                        SWP_NOSIZE | SWP_NOACTIVATE)
    cfg["pos_x"], cfg["pos_y"] = "", ""
    save_config()
    set_text(CTRL["edit_x"], str(x))
    set_text(CTRL["edit_y"], str(y))


def start_menu_dir():
    return os.path.join(
        os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs"
    )


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _guid(s):
    return _GUID.from_buffer_copy(uuid.UUID(s).bytes_le)


def _vcall(ptr, idx, restype, *argtypes):
    vtbl = ctypes.cast(
        ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p)).contents,
        ctypes.POINTER(ctypes.c_void_p),
    )
    fn = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtbl[idx])
    return fn


def create_shortcut(path, target, args, icon, description, workdir):
    """用 IShellLinkW 创建 Windows 原生 .lnk：开始菜单可搜索、任务管理器可管理。"""
    ole32 = ctypes.windll.ole32
    ole32.CoInitialize(None)
    clsid = _guid("00021401-0000-0000-C000-000000000046")
    iid_sl = _guid("000214F9-0000-0000-C000-000000000046")
    iid_pf = _guid("0000010B-0000-0000-C000-000000000046")
    sl = ctypes.c_void_p()
    hr = ole32.CoCreateInstance(ctypes.byref(clsid), None, 1,
                                ctypes.byref(iid_sl), ctypes.byref(sl))
    if hr < 0:
        raise OSError(f"CoCreateInstance failed: {hr:#x}")
    try:
        _vcall(sl, 20, ctypes.c_long, wintypes.LPCWSTR)(sl, target)          # SetPath
        _vcall(sl, 11, ctypes.c_long, wintypes.LPCWSTR)(sl, args)            # SetArguments
        if icon:
            _vcall(sl, 17, ctypes.c_long, wintypes.LPCWSTR, ctypes.c_int)(sl, icon, 0)  # SetIconLocation
        _vcall(sl, 7, ctypes.c_long, wintypes.LPCWSTR)(sl, description)      # SetDescription
        _vcall(sl, 9, ctypes.c_long, wintypes.LPCWSTR)(sl, workdir)          # SetWorkingDirectory
        pf = ctypes.c_void_p()
        hr = _vcall(sl, 0, ctypes.c_long, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))(
            sl, ctypes.byref(iid_pf), ctypes.byref(pf)
        )  # QueryInterface(IPersistFile)
        if hr < 0:
            raise OSError(f"QueryInterface(IPersistFile) failed: {hr:#x}")
        try:
            hr = _vcall(pf, 6, ctypes.c_long, wintypes.LPCWSTR, wintypes.BOOL)(pf, path, 1)  # Save
            if hr < 0:
                raise OSError(f"IPersistFile.Save failed: {hr:#x}")
        finally:
            _vcall(pf, 2, ctypes.c_ulong)(pf)
    finally:
        _vcall(sl, 2, ctypes.c_ulong)(sl)


def startup_file():
    return os.path.join(start_menu_dir(), "Startup", "副屏时钟.lnk")


def startmenu_file():
    return os.path.join(start_menu_dir(), "副屏时钟.lnk")


def is_autostart():
    return os.path.isfile(startup_file())


def is_startmenu():
    return os.path.isfile(startmenu_file())


def _remove_legacy_vbs():
    """清理上一版遗留的 VBS 入口（不被开始菜单索引，且依赖脚本宿主）。"""
    for p in (
        os.path.join(start_menu_dir(), "Startup", "DeskClockStartup.vbs"),
        os.path.join(start_menu_dir(), "副屏时钟.vbs"),
    ):
        if os.path.isfile(p):
            os.remove(p)


def set_launcher(path, enabled):
    _remove_legacy_vbs()
    if enabled:
        target = SELF_PATH
        if not FROZEN and os.path.basename(target).lower() == "python.exe":
            target = os.path.join(os.path.dirname(target), "pythonw.exe")
        args = "" if FROZEN else f'"{SELF_PATH}"'
        icon = os.path.join(BASE_DIR, "clock.ico")
        if not os.path.isfile(icon):
            icon = os.path.join(getattr(sys, "_MEIPASS", BASE_DIR), "clock.ico")
        create_shortcut(
            path, target, args,
            icon if os.path.isfile(icon) else "",
            "副屏时钟 · 手动启动", BASE_DIR,
        )
    elif os.path.isfile(path):
        os.remove(path)  # 只删除本程序自己创建的文件，不碰其他启动项/快捷方式


def refresh_launcher_targets():
    """已注册的入口自动改指向当前运行的程序（源码版 / 便携版之间切换不失效）。"""
    for path in (startup_file(), startmenu_file()):
        if os.path.isfile(path):
            set_launcher(path, True)


def sync_panel_labels():
    s = scale_percent()
    user32.SendMessageW(CTRL["size_slider"], TBM_SETPOS, 1, s)
    user32.SendMessageW(CTRL["alpha_slider"], TBM_SETPOS, 1, ALPHA)
    user32.SendMessageW(CTRL["text_alpha_slider"], TBM_SETPOS, 1, TEXT_ALPHA)
    user32.SendMessageW(CTRL["aspect_combo"], CB_SETCURSEL, ASPECTS.index(ASPECT), 0)
    set_text(CTRL["size_label"], f"{s}%  ({WIDTH}×{HEIGHT})")
    set_text(CTRL["alpha_label"], f"{round(ALPHA * 100 / 255)}%")
    set_text(CTRL["text_alpha_label"], f"{round(TEXT_ALPHA * 100 / 255)}%")
    user32.SendMessageW(CTRL["chk_seconds"], BM_SETCHECK, BST_CHECKED if SHOW_SECONDS else 0, 0)
    user32.SendMessageW(CTRL["chk_topmost"], BM_SETCHECK, BST_CHECKED if TOPMOST else 0, 0)
    user32.SendMessageW(CTRL["chk_click"], BM_SETCHECK, BST_CHECKED if CLICK_THROUGH else 0, 0)
    user32.SendMessageW(CTRL["chk_autostart"], BM_SETCHECK, BST_CHECKED if is_autostart() else 0, 0)
    user32.SendMessageW(CTRL["chk_startmenu"], BM_SETCHECK, BST_CHECKED if is_startmenu() else 0, 0)
    r = RECT()
    user32.GetWindowRect(CLOCK_HWND, ctypes.byref(r))
    set_text(CTRL["edit_x"], str(r.left))
    set_text(CTRL["edit_y"], str(r.top))


def quit_app():
    tray_remove()  # 显式删除图标，避免留下点不动的僵尸托盘图标
    user32.PostQuitMessage(0)


def panel_proc(hwnd, msg, wparam, lparam):
    if msg == WM_CTLCOLORSTATIC:
        hdc = H(wparam)
        gdi32.SetBkMode(hdc, TRANSPARENT)
        gdi32.SetTextColor(hdc, user32.GetSysColor(COLOR_WINDOWTEXT))
        return user32.GetSysColorBrush(COLOR_WINDOW)
    if msg == WM_CLOSE:
        user32.ShowWindow(hwnd, SW_HIDE)
        return 0
    if msg == WM_COMMAND:
        cid = wparam & 0xFFFF
        code = (wparam >> 16) & 0xFFFF
        if cid == ID_ASPECT_COMBO and code == CBN_SELCHANGE:
            idx = user32.SendMessageW(CTRL["aspect_combo"], CB_GETCURSEL, 0, 0)
            if 0 <= idx < len(ASPECTS):
                apply_layout(None, ASPECTS[idx])
                set_text(CTRL["size_label"], f"{scale_percent()}%  ({WIDTH}×{HEIGHT})")
            return 0
        if cid == ID_BTN_HIDE:
            user32.ShowWindow(hwnd, SW_HIDE)
            return 0
        if cid == ID_BTN_QUIT:
            quit_app()
            return 0
        if cid == ID_CHK_SECONDS:
            global SHOW_SECONDS
            SHOW_SECONDS = user32.SendMessageW(CTRL["chk_seconds"], BM_GETCHECK, 0, 0) == BST_CHECKED
            cfg["show_seconds"] = "1" if SHOW_SECONDS else "0"
            save_config()
            render_clock(CLOCK_HWND)
            return 0
        if cid == ID_CHK_TOPMOST:
            apply_topmost(user32.SendMessageW(CTRL["chk_topmost"], BM_GETCHECK, 0, 0) == BST_CHECKED)
            return 0
        if cid == ID_CHK_CLICK:
            apply_click_through(user32.SendMessageW(CTRL["chk_click"], BM_GETCHECK, 0, 0) == BST_CHECKED)
            return 0
        if cid == ID_CHK_AUTOSTART:
            set_launcher(startup_file(),
                         user32.SendMessageW(CTRL["chk_autostart"], BM_GETCHECK, 0, 0) == BST_CHECKED)
            return 0
        if cid == ID_CHK_STARTMENU:
            set_launcher(startmenu_file(),
                         user32.SendMessageW(CTRL["chk_startmenu"], BM_GETCHECK, 0, 0) == BST_CHECKED)
            return 0
        if cid == ID_BTN_APPLY_POS:
            try:
                apply_position(get_edit_int(CTRL["edit_x"]), get_edit_int(CTRL["edit_y"]))
            except ValueError:
                pass
            return 0
        if cid == ID_BTN_CENTER:
            reset_position()
            return 0
    if msg == WM_HSCROLL:
        src = lparam
        if src == CTRL["size_slider"]:
            s = user32.SendMessageW(CTRL["size_slider"], TBM_GETPOS, 0, 0)
            apply_layout(s, ASPECT)
            set_text(CTRL["size_label"], f"{s}%  ({WIDTH}×{HEIGHT})")
            return 0
        if src == CTRL["alpha_slider"]:
            a = user32.SendMessageW(CTRL["alpha_slider"], TBM_GETPOS, 0, 0)
            apply_alpha(a)
            set_text(CTRL["alpha_label"], f"{round(ALPHA * 100 / 255)}%")
            return 0
        if src == CTRL["text_alpha_slider"]:
            a = user32.SendMessageW(CTRL["text_alpha_slider"], TBM_GETPOS, 0, 0)
            apply_text_alpha(a)
            set_text(CTRL["text_alpha_label"], f"{round(TEXT_ALPHA * 100 / 255)}%")
            return 0
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def clock_proc(hwnd, msg, wparam, lparam):
    if msg == TASKBAR_CREATED_MSG:
        tray_add()
        return 0
    if msg == TRAY_MSG:
        ev = wparam & 0xFFFF
        if ev == WM_LBUTTONDBLCLK:
            toggle_panel()
        elif ev == WM_RBUTTONUP:
            show_tray_menu()
        return 0
    if msg == WM_COMMAND:
        cid = wparam & 0xFFFF
        if cid == ID_MENU_SETTINGS:
            toggle_panel()
            return 0
        if cid == ID_MENU_QUIT:
            quit_app()
            return 0
    if msg == WM_TIMER:
        render_clock(hwnd)
        return 0
    if msg == WM_HOTKEY:
        if wparam == 1:
            quit_app()
            return 0
        if wparam == 2:
            apply_topmost(not (user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST))
            sync_panel_labels()
            return 0
        if wparam == 3:
            toggle_panel()
            return 0
    if msg == WM_DESTROY:
        user32.PostQuitMessage(0)
        return 0
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def register_class(h_instance, name, proc, background=None):
    cls = WNDCLASSEXW()
    cls.cbSize = ctypes.sizeof(WNDCLASSEXW)
    cls.lpfnWndProc = ctypes.cast(proc, ctypes.c_void_p)
    cls.hInstance = h_instance
    cls.hbrBackground = background if background else user32.GetSysColorBrush(COLOR_WINDOW)
    cls.lpszClassName = name
    user32.RegisterClassExW(ctypes.byref(cls))
    return cls


def main():
    global CLOCK_HWND, PANEL_HWND, TRAY_HWND
    if user32.FindWindowW("AsukaDeskClockClass", None):
        return  # 单实例

    h_instance = kernel32.GetModuleHandleW(None)
    _clock_cb, _panel_cb = WNDPROC(clock_proc), WNDPROC(panel_proc)
    clock_cls = register_class(h_instance, "AsukaDeskClockClass", _clock_cb)
    panel_cls = register_class(h_instance, "AsukaClockPanelClass", _panel_cb)

    x, y = clock_position(WIDTH, HEIGHT)
    ex_style = WS_EX_TOOLWINDOW | WS_EX_LAYERED
    if TOPMOST:
        ex_style |= WS_EX_TOPMOST
    if CLICK_THROUGH:
        ex_style |= WS_EX_TRANSPARENT
    CLOCK_HWND = user32.CreateWindowExW(
        ex_style, clock_cls.lpszClassName, "DeskClock",
        WS_POPUP | WS_VISIBLE, x, y, WIDTH, HEIGHT, None, None, h_instance, None
    )
    if not CLOCK_HWND:
        return
    render_clock(CLOCK_HWND)
    user32.SetTimer(CLOCK_HWND, 1, 1000, None)
    user32.RegisterHotKey(CLOCK_HWND, 1, MOD_CONTROL | MOD_ALT, VK_Q)
    user32.RegisterHotKey(CLOCK_HWND, 2, MOD_CONTROL | MOD_ALT, VK_T)
    user32.RegisterHotKey(CLOCK_HWND, 3, MOD_CONTROL | MOD_ALT, VK_S)

    px, py, pw, ph = find_monitor(False, False)
    PW, PH = 560, 530
    PANEL_HWND = user32.CreateWindowExW(
        WS_EX_TOPMOST, panel_cls.lpszClassName, "副屏时钟 · 设置",
        WS_CAPTION | WS_SYSMENU, px + (pw - PW) // 2, py + (ph - PH) // 2,
        PW, PH, None, None, h_instance, None
    )
    if not PANEL_HWND:
        return

    add_control(PANEL_HWND, "STATIC", "副屏时钟设置", SS_LEFT, 20, 12, 480, 28, 0)

    add_control(PANEL_HWND, "STATIC", "窗口比例", SS_LEFT, 20, 56, 80, 26, 0)
    CTRL["aspect_combo"] = add_control(
        PANEL_HWND, "ComboBox", "", CBS_DROPDOWNLIST | WS_TABSTOP, 100, 52, 170, 28, ID_ASPECT_COMBO
    )
    for label in ASPECT_LABELS:
        buf = ctypes.create_unicode_buffer(label)
        user32.SendMessageW(CTRL["aspect_combo"], CB_ADDSTRING, 0, ctypes.addressof(buf))

    add_control(PANEL_HWND, "STATIC", "大小", SS_LEFT, 20, 102, 80, 26, 0)
    CTRL["size_label"] = add_control(PANEL_HWND, "STATIC", "", SS_LEFT, 360, 102, 165, 26, ID_SIZE_LABEL)
    add_control(PANEL_HWND, "STATIC", "窗口透明度", SS_LEFT, 20, 148, 90, 26, 0)
    CTRL["alpha_label"] = add_control(PANEL_HWND, "STATIC", "", SS_LEFT, 360, 148, 165, 26, ID_ALPHA_LABEL)
    add_control(PANEL_HWND, "STATIC", "文字透明度", SS_LEFT, 20, 194, 90, 26, 0)
    CTRL["text_alpha_label"] = add_control(PANEL_HWND, "STATIC", "", SS_LEFT, 360, 194, 165, 26, ID_TEXT_ALPHA_LABEL)

    CTRL["size_slider"] = add_control(
        PANEL_HWND, "msctls_trackbar32", "",
        TBS_HORZ | TBS_AUTOTICKS | TBS_BOTH | WS_TABSTOP, 110, 98, 240, 32, ID_SIZE_SLIDER
    )
    CTRL["alpha_slider"] = add_control(
        PANEL_HWND, "msctls_trackbar32", "",
        TBS_HORZ | TBS_AUTOTICKS | TBS_BOTH | WS_TABSTOP, 110, 144, 240, 32, ID_ALPHA_SLIDER
    )
    CTRL["text_alpha_slider"] = add_control(
        PANEL_HWND, "msctls_trackbar32", "",
        TBS_HORZ | TBS_AUTOTICKS | TBS_BOTH | WS_TABSTOP, 110, 190, 240, 32, ID_TEXT_ALPHA_SLIDER
    )
    for slider, lo, hi, freq in (
        (CTRL["size_slider"], 50, 140, 10),
        (CTRL["alpha_slider"], 20, 255, 25),
        (CTRL["text_alpha_slider"], 20, 255, 25),
    ):
        user32.SendMessageW(slider, TBM_SETRANGE, 1, (hi << 16) | lo)
        user32.SendMessageW(slider, TBM_SETTICFREQ, freq, 0)

    CTRL["chk_seconds"] = add_control(PANEL_HWND, "BUTTON", "显示秒", BS_AUTOCHECKBOX | WS_TABSTOP, 20, 238, 120, 26, ID_CHK_SECONDS)
    CTRL["chk_topmost"] = add_control(PANEL_HWND, "BUTTON", "窗口置顶", BS_AUTOCHECKBOX | WS_TABSTOP, 170, 238, 130, 26, ID_CHK_TOPMOST)
    CTRL["chk_click"] = add_control(PANEL_HWND, "BUTTON", "鼠标穿透", BS_AUTOCHECKBOX | WS_TABSTOP, 320, 238, 140, 26, ID_CHK_CLICK)
    CTRL["chk_autostart"] = add_control(PANEL_HWND, "BUTTON", "开机自启", BS_AUTOCHECKBOX | WS_TABSTOP, 20, 272, 140, 26, ID_CHK_AUTOSTART)
    CTRL["chk_startmenu"] = add_control(PANEL_HWND, "BUTTON", "开始菜单入口", BS_AUTOCHECKBOX | WS_TABSTOP, 175, 272, 150, 26, ID_CHK_STARTMENU)

    add_control(PANEL_HWND, "STATIC", "显示坐标", SS_LEFT, 20, 316, 80, 26, 0)
    add_control(PANEL_HWND, "STATIC", "X", SS_LEFT, 108, 316, 20, 26, 0)
    CTRL["edit_x"] = add_control(PANEL_HWND, "EDIT", "", WS_BORDER | WS_TABSTOP | ES_AUTOHSCROLL,
                                 128, 314, 70, 28, ID_EDIT_X)
    add_control(PANEL_HWND, "STATIC", "Y", SS_LEFT, 210, 316, 20, 26, 0)
    CTRL["edit_y"] = add_control(PANEL_HWND, "EDIT", "", WS_BORDER | WS_TABSTOP | ES_AUTOHSCROLL,
                                 230, 314, 80, 28, ID_EDIT_Y)
    add_control(PANEL_HWND, "BUTTON", "应用坐标", BS_PUSHBUTTON | WS_TABSTOP, 330, 312, 100, 30, ID_BTN_APPLY_POS)
    add_control(PANEL_HWND, "BUTTON", "居中副屏", BS_PUSHBUTTON | WS_TABSTOP, 440, 312, 100, 30, ID_BTN_CENTER)

    add_control(PANEL_HWND, "STATIC", "Ctrl+Alt+S 打开/隐藏面板    Ctrl+Alt+T 切换置顶",
                SS_LEFT, 20, 362, 520, 24, 0)
    add_control(PANEL_HWND, "STATIC", "Ctrl+Alt+Q 退出时钟    开始菜单可搜索「副屏时钟」手动拉起",
                SS_LEFT, 20, 386, 520, 24, 0)
    add_control(PANEL_HWND, "BUTTON", "隐藏面板", BS_PUSHBUTTON | WS_TABSTOP, 310, 440, 110, 30, ID_BTN_HIDE)
    add_control(PANEL_HWND, "BUTTON", "退出时钟", BS_PUSHBUTTON | WS_TABSTOP, 430, 440, 110, 30, ID_BTN_QUIT)

    refresh_launcher_targets()
    sync_panel_labels()
    tray_add()
    user32.ShowWindow(PANEL_HWND, SW_SHOW)

    msg = MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))


if __name__ == "__main__":
    main()

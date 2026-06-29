from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

ULONG_PTR = getattr(wintypes, "ULONG_PTR", ctypes.c_size_t)

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000

KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

VK_CONTROL = 0x11
VK_MENU = 0x12
VK_SHIFT = 0x10
VK_A = 0x41
VK_Q = 0x51
VK_RETURN = 0x0D
VK_DOWN = 0x28
VK_ESCAPE = 0x1B
VK_DELETE = 0x2E
VK_F5 = 0x74
VK_F12 = 0x7B
VK_HOME = 0x24
VK_END = 0x23

try:
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass

try:
    user32.SetCursorPos.argtypes = [wintypes.INT, wintypes.INT]
    user32.SetCursorPos.restype = wintypes.BOOL
except Exception:
    pass

try:
    user32.GetAsyncKeyState.argtypes = [wintypes.INT]
    user32.GetAsyncKeyState.restype = wintypes.SHORT
except Exception:
    pass


def is_key_down(vk: int) -> bool:
    try:
        return bool(int(user32.GetAsyncKeyState(int(vk))) & 0x8000)
    except Exception:
        return False


def emergency_stop_pressed() -> bool:
    if is_key_down(VK_F12):
        return True
    if is_key_down(VK_CONTROL) and is_key_down(VK_MENU) and is_key_down(VK_Q):
        return True
    if is_key_down(VK_CONTROL) and is_key_down(VK_SHIFT) and is_key_down(VK_ESCAPE):
        return True
    return False


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", INPUT_UNION)]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


def _send_input(*inputs: INPUT) -> None:
    n = len(inputs)
    arr = (INPUT * n)(*inputs)
    sent = user32.SendInput(n, arr, ctypes.sizeof(INPUT))
    if sent != n:
        raise ctypes.WinError(ctypes.get_last_error())


def _screen_size() -> tuple[int, int]:
    width = user32.GetSystemMetrics(0)
    height = user32.GetSystemMetrics(1)
    return int(width), int(height)


def _virtual_screen() -> tuple[int, int, int, int]:
    left = user32.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
    top = user32.GetSystemMetrics(77)  # SM_YVIRTUALSCREEN
    width = user32.GetSystemMetrics(78)  # SM_CXVIRTUALSCREEN
    height = user32.GetSystemMetrics(79)  # SM_CYVIRTUALSCREEN
    return int(left), int(top), int(width), int(height)


def _to_absolute(x: int, y: int) -> tuple[int, int]:
    left, top, width, height = _virtual_screen()
    rx = int(x) - int(left)
    ry = int(y) - int(top)
    rx = max(0, min(int(width) - 1, rx))
    ry = max(0, min(int(height) - 1, ry))
    ax = int(rx * 65535 / max(1, int(width) - 1))
    ay = int(ry * 65535 / max(1, int(height) - 1))
    return ax, ay


def move_mouse(x: int, y: int) -> None:
    try:
        ok = bool(user32.SetCursorPos(int(x), int(y)))
    except Exception:
        ok = False
    if ok:
        return
    ax, ay = _to_absolute(x, y)
    inp = INPUT(
        type=INPUT_MOUSE,
        union=INPUT_UNION(
            mi=MOUSEINPUT(
                dx=ax,
                dy=ay,
                mouseData=0,
                dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
                time=0,
                dwExtraInfo=0,
            )
        ),
    )
    _send_input(inp)


def left_click(x: int, y: int) -> None:
    move_mouse(x, y)
    time.sleep(0.08) # Pequena pausa após mover
    
    # Jitter leve para garantir que a UI reconheça o mouse
    move_mouse(x + 1, y + 1)
    time.sleep(0.02)
    move_mouse(x, y)
    time.sleep(0.05)
    
    down = INPUT(
        type=INPUT_MOUSE,
        union=INPUT_UNION(
            mi=MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_LEFTDOWN, time=0, dwExtraInfo=0)
        ),
    )
    _send_input(down)
    time.sleep(0.12) # Aumentado para garantir que a IQ Option registre a pressão
    up = INPUT(
        type=INPUT_MOUSE,
        union=INPUT_UNION(
            mi=MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_LEFTUP, time=0, dwExtraInfo=0)
        ),
    )
    _send_input(up)
    time.sleep(0.05)


def mouse_wheel(delta: int) -> None:
    inp = INPUT(
        type=INPUT_MOUSE,
        union=INPUT_UNION(
            mi=MOUSEINPUT(dx=0, dy=0, mouseData=int(delta), dwFlags=MOUSEEVENTF_WHEEL, time=0, dwExtraInfo=0)
        ),
    )
    _send_input(inp)


def key_down(vk: int) -> None:
    inp = INPUT(
        type=INPUT_KEYBOARD,
        union=INPUT_UNION(ki=KEYBDINPUT(wVk=vk, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)),
    )
    _send_input(inp)


def key_up(vk: int) -> None:
    inp = INPUT(
        type=INPUT_KEYBOARD,
        union=INPUT_UNION(ki=KEYBDINPUT(wVk=vk, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)),
    )
    _send_input(inp)


def send_backspace() -> None:
    # VK_BACK = 0x08
    key_down(0x08)
    key_up(0x08)


def send_delete() -> None:
    key_down(VK_DELETE)
    key_up(VK_DELETE)


def send_ctrl_a() -> None:
    key_down(VK_CONTROL)
    key_down(VK_A)
    key_up(VK_A)
    key_up(VK_CONTROL)


def send_enter() -> None:
    key_down(VK_RETURN)
    key_up(VK_RETURN)


def send_down() -> None:
    key_down(VK_DOWN)
    key_up(VK_DOWN)


def send_escape() -> None:
    key_down(VK_ESCAPE)
    key_up(VK_ESCAPE)


def send_f5() -> None:
    key_down(VK_F5)
    key_up(VK_F5)


def send_end() -> None:
    key_down(VK_END)
    key_up(VK_END)


def send_home() -> None:
    key_down(VK_HOME)
    key_up(VK_HOME)


def type_text(text: str) -> None:
    inputs: list[INPUT] = []
    for ch in text:
        code = ord(ch)
        down = INPUT(
            type=INPUT_KEYBOARD,
            union=INPUT_UNION(
                ki=KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0)
            ),
        )
        up = INPUT(
            type=INPUT_KEYBOARD,
            union=INPUT_UNION(
                ki=KEYBDINPUT(
                    wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, time=0, dwExtraInfo=0
                )
            ),
        )
        inputs.append(down)
        inputs.append(up)
    if inputs:
        _send_input(*inputs)


def get_cursor_pos() -> tuple[int, int]:
    pt = POINT()
    ok = user32.GetCursorPos(ctypes.byref(pt))
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())
    return int(pt.x), int(pt.y)


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


def find_window_rect(title_substring: str) -> tuple[int, int, int, int] | None:
    needle = (title_substring or "").strip().lower()
    if not needle:
        return None

    try:
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextLengthW.restype = wintypes.INT
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, wintypes.INT]
        user32.GetWindowTextW.restype = wintypes.INT
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
        user32.GetWindowRect.restype = wintypes.BOOL
        user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
        user32.GetClientRect.restype = wintypes.BOOL
        user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        user32.ClientToScreen.restype = wintypes.BOOL
    except Exception:
        pass

    best = {"area": 0, "rect": None}

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _enum_proc(hwnd: wintypes.HWND, lparam: wintypes.LPARAM) -> bool:
        try:
            if not bool(user32.IsWindowVisible(hwnd)):
                return True
        except Exception:
            return True

        try:
            ln = int(user32.GetWindowTextLengthW(hwnd))
        except Exception:
            ln = 0
        if ln <= 0:
            return True

        try:
            buf = ctypes.create_unicode_buffer(int(ln) + 1)
            user32.GetWindowTextW(hwnd, buf, int(ln) + 1)
            title = str(buf.value or "")
        except Exception:
            title = ""

        if needle not in title.lower():
            return True

        r = RECT()
        try:
            ok = bool(user32.GetWindowRect(hwnd, ctypes.byref(r)))
        except Exception:
            ok = False
        if not ok:
            return True

        w = int(r.right) - int(r.left)
        h = int(r.bottom) - int(r.top)
        if w <= 0 or h <= 0:
            return True

        area = int(w * h)
        if area > int(best["area"]):
            best["area"] = area
            best["rect"] = (int(r.left), int(r.top), int(r.right), int(r.bottom))
        return True

    try:
        user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
        user32.EnumWindows.restype = wintypes.BOOL
        cb = WNDENUMPROC(_enum_proc)
        user32.EnumWindows(cb, wintypes.LPARAM(0))
    except Exception:
        return None

    rect = best["rect"]
    if rect is None:
        return None
    return rect


def find_window_client_rect(title_substring: str) -> tuple[int, int, int, int] | None:
    """Retorna o retângulo da área útil da janela (sem barras de título/bordas)."""
    needle = (title_substring or "").strip().lower()
    if not needle:
        return None

    hwnds = find_window_hwnds(needle)
    if not hwnds:
        return None

    # Pega o HWND com maior área
    best_hwnd = None
    max_area = 0
    for hwnd in hwnds:
        try:
            r = RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            area = (r.right - r.left) * (r.bottom - r.top)
            if area > max_area:
                max_area = area
                best_hwnd = hwnd
        except Exception:
            continue

    if not best_hwnd:
        return None

    try:
        r = RECT()
        user32.GetClientRect(best_hwnd, ctypes.byref(r))
        
        # Converte o ponto (0,0) do cliente para coordenadas de tela
        pt = wintypes.POINT(0, 0)
        user32.ClientToScreen(best_hwnd, ctypes.byref(pt))
        
        left = int(pt.x)
        top = int(pt.y)
        width = int(r.right) - int(r.left)
        height = int(r.bottom) - int(r.top)
        
        return (left, top, left + width, top + height)
    except Exception:
        return None


def find_window_hwnds(title_substring: str) -> list[int]:
    needle = (title_substring or "").strip().lower()
    if not needle:
        return []

    hwnds = []

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _enum_proc(hwnd: int, lparam: int) -> bool:
        try:
            ln = int(user32.GetWindowTextLengthW(hwnd))
            if ln <= 0:
                return True
            buf = ctypes.create_unicode_buffer(int(ln) + 1)
            user32.GetWindowTextW(hwnd, buf, int(ln) + 1)
            title = str(buf.value or "")
            if needle in title.lower():
                hwnds.append(int(hwnd))
        except Exception:
            pass
        return True

    cb = WNDENUMPROC(_enum_proc)
    user32.EnumWindows(cb, 0)
    return hwnds


def _get_window_text(hwnd: int) -> str:
    try:
        ln = int(user32.GetWindowTextLengthW(hwnd))
        if ln <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(int(ln) + 1)
        user32.GetWindowTextW(hwnd, buf, int(ln) + 1)
        return str(buf.value or "").strip()
    except Exception:
        return ""


def get_window_texts(title_substring: str) -> list[str]:
    texts: list[str] = []
    hwnds = find_window_hwnds(title_substring)
    if not hwnds:
        return texts

    try:
        user32.EnumChildWindows.argtypes = [
            wintypes.HWND,
            ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM),
            wintypes.LPARAM,
        ]
        user32.EnumChildWindows.restype = wintypes.BOOL
    except Exception:
        pass

    for hwnd in hwnds:
        title = _get_window_text(hwnd)
        if title:
            texts.append(title)

        child_texts: list[str] = []
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def _enum_child_proc(child_hwnd: int, lparam: int) -> bool:
            try:
                txt = _get_window_text(child_hwnd)
                if txt:
                    child_texts.append(txt)
            except Exception:
                pass
            return True

        try:
            cb = WNDENUMPROC(_enum_child_proc)
            user32.EnumChildWindows(int(hwnd), cb, 0)
        except Exception:
            pass

        texts.extend(child_texts)
        if texts:
            break
    return texts


def activate_window(title_substring: str) -> bool:
    hwnds = find_window_hwnds(title_substring)
    if not hwnds:
        return False
    
    # Pega o HWND que parece ser o principal (geralmente o maior)
    # Por simplicidade, tentamos o primeiro que conseguirmos ativar
    for hwnd in hwnds:
        try:
            # SW_SHOW = 5 (Mostra a janela no tamanho e posição atuais)
            # Ao contrário do SW_RESTORE (9), não muda o tamanho se estiver maximizada
            user32.ShowWindow(hwnd, 5)
            user32.SetForegroundWindow(hwnd)
            time.sleep(0.05)
            return True
        except Exception:
            pass
    return False

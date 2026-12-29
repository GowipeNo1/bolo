"""Windows input and window capture, using only the standard library."""
import ctypes
import math
import os
import re
import struct
import sys
import threading
import time
import winreg
import winsound
import zlib
from ctypes import wintypes
from pathlib import Path

MAX_IMAGE_WIDTH = 1280
TYPE_PAUSE = 0.015  # Freefall found that faster typing loses characters in Windows 11 Notepad
VK_ESCAPE = 0x1B
MODIFIERS = (0x11, 0x12, 0x5B, 0x5C)  # Ctrl, Alt and the Windows keys
TAKE_OVER = (0x12, 0x5B, 0x5C)  # Alt and the Windows keys: the user is switching away
KEYS = {
    "enter": 0x0D, "tab": 0x09, "backspace": 0x08, "space": 0x20, "up": 0x26, "down": 0x28, "left": 0x25,
    "right": 0x27, "pageup": 0x21, "pagedown": 0x22, "home": 0x24, "end": 0x23, "ctrl": 0x11, "shift": 0x10,
    "alt": 0x12, "plus": 0xBB, "minus": 0xBD, "mute": 0xAD, "volumedown": 0xAE, "volumeup": 0xAF, "playpause": 0xB3,
    "delete": 0x2E, "insert": 0x2D, "escape": VK_ESCAPE, **{f"f{n}": 0x6F + n for n in range(1, 13)},
    **{sign: ord(sign.upper()) for sign in "abcdefghijklmnopqrstuvwxyz0123456789"},
}
EXTENDED = {"up", "down", "left", "right", "pageup", "pagedown", "home", "end", "delete", "insert"}  # else they are numpad keys

POINTER_SLACK = 12  # pixels; more than this means the user took the mouse
QUESTION = "Bolo"  # title of the yes/no box
DESKTOP = {"Progman", "WorkerW", "Shell_TrayWnd"}  # window classes
RUNNING, OPEN, QUIT = "BoloVoice", "BoloOpen", "BoloQuit"  # how copies of Bolo find and reach each other
AT_START = r"Software\Microsoft\Windows\CurrentVersion\Run"
aloud = None  # called with each question and an event for when it is answered, to say it too. Returns a line for the box
TOO_QUICK = 0.5  # seconds; nobody reads the question this fast, so it was a key meant for something else

stop = threading.Event()  # set when the user presses Esc, or takes over while Bolo works in a window
_mouse_lock, _mouse_home = threading.Lock(), None  # where Bolo left the mouse; None while it isn't using it
escaped = threading.Event()  # the user pressed Esc. Who waits for that clears it
_own_keys, _watched = threading.Event(), threading.Semaphore(0)  # Bolo itself is pressing Esc or Alt; the watcher has looked

user32, gdi32, dwmapi = (ctypes.WinDLL(name) for name in ("user32", "gdi32", "dwmapi"))
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
HANDLE, HWND, INT, UINT, DWORD, TEXT = (
    ctypes.c_void_p, wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.DWORD, wintypes.LPCWSTR)


def declare(library, **functions):
    """Give each function its result and argument types, so 64-bit handles survive the trip."""
    for name, (result, *arguments) in functions.items():
        function = getattr(library, name)
        function.restype, function.argtypes = result, arguments


declare(
    user32, SetProcessDpiAwarenessContext=(INT, HANDLE), GetForegroundWindow=(HWND,), SetForegroundWindow=(INT, HWND),
    GetWindowTextW=(INT, HWND, wintypes.LPWSTR, INT), GetWindowThreadProcessId=(DWORD, HWND, HANDLE),
    GetWindow=(HWND, HWND, UINT), ShowWindow=(INT, HWND, INT), GetAncestor=(HWND, HWND, UINT), WindowFromPoint=(HWND, wintypes.POINT),
    GetClassNameW=(INT, HWND, wintypes.LPWSTR, INT), FindWindowW=(HWND, TEXT, TEXT),
    PostMessageW=(INT, HWND, UINT, ctypes.c_size_t, ctypes.c_ssize_t),
    IsWindowVisible=(INT, HWND), IsIconic=(INT, HWND), GetWindowTextLengthW=(INT, HWND), GetWindowLongW=(wintypes.LONG, HWND, INT), SetWindowLongW=(wintypes.LONG, HWND, INT, wintypes.LONG),
    SetWindowPos=(INT, HWND, HWND, INT, INT, INT, INT, UINT), SetLayeredWindowAttributes=(INT, HWND, DWORD, ctypes.c_ubyte, DWORD),
    SetWindowDisplayAffinity=(INT, HWND, DWORD), SetWindowRgn=(INT, HWND, HANDLE, INT), MonitorFromWindow=(HANDLE, HWND, DWORD), GetMonitorInfoW=(INT, HANDLE, HANDLE),
    GetWindowRect=(INT, HWND, HANDLE), GetDC=(HANDLE, HWND), ReleaseDC=(INT, HWND, HANDLE), GetCursorPos=(INT, HANDLE),
    SetCursorPos=(INT, INT, INT), SendInput=(UINT, UINT, HANDLE, INT), GetAsyncKeyState=(ctypes.c_short, INT),
    AllowSetForegroundWindow=(INT, DWORD), RegisterHotKey=(INT, HWND, INT, UINT, UINT), UnregisterHotKey=(INT, HWND, INT), MessageBoxW=(INT, HWND, TEXT, TEXT, UINT))
declare(
    gdi32, CreateRoundRectRgn=(HANDLE, INT, INT, INT, INT, INT, INT), CreateCompatibleDC=(HANDLE, HANDLE), CreateCompatibleBitmap=(HANDLE, HANDLE, INT, INT),
    SelectObject=(HANDLE, HANDLE, HANDLE), SetStretchBltMode=(INT, HANDLE, INT),
    StretchBlt=(INT, HANDLE, INT, INT, INT, INT, HANDLE, INT, INT, INT, INT, DWORD),
    PatBlt=(INT, HANDLE, INT, INT, INT, INT, DWORD), GetDIBits=(INT, HANDLE, HANDLE, UINT, UINT, HANDLE, HANDLE, UINT),
    DeleteObject=(INT, HANDLE), DeleteDC=(INT, HANDLE))
declare(dwmapi, DwmGetWindowAttribute=(INT, HWND, DWORD, HANDLE, DWORD), DwmSetWindowAttribute=(INT, HWND, DWORD, HANDLE, DWORD),
        DwmFlush=(INT,))
declare(kernel32, OpenProcess=(HANDLE, DWORD, INT, DWORD), QueryFullProcessImageNameW=(INT, HANDLE, DWORD, wintypes.LPWSTR, HANDLE),
        CloseHandle=(INT, HANDLE), CreateMutexW=(HANDLE, HANDLE, INT, TEXT), CreateEventW=(HANDLE, HANDLE, INT, INT, TEXT),
        SetEvent=(INT, HANDLE), WaitForSingleObject=(DWORD, HANDLE, DWORD))
user32.SetProcessDpiAwarenessContext(-4)  # real pixels, so clicks land on scaled displays


class KeyInput(ctypes.Structure):
    _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", DWORD), ("time", DWORD), ("extra", ctypes.c_size_t)]


class MouseInput(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG), ("data", DWORD), ("flags", DWORD), ("time", DWORD),
                ("extra", ctypes.c_size_t)]


class InputUnion(ctypes.Union):
    _fields_ = [("key", KeyInput), ("mouse", MouseInput)]


class Input(ctypes.Structure):
    _fields_ = [("type", DWORD), ("union", InputUnion)]


def send(events):
    batch = (Input * len(events))(*events)
    return user32.SendInput(len(events), batch, ctypes.sizeof(Input)) == len(events)


def is_held(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def watch_for_stop(talk_keys=list):
    """Set `stop` on Esc. While Bolo works in a window, the mouse, Alt, Windows and talk keys do the same.
    `talk_keys()` gives their numbers, because the user can change them.

    Runs until the program ends.
    """
    def pressed(keys):  # 0x8000: down now, 1: pressed and released since the last check
        return any([user32.GetAsyncKeyState(vk) & 0x8001 for vk in keys])

    def watch():
        while True:
            took_over = pressed((*TAKE_OVER, *talk_keys()))  # asked every time, so an old press isn't reported later
            escape = pressed((VK_ESCAPE,))
            if _own_keys.is_set():
                _watched.release()
                time.sleep(0.005)
                continue
            if escape:
                escaped.set()
            if escape or took_over and _mouse_home is not None or mouse_taken():
                stop.set()
            if escape and (question := user32.FindWindowW("#32770", QUESTION)):
                user32.PostMessageW(question, 0x111, 7, 0)  # Esc answers No; Windows ignores it in a yes/no box
            time.sleep(0.02)
    threading.Thread(target=watch, daemon=True).start()


def only_copy():
    """False when Bolo is already running, because two copies would type everything twice. That one then shows its window."""
    only_copy.handle = kernel32.CreateMutexW(None, False, RUNNING)  # held until the program ends
    if ctypes.get_last_error() == 183:
        user32.AllowSetForegroundWindow(0xFFFFFFFF)  # the user started this copy, so the other one may come to the front
        tell(OPEN)
        return False
    only_copy.requests = {name: kernel32.CreateEventW(None, False, False, name) for name in (OPEN, QUIT)}
    return True


def tell(request):
    """Ask the Bolo that is running for something."""
    event = kernel32.CreateEventW(None, False, False, request)
    kernel32.SetEvent(event)
    kernel32.CloseHandle(event)


def asked_to(request):
    """Has another copy asked this one for it, since the last time?"""
    return kernel32.WaitForSingleObject(only_copy.requests[request], 0) == 0


def quit_other(seconds=10):
    """End the Bolo that is running, so the installer can replace it. True when none is left."""
    end = time.monotonic() + seconds
    while True:
        running = kernel32.CreateMutexW(None, False, RUNNING)
        is_there = ctypes.get_last_error() == 183
        kernel32.CloseHandle(running)
        if not is_there or time.monotonic() > end:
            return not is_there
        tell(QUIT)
        time.sleep(0.1)


def start_command():
    """How Windows starts this Bolo, with only its island on screen."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --quiet'
    return f'"{Path(sys.executable).with_name("pythonw.exe")}" "{Path(__file__).with_name("bolo.py")}" --quiet'


def starts_with_windows():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AT_START) as key:
            return winreg.QueryValueEx(key, "Bolo")[0] == start_command()
    except OSError:
        return False


def start_with_windows(on):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, AT_START) as key:
        if on:
            winreg.SetValueEx(key, "Bolo", 0, winreg.REG_SZ, start_command())
        elif starts_with_windows():
            winreg.DeleteValue(key, "Bolo")


def window_title(window):
    title = ctypes.create_unicode_buffer(200)
    user32.GetWindowTextW(window, title, 200)
    return title.value or "untitled window"


def window_class(window):
    """What Windows calls this kind of window, such as "ConsoleWindowClass" for every classic terminal."""
    name = ctypes.create_unicode_buffer(200)
    user32.GetClassNameW(window, name, 200)
    return name.value


def process_id(window):
    pid = DWORD()
    user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    return pid.value


def program(window):
    """Lowercase program name of a window, such as 'notepad'."""
    size, path = DWORD(1024), ctypes.create_unicode_buffer(1024)
    process = kernel32.OpenProcess(0x1000, False, process_id(window))
    kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size))
    kernel32.CloseHandle(process)
    return os.path.splitext(os.path.basename(path.value))[0].lower()


def same_app(window, other):
    """Is `other` this window, another window of its program, or a popup that belongs to it?"""
    return process_id(other) == process_id(window) or user32.GetAncestor(other, 3) == user32.GetAncestor(window, 3)


def owns_point(window, x, y):
    """False when another program's window is what a click at this point would hit."""
    there = user32.WindowFromPoint(wintypes.POINT(x, y))
    return bool(there) and same_app(window, user32.GetAncestor(there, 2))


def cursor():
    point = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    return point.x, point.y


def watch_mouse(on):
    """While on, `stop` is set as soon as the user moves the mouse."""
    global _mouse_home
    with _mouse_lock:
        _mouse_home = cursor() if on else None


def mouse_taken():
    with _mouse_lock:
        return _mouse_home is not None and max(abs(a - b) for a, b in zip(cursor(), _mouse_home)) > POINTER_SLACK


def move_mouse(x, y):
    global _mouse_home
    with _mouse_lock:
        user32.SetCursorPos(x, y)
        if _mouse_home is not None:
            _mouse_home = cursor()


def front():
    """The window in front, and what it shows."""
    window = user32.GetForegroundWindow()
    return window, window_title(window)


def usable(window):
    """A window the user has open, also a minimized one. Not Bolo's own, the desktop, or one Windows keeps off screen."""
    hidden = DWORD()
    dwmapi.DwmGetWindowAttribute(window, 14, ctypes.byref(hidden), 4)
    return bool(user32.IsWindowVisible(window) and not hidden.value and not user32.GetWindowLongW(window, -20) & 0x80
                and process_id(window) != os.getpid() and user32.GetWindowTextLengthW(window) and window_class(window) not in DESKTOP)


def behind(window):
    """The next window under this one that the user can work in, or None."""
    while window := user32.GetWindow(window, 2):
        if usable(window) and not user32.IsIconic(window):
            return window
    return None


def others(window):
    """The user's other open windows, the last used ones first."""
    found, other = [], user32.GetWindow(window, 0)  # 0: the topmost one
    while other:
        if other != window and usable(other):
            found.append(other)
        other = user32.GetWindow(other, 2)
    return found


def bring(window):
    """Put an open window in front. False when Windows doesn't let that happen."""
    if user32.IsIconic(window):
        user32.ShowWindow(window, 9)  # 9: restore
    send([mouse(1)])  # a mouse move of nothing, because Windows lets only the last one to give input do this
    user32.SetForegroundWindow(window)
    end = time.monotonic() + 2
    while user32.GetForegroundWindow() != window and time.monotonic() < end:
        time.sleep(0.05)
    return user32.GetForegroundWindow() == window


def wait_for_new(before, most=5.0, settle=1.5):
    """Until another window or page than `before` is in front, then a moment for it to load. False when none came."""
    end = time.monotonic() + most
    while (same := front() == before) and time.monotonic() < end and not stop.is_set():
        time.sleep(0.05)
    stop.wait(settle)
    return not same


def type_text(text, window, between=lambda: None, line=None, cell=None):
    """Type into `window`. Returns None, or what went wrong.

    Line breaks and tabs become spaces, so nothing gets sent by accident, unless `line` and `cell` say which keys to press
    for them. `between` runs before every letter.
    """
    text = re.sub(r"[^\S\n\t]+|[\x00-\x08\x0b-\x1f\x7f]+", " ", text)
    keys = {"\n": line, "\t": cell}
    for character in text if line else re.sub(r"\s+", " ", text):
        between()
        while any(map(is_held, MODIFIERS)) and not stop.is_set():  # letters would act as shortcuts
            time.sleep(0.01)
        if stop.is_set():
            return "Stopped typing."
        if user32.GetForegroundWindow() != window:
            return "You switched windows, so I stopped typing."
        if character in keys:
            press(keys[character] or "space")
            time.sleep(TYPE_PAUSE)
            continue
        units = character.encode("utf-16-le")
        codes = [int.from_bytes(units[i:i + 2], "little") for i in range(0, len(units), 2)]
        # 0x4: unicode key down, 0x6: up
        if not send([Input(1, InputUnion(key=KeyInput(0, code, flags, 0, 0))) for code in codes for flags in (4, 6)]):
            return "Windows blocked typing here. Is that app running as administrator?"
        time.sleep(TYPE_PAUSE)
    return None


def event(name, up):
    """One key going down (0) or up (2)."""
    return Input(1, InputUnion(key=KeyInput(KEYS[name], 0, up | (name in EXTENDED), 0, 0)))


def press(combo):
    names = combo.split("+")
    events = [event(name, 0) for name in names] + [event(name, 2) for name in reversed(names)]
    if not {"alt", "escape"}.intersection(names):
        return send(events)
    _own_keys.set()  # otherwise the watcher would take it for the user
    try:
        while _watched.acquire(blocking=False):
            pass
        sent = send(events)
        for _ in range(3):
            _watched.acquire(timeout=0.2)
        return sent
    finally:
        _own_keys.clear()


def mouse(flags, data=0):
    return Input(0, InputUnion(mouse=MouseInput(0, 0, data & 0xFFFFFFFF, flags, 0, 0)))


def click(x, y, times=1, right=False, add=False):
    """False when the user moved the mouse at that moment, because the click would land somewhere else."""
    move_mouse(x, y)
    time.sleep(0.05)  # lets the app notice the pointer
    if mouse_taken():
        return False
    move_mouse(x, y)  # undoes a small nudge
    events = [mouse(0x8), mouse(0x10)] if right else [mouse(0x2), mouse(0x4)] * times
    return send([event("ctrl", 0), *events, event("ctrl", 2)] if add else events)


def drag(points):
    """Press the mouse at the first point, move along the others and let go. False when the user took over meanwhile."""
    move_mouse(*points[0])
    time.sleep(0.05)
    if mouse_taken() or not send([mouse(0x2)]):
        return False
    try:
        for (x, y), (to_x, to_y) in zip(points, points[1:]):
            steps = max(4, min(40, int(math.hypot(to_x - x, to_y - y) / 12)))
            for step in range(1, steps + 1):
                if stop.is_set() or mouse_taken():
                    press("escape")  # so that what was dragged goes back
                    return False
                move_mouse(x + (to_x - x) * step // steps, y + (to_y - y) * step // steps)
                send([mouse(1)])  # some apps only believe a move that comes as input
                time.sleep(0.01)
        time.sleep(0.1)
        if stop.is_set() or mouse_taken():  # it would land where the user has moved to
            press("escape")
            return False
        return True
    finally:
        send([mouse(0x4)])


def scroll(x, y, notches):
    """Positive notches scroll down."""
    move_mouse(x, y)
    return send([mouse(0x800, -120 * notches)])


def window_rect(window):
    rect = wintypes.RECT()
    if dwmapi.DwmGetWindowAttribute(window, 9, ctypes.byref(rect), ctypes.sizeof(rect)):  # 9: visible frame
        user32.GetWindowRect(window, ctypes.byref(rect))
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def is_full_screen(window, screen):
    """A film, a game or a slide show. With a taskbar that hides, a maximized window is as large, but it can be resized."""
    return (window_rect(window) == screen and not user32.GetWindowLongW(window, -16) & 0x40000
            and window_class(window) not in DESKTOP)


def covering(window):
    """Rectangles of other programs' windows lying on top of this one, such as notifications."""
    rects, above = [], window
    while above := user32.GetWindow(above, 3):  # 3: the next window up
        if not user32.IsWindowVisible(above) or user32.GetWindowLongW(above, -20) & 0x20:  # 0x20: a see-through overlay
            continue
        hidden = DWORD()
        dwmapi.DwmGetWindowAttribute(above, 14, ctypes.byref(hidden), 4)  # 14: kept off screen by Windows
        if not hidden.value and not same_app(window, above):
            rects.append(window_rect(above))
    return rects


def png(width, height, bgra):
    rgb = bytearray(width * height * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = bgra[2::4], bgra[1::4], bgra[0::4]
    rows = b"".join(b"\0" + rgb[i:i + width * 3] for i in range(0, len(rgb), width * 3))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows, 3)) + chunk(b"IEND", b"")


def capture(window):
    """Picture of one window, with other programs' windows blacked out. Returns (png, width, height, left, top, scale)."""
    left, top, full_width, full_height = window_rect(window)
    if full_width < 1 or full_height < 1:
        raise OSError("There is no window to look at.")
    scale = min(1, MAX_IMAGE_WIDTH / full_width)
    width, height = max(1, int(full_width * scale)), max(1, int(full_height * scale))
    screen = user32.GetDC(None)
    memory = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateCompatibleBitmap(screen, width, height)
    try:
        previous = gdi32.SelectObject(memory, bitmap)
        gdi32.SetStretchBltMode(memory, 4)  # smooth shrinking keeps small text readable
        copied = gdi32.StretchBlt(memory, 0, 0, width, height, screen, left, top, full_width, full_height, 0x00CC0020)
        for x, y, w, h in covering(window):
            if x <= left and y <= top and x + w >= left + full_width and y + h >= top + full_height:
                raise OSError("Another program's window is covering this one.")
            gdi32.PatBlt(memory, math.floor((x - left) * scale), math.floor((y - top) * scale),
                         math.ceil(w * scale) + 1, math.ceil(h * scale) + 1, 0x42)  # 0x42: black
        gdi32.SelectObject(memory, previous)
        info = struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
        pixels = ctypes.create_string_buffer(width * height * 4)
        if not copied or not gdi32.GetDIBits(memory, bitmap, 0, height, pixels, info, 0):
            raise OSError("Windows would not let me see that window.")
        return png(width, height, pixels.raw[:width * height * 4]), width, height, left, top, scale
    finally:
        gdi32.DeleteDC(memory)
        gdi32.DeleteObject(bitmap)
        user32.ReleaseDC(None, screen)


def play(path=None):
    """Play a WAV file in the background, from any thread, or end the last one."""
    winsound.PlaySound(path and str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT if path else 0)


def answer(yes):
    """Press Yes or No in the box that is asking. Another program's box with the same title is left alone."""
    box, owner = None, wintypes.DWORD()
    while box := user32.FindWindowExW(None, box, "#32770", QUESTION):
        user32.GetWindowThreadProcessId(box, ctypes.byref(owner))
        if owner.value == os.getpid():
            user32.PostMessageW(box, 0x111, 6 if yes else 7, 0)  # WM_COMMAND with IDYES or IDNO


def confirm(question, window):
    """Ask on screen, and aloud with `aloud`; No is the default. Focus goes back to `window`."""
    watching = _mouse_home is not None
    watch_mouse(False)  # the user needs the mouse to answer
    asked, over = time.monotonic(), threading.Event()
    if aloud:
        question = f"{question}\n\n{aloud(question, over)}"
    yes = user32.MessageBoxW(None, question, QUESTION, 0x4 | 0x30 | 0x100 | 0x40000 | 0x10000) == 6
    over.set()
    if aloud:
        play()
    yes = yes and time.monotonic() - asked > TOO_QUICK
    user32.SetForegroundWindow(window)
    for _ in range(15):  # up to 3 seconds for the hand to come to rest
        before = cursor()
        time.sleep(0.2)
        if cursor() == before:
            break
    watch_mouse(watching)
    return yes

"""A small bubble at the bottom of the screen: what Bolo hears, what it is doing and how it ended.

It never takes the keyboard, clicks pass through it, and Bolo leaves it out of the pictures it takes.
"""
import contextlib
import ctypes
import queue
import threading

import win
from win import user32

DOTS = {"listening": "#ff5a5f", "thinking": "#ffb020", "working": "#4c8dff", "done": "#3ecf8e",
        "say": "#b18cff", "problem": "#ff9f43", "ready": "#f5a623"}
BUSY = ("listening", "thinking", "working")  # stay until something replaces them, with a blinking dot
BACK, INK, FAINT = "#17181c", "#ffffff", "#a4a9b3"
WIDTH, LONGEST = 520, 420  # pixels at normal scaling, letters

level = 0.0  # how loud the user is speaking, 0 to 1
closed = threading.Event()  # the user closed Bolo's window

_messages = queue.SimpleQueue()
_window = None


def show(text, state="done"):
    """Print a message and put it in the bubble. Safe from any thread."""
    print(f"  {text}")
    _messages.put((text, state))


@contextlib.contextmanager
def hidden():
    """Keep the bubble out of a picture. Screen recorders lose it for a blink too."""
    if _window:
        user32.SetWindowDisplayAffinity(_window, 0x11)
        win.dwmapi.DwmFlush()
    try:
        yield
    finally:
        if _window:
            user32.SetWindowDisplayAffinity(_window, 0)


def start(ask=None):
    """Prepare the bubble, and with `ask` also Bolo's own window, which calls it with each typed request.

    Without them, Bolo still works and reports in the terminal. Returns False when they can't be shown.
    """
    ready = threading.Event()
    threading.Thread(target=_run, args=(ready, ask), daemon=True).start()
    if not ready.wait(8):
        print("  The bubble couldn't start, so watch this window instead.")
    return ready.is_set()


def _close():
    win.stop.set()
    closed.set()


def _run(ready, ask):
    """Everything about the window happens in this one thread, as tkinter needs."""
    global _window
    import tkinter as tk
    in_front = user32.GetForegroundWindow()
    root = tk.Tk()
    scale = root.winfo_fpixels("1i") / 96
    root.overrideredirect(True)
    root.attributes("-topmost", True, "-alpha", 0)
    root.configure(bg=BACK)
    dot = tk.Label(root, text="●", bg=BACK, font=("Segoe UI", 13))
    dot.pack(side="left", anchor="n", padx=(int(16 * scale), int(8 * scale)), pady=int(12 * scale))
    column = tk.Frame(root, bg=BACK)
    column.pack(side="left", padx=(0, int(18 * scale)), pady=int(12 * scale))
    message = tk.Label(column, bg=BACK, fg=INK, font=("Nirmala UI", 12), wraplength=int(WIDTH * scale), justify="left")
    message.pack(anchor="w")
    hint = tk.Label(column, text="Esc or moving the mouse stops me", bg=BACK, fg=FAINT, font=("Segoe UI", 9))
    root.update()

    _window = user32.GetAncestor(root.winfo_id(), 2)
    # Never activated, see-through until used, no taskbar button, clicks pass through.
    style = user32.GetWindowLongW(_window, -20) | 0x08000000 | 0x80000 | 0x80 | 0x20
    user32.SetWindowLongW(_window, -20, style)
    win.dwmapi.DwmSetWindowAttribute(_window, 33, ctypes.byref(ctypes.c_int(2)), 4)  # rounded corners
    if user32.GetForegroundWindow() != in_front:
        user32.SetForegroundWindow(in_front)  # a new window takes the keyboard once; give it back
    own = None
    if ask:
        from window import Window
        own = Window(root, scale, ask, win.stop.set, _close)
    now = {"state": "done", "hide": None, "beat": 0}

    def opacity(value):
        user32.SetLayeredWindowAttributes(_window, 0, value, 2)

    def place():
        """Bottom centre of the screen the user is working on."""
        info = (ctypes.c_long * 10)(40)  # MONITORINFO: size, whole screen, area without the taskbar, flags
        user32.GetMonitorInfoW(user32.MonitorFromWindow(user32.GetForegroundWindow(), 2), info)
        left, _, right, bottom = info[5:9]
        width, height = root.winfo_reqwidth(), root.winfo_reqheight()
        root.geometry(f"{width}x{height}+{(left + right - width) // 2}+{bottom - height - int(20 * scale)}")
        user32.SetWindowPos(_window, -1, 0, 0, 0, 0, 0x13)  # on top, without moving it or taking the keyboard

    def present(text, state):
        now["state"] = state
        message.config(text=text if len(text) <= LONGEST else text[:LONGEST] + "…")
        dot.config(fg=DOTS[state])
        hint.pack(anchor="w") if state == "working" else hint.pack_forget()
        root.update_idletasks()
        place()
        opacity(0 if own and user32.GetForegroundWindow() == own.handle else 245)  # its own window shows it already
        if now["hide"]:
            root.after_cancel(now["hide"])
        now["hide"] = None if state in BUSY else root.after(max(3500, 70 * len(text)), opacity, 0)

    def tick():
        root.after(40, tick)  # first, so an error below can't freeze the bubble
        latest = None
        while not _messages.empty():
            latest = _messages.get()
            if own:
                own.add(*latest)
        if latest:
            present(*latest)
        now["beat"] = (now["beat"] + 1) % 24
        if now["state"] in BUSY:
            dot.config(fg=DOTS[now["state"]] if now["beat"] < 12 else BACK)
        if own:
            own.tick(0.04, level)

    tick()
    ready.set()
    root.mainloop()

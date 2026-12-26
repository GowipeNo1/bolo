"""What Bolo hears, what it is doing and how it ended, on screen: in its island, and in its own window.

Any thread can call `show`. Bolo leaves the island out of the pictures it takes.
"""
import contextlib
import queue
import threading
import time

import win
from win import user32

DOTS = {"listening": "#ff5a5f", "thinking": "#ffb020", "working": "#4c8dff", "done": "#3ecf8e",
        "say": "#b18cff", "problem": "#ff9f43", "ready": "#f5a623"}
BUSY = ("listening", "thinking", "working")  # stay until something replaces them

level = 0.0  # how loud the user is speaking, 0 to 1
closed = threading.Event()  # the user closed Bolo's window

_messages = queue.SimpleQueue()
_rings = queue.SimpleQueue()
_window = None


def show(text, state="done"):
    """Print a message and put it on screen. Safe from any thread."""
    print(f"  {text}")
    _messages.put((text, state))


def update(text, state):
    """The same, for a message that changes every second: it isn't printed."""
    _messages.put((text, state))


def point(left, top, right, bottom):
    """Draw a ring around a place on the screen, until something new happens."""
    _rings.put((left, top, right, bottom))


@contextlib.contextmanager
def hidden():
    """Keep the island out of a picture. Screen recorders lose it for a blink too."""
    if _window:
        user32.SetWindowDisplayAffinity(_window, 0x11)
        win.dwmapi.DwmFlush()
    try:
        yield
    finally:
        if _window:
            user32.SetWindowDisplayAffinity(_window, 0)


def start(ask=None, hidden=False):
    """Prepare the island, and with `ask` also Bolo's own window, which calls it with each typed request.
    `hidden` starts with only the island on screen.

    Without them, Bolo still works and reports in the terminal. Returns False when they can't be shown.
    """
    ready = threading.Event()
    threading.Thread(target=_run, args=(ready, ask, hidden), daemon=True).start()
    if not ready.wait(8):
        print("  The island couldn't start, so watch this window instead.")
    return ready.is_set()


def _close():
    win.stop.set()
    closed.set()


def _run(ready, ask, hidden):
    """Everything about the windows happens in this one thread, as tkinter needs."""
    global _window
    import tkinter as tk

    import about
    from island import Island, Ring
    in_front = user32.GetForegroundWindow()
    root, own = tk.Tk(), None
    root.report_callback_exception = lambda kind, error, trace: about.failed(error)
    scale = root.winfo_fpixels("1i") / 96
    island = Island(root, scale, lambda: own is not None and own.is_minimized(),
                    lambda: own is not None and user32.GetForegroundWindow() == own.handle, lambda: own and own.reopen())
    _window = island.handle
    ring = Ring(root, scale)
    if user32.GetForegroundWindow() != in_front:
        user32.SetForegroundWindow(in_front)  # a new window takes the keyboard once; give it back
    if ask:
        from window import Window
        own = Window(root, scale, ask, win.stop.set, _close, hidden)
    now = {"time": time.monotonic(), "own": 0.0, "moving": False}

    def tick():
        root.after(15 if now["moving"] else 40, tick)  # first, so an error below can't freeze everything
        seconds, now["time"] = time.monotonic() - now["time"], time.monotonic()
        latest = None
        if own and win.asked_to(win.OPEN):
            own.reopen()
        if own and win.asked_to(win.QUIT):
            _close()
        while not _messages.empty():
            latest = _messages.get()
            if own:
                own.add(*latest)
        if latest:
            island.present(*latest)
        ring.tick(over=bool(latest) and latest[1] in BUSY)
        while not _rings.empty():
            ring.around(*_rings.get())
        now["moving"] = island.tick(min(seconds, 0.1), level)
        now["own"] += seconds
        if own and now["own"] > 0.03:
            own.tick(now["own"], level)
            now["own"] = 0.0

    tick()
    ready.set()
    root.mainloop()

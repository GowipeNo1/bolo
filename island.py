"""Bolo's island: a small black pill at the top of the screen, in the spirit of Apple's Dynamic Island.

It grows to say what Bolo is doing and shrinks again. While Bolo's window is minimized it stays, and a click opens the
window. It never takes the keyboard, and while Bolo works, clicks pass through it.
"""
import ctypes
import math
import time
import tkinter as tk

import keys
import win
from overlay import BUSY, DOTS
from win import user32

BACK, EDGE, INK, FAINT = "#0b0a09", "#3a352c", "#ffffff", "#a4a9b3"
WIDTH, HEIGHT, REST = 560, 260, (62, 28)  # the most it can grow to, and its size at rest, in pixels at normal scaling
WRAP, LONGEST = 430, 300  # of a message: pixels, letters
BARS = 4
SHOWN = 10  # seconds that a ring stays
WELCOME = "I'm up here. Hold {} and talk, or click me to open Bolo."


class Island:
    """`is_minimized()` tells whether Bolo's window is minimized, `is_in_front()` whether it is in use, `reopen()` opens it."""

    def __init__(self, root, scale, is_minimized, is_in_front, reopen):
        self.root, self.scale = root, scale
        self.is_minimized, self.is_in_front = is_minimized, is_in_front
        self.state, self.until, self.stays = "ready", 0.0, False
        self.size, self.goal, self.alpha, self.beat, self.placed = [0.0, 0.0], [0.0, 0.0], 0.0, 0.0, 0.0
        self.covered = self.passes = self.shape = self.drawn = None
        root.overrideredirect(True)
        root.attributes("-topmost", True, "-alpha", 0)
        root.geometry(f"{self.px(WIDTH)}x{self.px(HEIGHT)}")
        self.sky = tk.Canvas(root, bg=BACK, highlightthickness=0, cursor="hand2")
        self.sky.pack(fill="both", expand=True)
        self.sky.bind("<Button-1>", lambda _: reopen())
        self.body = self.sky.create_polygon(0, 0, 0, 0, fill=BACK, outline=EDGE)
        self.bars = [self.sky.create_line(0, 0, 0, 0, width=self.px(3), capstyle="round") for _ in range(BARS)]
        self.text = self.sky.create_text(0, 0, anchor="nw", fill=INK, font=("Nirmala UI", 12), width=self.px(WRAP))
        self.hint = self.sky.create_text(0, 0, anchor="nw", fill=FAINT, font=("Segoe UI", 9))
        root.update()
        self.handle = user32.GetAncestor(root.winfo_id(), 2)
        self.let_clicks_through(True)
        self.rest()
        self.size = list(self.goal)

    def px(self, pixels):
        return int(pixels * self.scale)

    def let_clicks_through(self, passes):
        if passes != self.passes:
            self.passes = passes  # never activated, fades, no taskbar button, and 0x20: clicks go to what is under it
            style = user32.GetWindowLongW(self.handle, -20) | 0x08000000 | 0x80000 | 0x80
            user32.SetWindowLongW(self.handle, -20, style | 0x20 if passes else style & ~0x20)

    def present(self, text, state):
        """Grow to show a message."""
        self.state, self.until = state, math.inf if state in BUSY else time.monotonic() + max(3.5, 0.07 * len(text))
        self.sky.itemconfig(self.text, text=text if len(text) <= LONGEST else text[:LONGEST] + "…")
        self.sky.itemconfig(self.hint, text="Esc or moving the mouse stops me" if state == "working" else "")
        left, top, right, bottom = self.sky.bbox(self.text)
        width, height = right - left, bottom - top
        if state == "working":
            left, top, right, bottom = self.sky.bbox(self.hint)
            width, height = max(width, right - left), height + bottom - top
        self.goal = [min(self.px(WIDTH), width + self.px(74)), min(self.px(HEIGHT), max(self.px(44), height + self.px(22)))]
        self.place()

    def rest(self):
        self.state, self.goal = "ready", [self.px(side) for side in REST]
        self.sky.itemconfig(self.text, text="")
        self.sky.itemconfig(self.hint, text="")

    def place(self):
        """Top centre of the screen the user is working on. Out of the way of a film or a game that fills that screen."""
        self.placed, front = time.monotonic(), user32.GetForegroundWindow()
        info = (ctypes.c_long * 10)(40)  # MONITORINFO: size, whole screen, area without the taskbar, flags
        user32.GetMonitorInfoW(user32.MonitorFromWindow(front, 2), info)
        left, top, right, bottom = info[1:5]
        self.covered = win.is_full_screen(front, (left, top, right - left, bottom - top))
        x, y = (info[5] + info[7] - self.px(WIDTH)) // 2, info[6] + self.px(6)
        user32.SetWindowPos(self.handle, -1, x, y, 0, 0, 0x11)  # on top, without resizing it or taking the keyboard

    def tick(self, seconds, level):
        """Draw the next moment. True while it changes shape, so the next one should come soon."""
        now, stays = time.monotonic(), self.is_minimized()
        if stays and not self.stays and self.state not in BUSY:
            self.present(WELCOME.format(keys.name(keys.DO)), "ready")
        self.stays = stays
        if now > self.until:
            self.until = math.inf
            self.rest()
        if stays and now - self.placed > 0.5:
            self.place()
        busy, resting = self.state in BUSY, self.until == math.inf and self.state == "ready"
        seen = not self.is_in_front() and (stays and not self.covered if resting else True)
        self.let_clicks_through(busy or not stays or not seen)
        moving = max(abs(goal - size) for goal, size in zip(self.goal, self.size)) > 0.5
        share = 1 - math.exp(-14 * seconds)
        self.size = [size + (goal - size) * share for goal, size in zip(self.goal, self.size)] if moving else list(self.goal)
        alpha = 250 if seen else 0
        fading = self.alpha != alpha
        if fading:
            self.alpha = alpha if abs(alpha - self.alpha) < 4 else self.alpha + (alpha - self.alpha) * share
            user32.SetLayeredWindowAttributes(self.handle, 0, round(self.alpha), 2)
        self.beat += seconds * (9 if busy else 0)
        if self.alpha and (busy or moving or fading or self.drawn != self.state):  # Bolo runs all day, so at rest it draws nothing
            self.draw(level)
            self.drawn = self.state
        return moving or self.alpha != alpha

    def draw(self, level):
        width, height = (round(side) for side in self.size)
        middle, round_by = self.px(WIDTH) // 2, min(height / 2, self.px(24))
        left, right = middle - width // 2, middle + width // 2
        if self.shape != (width, height):
            self.shape = width, height
            corners = ((right - round_by, round_by, -90), (right - round_by, height - round_by, 0),
                       (left + round_by, height - round_by, 90), (left + round_by, round_by, 180))
            edge = [(x + (round_by - 1) * math.cos(math.radians(start + turn)), y + (round_by - 1) * math.sin(math.radians(start + turn)))
                    for x, y, start in corners for turn in range(0, 91, 9)]
            self.sky.coords(self.body, *(value for point in edge for value in point))
            region = win.gdi32.CreateRoundRectRgn(left, 0, right + 1, height + 1, round(2 * round_by), round(2 * round_by))
            user32.SetWindowRgn(self.handle, region, True)  # Windows owns the region from here on
            inside = self.sky.bbox(self.text) or (0, 0, 0, 0)
            below = self.sky.bbox(self.hint) or (0, 0, 0, 0)
            both = inside[3] - inside[1] + (below[3] - below[1] if self.state == "working" else 0)
            top = max(self.px(8), (height - both) // 2)
            self.sky.coords(self.text, left + self.px(52), top)
            self.sky.coords(self.hint, left + self.px(52), top + inside[3] - inside[1])
        first = left + (self.px(20) if self.goal[0] > self.px(REST[0]) else (width - self.px(7) * (BARS - 1)) // 2)
        centre = min(height // 2, self.px(24)) if height > self.px(44) else height // 2
        for i, bar in enumerate(self.bars):
            wave = (1 + math.sin(self.beat + i * 1.5)) / 2
            tall = {"listening": 0.15 + 1.5 * level * (0.4 + 0.6 * wave), "thinking": 0.2 + 0.5 * wave,
                    "working": 0.2 + 0.8 * wave}.get(self.state, (0.3, 0.8, 0.55, 0.25)[i])
            half, x = self.px(8) * min(1.0, tall), first + i * self.px(7)
            self.sky.coords(bar, x, centre - half, x, centre + half)
            self.sky.itemconfig(bar, fill=DOTS[self.state])


class Ring:
    """A ring around something on the screen, to show where it is. It lets clicks through and fades after a while."""

    def __init__(self, root, scale):
        self.top, self.edge, self.until = tk.Toplevel(root), max(4, round(5 * scale)), 0.0
        self.top.withdraw()
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True, "-transparentcolor", BACK)
        self.sky = tk.Canvas(self.top, bg=BACK, highlightthickness=0)
        self.sky.pack(fill="both", expand=True)

    def around(self, left, top, right, bottom):
        gap = 2 * self.edge
        width, height = right - left + 2 * gap, bottom - top + 2 * gap
        self.sky.delete("all")
        self.sky.create_rectangle(self.edge, self.edge, width - self.edge, height - self.edge, outline=DOTS["ready"], width=self.edge)
        self.top.geometry(f"{width}x{height}+{left - gap}+{top - gap}")
        self.top.deiconify()
        self.top.update_idletasks()
        handle = user32.GetAncestor(self.top.winfo_id(), 2)
        user32.SetWindowLongW(handle, -20, user32.GetWindowLongW(handle, -20) | 0x080800A0)  # as the island, with clicks passing through
        user32.SetWindowPos(handle, -1, left - gap, top - gap, width, height, 0x10)
        self.until = time.monotonic() + SHOWN

    def tick(self, over=False):
        if self.until and (over or time.monotonic() > self.until):
            self.until = 0.0
            self.top.withdraw()

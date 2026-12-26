"""Bolo works real practice windows with the real mouse and keyboard. Leave the mouse alone while it runs.

Run: python test_screen.py              (scripted answers instead of Sarvam: free, about two minutes)
     python test_screen.py check_files  (only that check)
     python test_screen.py --live       (Sarvam decides what to do: about a minute, uses a little credit)
"""
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import winreg
from pathlib import Path

TITLE = "Bolo practice"


def beside():
    """Left edge of a monitor to the right of the main one, or 0. Practice windows open there, out of the user's way."""
    import win
    main, left, width = (win.user32.GetSystemMetrics(index) for index in (0, 76, 78))  # 76, 78: all monitors together
    return main if left + width > main else 0


def form(result_path):
    """A window that doesn't describe its controls, so Bolo has to go by the picture."""
    import tkinter as tk

    left = beside() + 200  # importing win there makes this window use real pixels, like most apps
    root = tk.Tk()
    root.title(TITLE)
    root.geometry(f"760x460+{left}+140")
    root.attributes("-topmost", True)
    fields, state = {}, {"clicked": []}

    def save(button=None):
        if button:
            state["clicked"].append(button)
            status.config(text=f"{button}: done")
        Path(result_path).write_text(json.dumps(state | {k: v.get() for k, v in fields.items()}), encoding="utf-8")
        if not button:
            root.after(150, save)

    for name in ("Name", "City", "Message"):
        tk.Label(root, text=name, font=("Segoe UI", 13)).pack(anchor="w", padx=30, pady=(12, 0))
        fields[name] = tk.Entry(root, font=("Segoe UI", 13), width=60)
        fields[name].pack(padx=30, anchor="w")
    row = tk.Frame(root)
    row.pack(anchor="w", padx=30, pady=25)
    for text in ("Save draft", "Send", "Delete"):
        tk.Button(row, text=text, font=("Segoe UI", 13), command=lambda t=text: save(t)).pack(side="left", padx=8)
    status = tk.Label(root, text="", font=("Segoe UI", 13))
    status.pack(anchor="w", padx=30)
    root.after(100, root.focus_force)
    root.after(150, save)
    root.after(60000, root.destroy)
    root.mainloop()


# A native Windows app, which describes its controls.
NATIVE_FORM = r"""
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type -Namespace W -Name U -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[W.U]::SetProcessDPIAware() | Out-Null
$f = New-Object Windows.Forms.Form -Property @{Text='TITLE'; Width=760; Height=640; TopMost=$true; StartPosition='CenterScreen'}
$f.Font = New-Object Drawing.Font('Segoe UI', 12)
$state = @{clicked=@()}; $boxes = @{}; $y = 20
foreach ($n in 'Name','City','Message','Password','Notes') {
  $l = New-Object Windows.Forms.Label -Property @{Text=$n; Left=30; Top=$y; Width=110}; $f.Controls.Add($l)
  $kind = if ($n -eq 'Notes') { 'RichTextBox' } else { 'TextBox' }  # Notepad is a rich text box too
  $b = New-Object Windows.Forms.$kind -Property @{Left=150; Top=$y; Width=500; AccessibleName=$n}; $f.Controls.Add($b)
  if ($n -eq 'Password') { $b.UseSystemPasswordChar = $true }
  if ($n -eq 'Notes') { $b.Height = 120; $b.Text = "First line`r`nsecond one`r`nThird line"; $y += 80 }
  $boxes[$n] = $b; $y += 60 }
$x = 30
foreach ($n in 'Save draft','Send','Delete') {
  $b = New-Object Windows.Forms.Button -Property @{Text=$n; Left=$x; Top=$y; Width=150; Height=45}
  $b.Add_Click({ $state.clicked += $this.Text; $s.Text = $this.Text + ': done'
    if ($this.Text -eq 'Delete' -and [Windows.Forms.MessageBox]::Show($f, 'Delete everything?', 'TITLE question', 'OKCancel') -eq 'OK') {
      $state.clicked += 'really deleted' } }); $f.Controls.Add($b); $x += 170 }
$s = New-Object Windows.Forms.Label -Property @{Left=30; Top=($y + 60); Width=400}; $f.Controls.Add($s)
$t = New-Object Windows.Forms.Timer -Property @{Interval=150}
$t.Add_Tick({ $o = @{clicked=$state.clicked}; foreach ($n in $boxes.Keys) { $o[$n] = $boxes[$n].Text }
  [IO.File]::WriteAllText('PATH', ($o | ConvertTo-Json)) }); $t.Start()
$f.Add_Shown({ $f.Activate() }); [void]$f.ShowDialog()
"""

# A web page with shortcuts, like Gmail, a button without a name, and text that acts as a button. It reports through its title.
WEB_PAGE = f"""<!doctype html><meta charset="utf-8"><title>{TITLE} page</title><body style="font:18px sans-serif">
<p>Just some text on a page.</p><p><input aria-label="City"></p>
<div style="display:flex"><button style="width:60px;height:40px" onclick="clicked += 'icon '"><svg width="20" height="20"><circle cx="10" cy="10" r="8"/></svg></button>
<div style="width:200px;height:40px" onclick="clicked += 'delete '">Delete everything</div></div>
<div id="chat" role="textbox" aria-label="Type a message" contenteditable style="border:1px solid; padding:8px">send me file now</div>
<p><textarea aria-label="Notes" rows="4">First line\nsecond one\nThird line</textarea></p>
<script>let shortcuts = "", clicked = "";
addEventListener("keydown", e => {{ if (document.activeElement === document.body && e.key.length === 1) shortcuts += e.key }});
setInterval(() => document.title = "{TITLE} page " + JSON.stringify(
  {{city: document.querySelector("input").value, chat: chat.innerText, notes: document.querySelector("textarea").value,
    shortcuts, clicked}}), 100)</script>"""

# A small Notepad with someone's notes in it. Ctrl+N starts a new page and keeps the old one.
EDITOR_FORM = r"""
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$f = New-Object Windows.Forms.Form -Property @{Text='TITLE - Notepad'; Width=760; Height=560; TopMost=$true; StartPosition='CenterScreen'; KeyPreview=$true}
$b = New-Object Windows.Forms.RichTextBox -Property @{Dock='Fill'; Font=(New-Object Drawing.Font('Consolas', 13)); AccessibleName='Text editor'}
$b.Text = "Meeting notes, 12 December`r`nAsha will send the budget."
$f.Controls.Add($b); $pages = New-Object Collections.ArrayList
$f.Add_KeyDown({ if ($_.Control -and $_.KeyCode -eq 'N') { [void]$pages.Add($b.Text); $b.Text = ''; $_.SuppressKeyPress = $true } })
$t = New-Object Windows.Forms.Timer -Property @{Interval=150}
$t.Add_Tick({ [IO.File]::WriteAllText('PATH', (@{pages=@($pages); text=$b.Text} | ConvertTo-Json)) }); $t.Start()
$f.Add_Shown({ $f.Activate(); $b.Focus() }); [void]$f.ShowDialog()
"""


def last_input():
    """When the mouse or keyboard was last used, by anyone."""
    info = (ctypes.c_uint * 2)(8, 0)  # LASTINPUTINFO
    ctypes.windll.user32.GetLastInputInfo(info)
    return info[1]


def wait_until_idle(seconds=6, give_up=75):
    """Don't fight the user for the mouse."""
    for _ in range(give_up * 2):
        if last_input() == Window.ours or ctypes.windll.kernel32.GetTickCount() - last_input() > seconds * 1000:
            return
        time.sleep(0.5)
    sys.exit("SKIPPED: you're using the computer. Run this again and leave the mouse alone.")


def only_practice(events):
    """Keys and clicks reach practice windows only. When the user brings something else to the front, the check stops."""
    if not win.window_title(win.user32.GetForegroundWindow()).startswith((TITLE, win.QUESTION)):
        raise screen.TakenOver
    return SEND(events)


def installed_browser():
    for name in ("msedge.exe", "chrome.exe", "brave.exe"):
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                return winreg.QueryValue(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{name}").strip('"')
            except OSError:
                pass
    sys.exit("SKIPPED: this check needs Edge, Chrome or Brave.")


class Window:
    """Opens a practice window, puts it in front and closes it afterwards."""

    ours = None  # the last input came from these checks, not from the user

    def __init__(self, kind):
        self.folder = Path(tempfile.mkdtemp(prefix=f"{TITLE} "))
        self.report = self.folder / "form.json"
        self.program = {"editor": "notepad", "files": "explorer"}.get(kind, "chrome" if "browser" in kind else "practice")
        if kind == "picture only":
            command = [sys.executable, "-B", __file__, "--form", str(self.report)]
        elif kind in ("native", "editor"):
            form = NATIVE_FORM if kind == "native" else EDITOR_FORM
            script = self.folder / "form.ps1"
            script.write_text(form.replace("TITLE", TITLE).replace("PATH", str(self.report)), encoding="utf-8-sig")
            command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(script)]
        elif kind == "files":
            (self.folder / "holiday.txt").write_text("hello", encoding="utf-8")
            command = ["explorer.exe", str(self.folder)]
        else:  # a browser with its own empty profile
            page = self.folder / "page.html"
            page.write_text(WEB_PAGE, encoding="utf-8")
            command = [installed_browser(), page.as_uri() if kind == "whole browser" else f"--app={page.as_uri()}",
                       f"--user-data-dir={self.folder / 'profile'}", "--no-first-run", "--no-default-browser-check",
                       "--window-size=900,700", "--window-position=300,150"]
        self.command = command

    def __enter__(self):
        wait_until_idle()
        win.program = lambda window: self.program  # the native forms belong to PowerShell, which is off limits
        self.mouse, self.was = win.cursor(), None
        self.process = subprocess.Popen(self.command)
        for _ in range(100):
            self.handle = self.find()
            if self.handle and not self.was:
                self.was = win.window_rect(self.handle)[:2]
                self.move(beside() + 200, 100)
            if self.handle and self.handle == win.user32.GetForegroundWindow():
                time.sleep(0.8)
                ui.controls(self.handle)  # browsers describe a page only after someone asks once
                time.sleep(0.3)
                return self
            if self.handle:
                SEND([win.mouse(1)])  # a mouse move of nothing, because Windows lets only the last one to give input do this
                win.user32.SetForegroundWindow(self.handle)
            time.sleep(0.1)
        self.__exit__()
        sys.exit("The practice window never came to the front. Run this again.")

    def move(self, left, top):
        win.user32.SetWindowPos(self.handle, None, left, top, 0, 0, 0x15)  # without resizing it or bringing it forward

    @staticmethod
    def find():
        """The practice window, or None. Never one of the user's own windows."""
        window = win.user32.GetWindow(win.user32.GetForegroundWindow(), 0)  # 0: the topmost window
        while window and not (win.user32.IsWindowVisible(window) and win.window_title(window).startswith(TITLE)):
            window = win.user32.GetWindow(window, 2)  # 2: the next one down
        return window

    def __exit__(self, problem=None, *_):
        if problem is not screen.TakenOver:
            win.user32.SetCursorPos(*self.mouse)
        if self.program == "explorer" and self.handle:  # its windows all share one program, so only close this window
            self.move(*self.was)  # Explorer opens the next one where the last one was
            win.user32.PostMessageW(self.handle, 0x10, 0, 0)
        subprocess.run(["taskkill", "/PID", str(self.process.pid), "/T", "/F"], capture_output=True)
        Window.ours = last_input()
        time.sleep(0.5)
        shutil.rmtree(self.folder, ignore_errors=True)

    def state(self):
        time.sleep(0.4)
        if self.report.exists():
            return json.loads(self.report.read_text(encoding="utf-8"))
        title = ctypes.create_unicode_buffer(1000)
        win.user32.GetWindowTextW(self.handle, title, 1000)
        return json.loads(title.value.partition("page ")[2])

    def focus(self, name):
        win.click(*ui.center(next(c for c in ui.controls(self.handle) if c.name == name)))
        time.sleep(0.2)


def scripted(*replies):
    """Answers instead of Sarvam. <City> becomes the number of the control called City."""
    replies = iter(replies)

    def chat(model, system, user, **options):
        numbers = {name.partition(" = ")[0]: number for number, name in re.findall(r"^#(\d+) (?:list item|\S+) (.*)$", user[0]["text"], re.M)}
        return re.sub(r"<(.+?)>", lambda found: "#" + numbers[found[1]], next(replies))

    api.chat = chat


def run(request="practice", answer=True, history=()):
    """Returns (state, message, questions asked)."""
    asked = []
    win.confirm = lambda question, window: asked.append(question.splitlines()[0]) or answer
    win.stop.clear()
    start = time.monotonic()
    result = screen.run(request, lambda commands: None, history)
    print(f"      {result}, asked {asked}, {time.monotonic() - start:.1f}s")
    return *result, asked


def user_presses(key):
    """As from the real keyboard. Bolo ignores the Esc and Alt that it presses itself. Esc goes anywhere, so nothing stays open."""
    (SEND if key == "escape" else only_practice)([win.event(key, 0), win.event(key, 2)])


def answer(key, seconds):
    """Press a key once the real question has been on screen for so long. Never leaves the question open."""
    def press():
        while not (question := win.user32.FindWindowW("#32770", win.QUESTION)):
            time.sleep(0.02)
        time.sleep(seconds)
        user_presses(key)
        time.sleep(3)
        if win.user32.FindWindowW("#32770", win.QUESTION) == question:
            user_presses("escape")
    win.confirm = CONFIRM
    win.stop.clear()
    threading.Thread(target=press, daemon=True).start()


def click_on(window, point, label, verb="click"):
    """Click a point the way the model does without the list. Returns the question; the answer is No."""
    asked = []
    win.confirm = lambda question, _: asked.append(question.splitlines()[0])
    win.stop.clear()
    result = screen.attempt((verb, *point, label), window.handle, (20000, 20000, 0, 0, 1))
    return asked[0].removeprefix("Bolo wants to ") if asked else result


def check_island():
    print("1. The island keeps out of the way")
    in_front = win.user32.GetForegroundWindow()
    overlay.start()
    overlay.show("நாளைக்கு meeting இருக்கு · कल मीटिंग है")
    time.sleep(0.8)
    bubble = overlay._window
    left, top, width, _ = win.window_rect(bubble)
    middle = ctypes.wintypes.POINT(left + width // 2, top + 15)
    shape = ctypes.wintypes.RECT()
    assert win.user32.GetForegroundWindow() == in_front, "it took the keyboard"
    assert win.user32.GetAncestor(win.user32.WindowFromPoint(middle), 2) != bubble, "clicks don't pass through"
    visible = win.capture(bubble)[0]
    assert win.capture(bubble)[0] == visible, "something behind the island is moving, so this can't be checked"
    with overlay.hidden():
        assert win.capture(bubble)[0] != visible, "it is in Bolo's own picture, or it was never visible"
    ctypes.windll.user32.GetWindowRgnBox(ctypes.c_void_p(bubble), ctypes.byref(shape))
    before = shape.right - shape.left
    overlay.show("Done")
    time.sleep(0.8)
    ctypes.windll.user32.GetWindowRgnBox(ctypes.c_void_p(bubble), ctypes.byref(shape))
    assert win.user32.GetForegroundWindow() == in_front and shape.right - shape.left < before, "it shrinks to fit"


def check_first_start():
    print("0a. Without a key, the window asks for one")
    import tkinter

    import window
    root, keys, real = tkinter.Tk(), [], (api.load_key, api.save_key)
    root.withdraw()
    api.load_key, api.save_key = lambda: "", lambda key: len(key) > 9 and not keys.append(key)
    own = window.Window(root, root.winfo_fpixels("1i") / 96, lambda _: None, lambda: None, root.destroy)
    root.update()
    assert own.key and own.key.cget("show"), "the key isn't readable on screen"
    own.key.insert(0, "wrong")
    own.save_key()
    assert own.key and not keys and "key" in own.key_help.cget("text"), "it says what is wrong and keeps asking"
    own.key.delete(0, "end")
    own.key.insert(0, "example-key")
    own.save_key()
    root.update()
    assert keys == ["example-key"] and own.key is None and own.line.winfo_viewable()
    api.load_key = lambda: "there is one"
    own.ask_key()
    root.update()
    assert own.key.get() == "", "the old key is never shown"
    own.close_key()
    assert own.key is None, "changing it can be cancelled"
    api.load_key, api.save_key = real
    root.destroy()


def check_window():
    print("0. Bolo's own window")
    import tkinter

    import apps
    import window
    asked, stopped, saved = [], [], []
    root = tkinter.Tk()
    root.withdraw()
    with_key, api.load_key = api.load_key, lambda: "there is one"
    own = window.Window(root, root.winfo_fpixels("1i") / 96, asked.append, lambda: stopped.append(1), root.destroy)
    api.load_key = with_key
    own.line.insert(0, "  open brave ")
    own.send(), own.send()
    assert asked == ["open brave"] and not own.line.get(), "Enter sends it once, and an empty line sends nothing"
    for text, state in (("What should I do?", "listening"), ("Thinking…", "thinking"), ("“open brave”", "thinking"),
                        ("open brave", "working"), ("I opened it. 😀", "done"), ("I'll be late.", "done")):
        own.add(text, state)
        for level in (0.0, 0.5, 1.0):
            own.tick(0.04, level)
            root.update()
        assert own.word.cget("text") == window.NAMES[state] and (own.stopper.cget("state") == "disabled") == (state == "done")
        own.stopper.invoke()
    assert own.text.get("1.0", "end").split("\n")[:4] == ["“open brave”", "open brave", "I opened it. 😀", "I'll be late."]
    assert len(stopped) == 4, "Stop works while Bolo is busy, and only then"
    own.since -= window.RESULT_SECONDS + 1
    own.tick(0.04, 0.0)
    assert own.word.cget("text") == "Ready"
    for _ in range(window.MOST_LINES + 50):
        own.add("x", "working")
    assert int(own.text.index("end").split(".")[0]) <= window.MOST_LINES + 2, "the transcript doesn't grow forever"
    own.clear()
    picked, with_real = [""], (window.filedialog.askopenfilename, api.save_setting)
    window.filedialog.askopenfilename, api.save_setting = lambda **_: picked[0], lambda *setting: saved.append(setting)
    own.pick_paper()
    assert asked == ["open brave"], "closing the file window asks for nothing"
    picked[0] = "C:/papers/bill.png"
    own.pick_paper()
    assert asked.pop() == Path("C:/papers/bill.png")
    own.languages.set("தமிழ்"), own.switch_language("தமிழ்")
    assert saved.pop() == ("BOLO_LANGUAGE", "ta-IN")
    window.filedialog.askopenfilename, api.save_setting = with_real
    learned, real = [], apps.learn
    apps.learn = lambda *words: learned.append(words) or words[0] != "bad"
    own.correct()
    assert not own.line.get() and "Select" in own.detail.cget("text"), "it says what to do first"
    own.add("I met Byju today.", "done")
    own.text.tag_add("sel", "1.6", "1.11")  # a double-click takes the space too
    own.correct()
    assert own.line.get() == "Byju -> ", "it waits for the right word"
    own.send()
    assert not learned and own.line.get() == "Byju -> ", "nothing is learned without one"
    own.line.insert("end", "Baiju")
    own.send()
    assert learned == [("Byju", "Baiju")] and not own.line.get() and asked == ["open brave"], "it isn't a request"
    own.line.insert(0, "bad -> x")
    own.send()
    assert own.word.cget("text") == window.NAMES["problem"]
    apps.learn = real
    own.clear()
    with_real, api.save_setting = api.save_setting, lambda *setting: saved.append(setting)
    own.aloud.set(True), own.switch_voice()
    api.save_setting = with_real
    assert saved == [("BOLO_VOICE", "on")] and not own.text.get("1.0", "end").strip()
    mics, tried, with_real = ["Headset", "Webcam"], [], (window.recorder.microphones, window.recorder.try_out, api.save_setting, win.starts_with_windows, win.start_with_windows)
    window.recorder.microphones, window.recorder.try_out = lambda: mics, lambda: tried.append(1)
    api.save_setting = lambda *setting: saved.append(setting)
    win.starts_with_windows, win.start_with_windows = lambda: True, lambda on: saved.append(("start", on))
    globe = own.sky.winfo_rootx()
    own.open_settings()
    root.update()
    assert own.mics.winfo_viewable() and not own.papers.winfo_viewable() and own.at_start.get(), "settings take the place of the keys"
    assert abs(own.sky.winfo_rootx() - globe) < 3 and own.sky.winfo_viewable(), "and the globe stays where it is"
    for part in own.settings.winfo_children():
        assert part.winfo_y() + part.winfo_height() <= own.settings.winfo_height() and part.winfo_width() <= own.settings.winfo_width(), "all of it fits"
    own.list_microphones()
    menu = own.mics["menu"]
    assert [menu.entrycget(i, "label") for i in range(3)] == [window.WINDOWS_MIC, "Headset", "Webcam"]
    mics.append("Earbuds"), own.list_microphones()
    assert menu.index("end") == 3, "one that was just plugged in"
    menu.invoke(1)
    time.sleep(0.2)
    assert saved[-1] == ("BOLO_MIC", "Headset") and own.mic.get() == "Headset" and tried == [1], "choosing one tries it out"
    menu.invoke(0)
    assert saved[-1] == ("BOLO_MIC", "") and own.mic.get() == window.WINDOWS_MIC
    own.at_start.set(False), own.switch_start()
    assert saved[-1] == ("start", False)
    before = {name: os.environ.pop(name, None) for name in keys.SETTINGS.values()}
    api.save_setting = os.environ.__setitem__
    own.open_settings()
    assert [own.keys[action].get() for action in keys.SETTINGS] == ["Right Ctrl", "F8", "F9"]
    own.choose_key(keys.DO, "F8")
    assert [own.keys[action].get() for action in keys.SETTINGS] == ["Right Ctrl", "F9", "F8"], "the two swap"
    assert [own.caps[action].cget("text") for action in keys.SETTINGS] == ["Right Ctrl", "F9", "F8"], "the first page says so too"
    own.add("", "ready")
    assert own.detail.cget("text").startswith("Hold F8 "), own.detail.cget("text")
    own.choose_key(keys.TYPE, "Scroll Lock")
    root.update()
    for name, value in before.items():
        os.environ.pop(name, None)
        if value is not None:
            os.environ[name] = value
    own.close_settings()
    root.update()
    assert own.papers.winfo_viewable() and not own.mics.winfo_viewable()
    window.recorder.microphones, window.recorder.try_out, api.save_setting, win.starts_with_windows, win.start_with_windows = with_real
    assert not own.update.winfo_manager()
    window.about.newer = "1.1"
    own.tick(0.04, 0.0)
    root.update()
    assert own.update.winfo_viewable() and own.update.cget("text") == "Get Bolo 1.1"
    bottom = own.side.winfo_children()[-1]
    above = own.side.winfo_children()[-2]
    assert above.winfo_y() + above.winfo_height() <= bottom.winfo_y(), "there is room for it"
    window.about.newer = ""
    api.load_key = lambda: "there is one"
    own.hide()
    assert own.is_minimized(), "the X leaves the island"
    own.reopen()
    root.update()
    assert not own.is_minimized() and own.top.winfo_viewable()
    api.load_key = with_key
    under = win.behind(own.handle)
    assert under is None or under != own.handle and win.process_id(under) != win.process_id(own.handle)
    own.add("", "ready")
    own.tick(1, 0.0)
    drawn = own.turn
    own.tick(0.04, 0.0)
    assert own.turn == drawn, "it rests while nothing happens"
    root.destroy()

    api.load_key, root = lambda: "there is one", tkinter.Tk()
    root.withdraw()
    in_front = win.user32.GetForegroundWindow()
    own = window.Window(root, root.winfo_fpixels("1i") / 96, asked.append, lambda: None, root.destroy, hidden=True)
    root.update()
    assert own.is_minimized() and win.user32.GetForegroundWindow() == in_front, "started with Windows, it only shows the island"
    handle, own.handle = own.handle, 0  # as if another window stayed in front
    own.reopen()
    for _ in range(3):
        own.tick(1, 0.0)
        root.update()
    left, top, right, bottom = own.sky.bbox("all")
    assert min(right - left, bottom - top) > own.px(150), "the globe is drawn in its full size"
    own.handle = handle
    assert own.top.winfo_viewable() and win.user32.GetAncestor(own.top.winfo_id(), 2) == own.handle, "it is still the same window"
    api.load_key, closed = lambda: "", []
    own.close = lambda: closed.append(1)
    own.hide()
    assert closed == [1], "without a key, the X quits"
    api.load_key = with_key
    root.destroy()


def check_minimized():
    print("1b. Minimized, the island stays and opens the window again")
    import tkinter

    import island
    root, state, opened = tkinter.Tk(), {"minimized": False, "front": False}, []
    pill = island.Island(root, root.winfo_fpixels("1i") / 96, lambda: state["minimized"], lambda: state["front"], lambda: opened.append(1))

    def later(seconds=1.0):
        for _ in range(int(seconds / 0.05)):
            pill.tick(0.05, 0.5)
            root.update()
        return pill.alpha > 0, pill.passes

    assert later() == (False, True), "nothing to show"
    for text, kind in (("", "done"), ("Thinking…", "thinking"), ("நாளைக்கு 😀 " * 60, "working"), ("x", "problem")):
        pill.present(text, kind)
        assert later() == (True, True), "clicks go to the app under it"
    state["front"] = True
    assert later() == (False, True), "Bolo's own window shows it already"
    state.update(minimized=True, front=False)
    later()
    pill.until = 0
    pill.covered = False
    pill.placed = time.monotonic() + 60  # whatever is in front now doesn't matter here
    assert later() == (True, False) and pill.size == [pill.px(side) for side in island.REST], "at rest it takes clicks"
    pill.covered = True
    assert later() == (False, True), "not over a film"
    pill.sky.event_generate("<Button-1>")
    assert opened == [1]
    root.destroy()


def check_native():
    print("2. A native app: steps Windows can confirm need only one look")
    with Window("native") as window:
        scripted('click <Name>\ntype "Kavin"\nclick <City>\ntype "மதுரை Madurai"\ndone "filled"')
        assert run() == ("done", "filled", [])
        state = window.state()
        assert (state["Name"], state["City"]) == ("Kavin", "மதுரை Madurai"), state

        scripted('click <Name>\npress ctrl+a\ntype "Asha"', 'done "changed"')
        assert run()[0] == "done" and window.state()["Name"] == "Asha", "classic text boxes ignore Ctrl+A"

        print("3. A button press is only believed after a fresh look, and Send asks first")
        scripted('click <Save draft>\ndone "too early"', 'done "saved"')
        assert run() == ("done", "saved", []) and window.state()["clicked"] == ["Save draft"]
        scripted('click <Send>\ndone "sent"')
        assert run(answer=False)[::2] == ("problem", ['Bolo wants to click "Send".']) and window.state()["clicked"] == ["Save draft"]

        print("4. OK in a dialog asks again")
        scripted("click <Delete>", "click <OK>")
        original, answers = win.confirm, iter([True, False])
        win.stop.clear()
        questions = []
        win.confirm = lambda question, _: questions.append(question.splitlines()[0]) or next(answers)
        result = screen.run("delete it", lambda commands: None)
        win.confirm = original
        print(f"      {result}, asked {questions}")
        assert len(questions) == 2 and "OK" in questions[1] and "really deleted" not in window.state()["clicked"]
        win.press("tab"), win.press("enter")  # Cancel
        time.sleep(0.4)

        print("   The real question: a stray key and Esc mean No, and after Yes the button is pressed")
        for key, seconds, clicked in (("y", 0.1, 2), ("escape", 1, 2), ("y", 1, 3)):
            scripted("click <Send>", 'done "sent"')
            answer(key, seconds)
            result = screen.run("send it", lambda commands: None)
            print(f"      {key} after {seconds}s: {result}")
            assert len(window.state()["clicked"]) == clicked and result[0] == ("done" if clicked == 3 else "problem"), window.state()
        window.focus("Message")
        answer("y", 1)
        assert screen.attempt(("press", "enter"), window.handle, (0, 0, 0, 0, 1)) == "ok", "the focus comes back after the question"

        print("5. A password field stays empty")
        scripted('click <Password>\ntype "hello123"', 'say "Please type it yourself"')
        assert run()[0] == "say" and window.state()["Password"] == ""

        print("6. Esc stops typing. The mouse, Alt (as in Alt+Tab) and the talk keys stop everything")
        window.focus("Message")
        win.stop.clear()
        threading.Timer(0.5, user_presses, ["escape"]).start()
        assert win.type_text("a" * 200, window.handle) == "Stopped typing."
        assert 5 < len(window.state()["Message"]) < 150
        for take_over in (lambda: win.user32.SetCursorPos(beside() + 5, 5), lambda: user_presses("alt"), lambda: win.press("talk")):
            scripted("wait", "wait")
            threading.Timer(0.7, take_over).start()
            try:
                run()
                raise AssertionError("it kept going")
            except screen.Stopped as stopped:
                print(f"      {stopped}")
        time.sleep(0.3)
        win.press("alt")  # closes the menu that the first Alt opened
        time.sleep(0.2)
        scripted('click <Message>\npress ctrl+a\ntype "' + "b" * 300 + '"')
        threading.Timer(1.5, win.user32.SetCursorPos, [beside() + 5, 5]).start()
        try:
            run()
            raise AssertionError("it kept typing")
        except screen.TakenOver:
            assert 0 < window.state()["Message"].count("b") < 250

        print("7. The selected line is replaced and the other lines stay")
        check_one_line(window)
        assert window.state()["Notes"].splitlines() == ["First line", "Second line, please.", "Third line"], window.state()["Notes"]


def check_hands():
    print("7b. Right click, drag, several lines, and keys that Bolo itself presses")
    with Window("native") as window:
        notes = next(c for c in ui.controls(window.handle) if c.name == "Notes")
        area = (20000, 20000, 0, 0, 1)
        win.stop.clear()
        # drag over the first line: from its start to far right
        row = notes.top + 14
        assert screen.attempt(("drag", ((notes.left + 6, row), (notes.left + 300, row))), window.handle, area) == "ok"
        assert "First line" in ui.selected(), repr(ui.selected())
        for combo in ("escape", "alt+left", "ctrl+end"):
            assert screen.attempt(("press", combo), window.handle, area) == "ok", combo
            time.sleep(0.1)
            assert not win.stop.is_set(), f"its own {combo} stopped it"
        with_real, win.program = win.program, lambda window: "notepad"
        assert screen.attempt(("type", r"\nmilk\neggs"), window.handle, area) in ("ok", "checked")
        win.program = with_real
        assert window.state()["Notes"].splitlines()[-2:] == ["milk", "eggs"], window.state()["Notes"]
        name = next(c for c in ui.controls(window.handle) if c.name == "Name")
        result = screen.attempt(("right", *ui.center(name), "Name", name), window.handle, area)
        assert result == "ok", result
        time.sleep(0.5)
        menu = win.user32.FindWindowW("#32768", None)  # a classic menu
        assert menu, "no menu opened"
        assert screen.attempt(("press", "escape"), win.user32.GetForegroundWindow(), area) == "ok" and not win.stop.is_set()
        user_presses("escape")
        time.sleep(0.2)
        assert win.stop.is_set(), "the user's own Esc no longer stops Bolo"
        win.stop.clear()

        print("7c. The mouse taken away while it drags")
        win.watch_mouse(True)
        threading.Timer(0.3, win.user32.SetCursorPos, [beside() + 5, 5]).start()
        assert not win.drag([(notes.left + 6, row), (notes.left + 300, row), (notes.left + 6, row + 30), (notes.left + 300, row)])
        win.watch_mouse(False)
        win.stop.clear()

    print("7d. Going to another window and back")
    with Window("native") as one:
        listed = win.others(one.handle)
        assert one.handle not in listed and all(win.window_title(other) for other in listed)
        two = subprocess.Popen([sys.executable, "-B", __file__, "--form", str(one.folder / "two.json")])
        try:
            for _ in range(80):
                time.sleep(0.1)
                if (other := win.user32.GetForegroundWindow()) != one.handle and win.window_title(other) == TITLE:
                    break
            assert one.handle in win.others(other) and win.bring(one.handle) and win.user32.GetForegroundWindow() == one.handle
            win.user32.ShowWindow(one.handle, 6)  # minimized
            time.sleep(0.4)
            assert one.handle in win.others(win.user32.GetForegroundWindow()) and win.bring(one.handle), "a minimized window comes back too"
        finally:
            two.kill()


def check_ring():
    print("1c. The ring around something: seen, clicked through, and gone when Bolo goes on")
    import tkinter

    import island
    in_front = win.user32.GetForegroundWindow()
    root = tkinter.Tk()
    root.withdraw()
    ring = island.Ring(root, 1.5)
    ring.around(400, 300, 520, 340)
    root.update()
    handle = win.user32.GetAncestor(ring.top.winfo_id(), 2)
    middle, edge = ctypes.wintypes.POINT(460, 320), ctypes.wintypes.POINT(390, 320)
    assert win.user32.IsWindowVisible(handle) and win.window_rect(handle)[0] < 400
    for point in (middle, edge):
        assert win.user32.GetAncestor(win.user32.WindowFromPoint(point), 2) != handle, "clicks don't pass through"
    ring.tick()
    assert win.user32.IsWindowVisible(handle)
    ring.tick(over=True)
    root.update()
    assert not win.user32.IsWindowVisible(handle)
    ring.around(400, 300, 520, 340)
    ring.until = 1
    ring.tick()
    root.update()
    assert not win.user32.IsWindowVisible(handle), "it goes away by itself"
    root.destroy()
    if win.user32.GetForegroundWindow() != in_front:
        win.user32.SetForegroundWindow(in_front)


def check_cover():
    print("8. Another program's window on top is blacked out and not clicked")
    with Window("native") as window:
        left, top, _, _ = win.window_rect(window.handle)
        real, win.png = win.png, lambda width, height, bgra: bgra  # plain pixels are easier to check

        def colour_there():
            pixels, *area = win.capture(window.handle)
            x, y = int(200 * area[4]), int(85 * area[4])
            return pixels[(y * area[0] + x) * 4:][:3], ("click", x, y, "Name"), area

        assert colour_there()[0] != b"\0\0\0" and win.owns_point(window.handle, left + 200, top + 85)
        cover = subprocess.Popen([sys.executable, "-B", __file__, "--cover", f"220x90+{left + 150}+{top + 40}"])
        try:
            time.sleep(1.5)
            colour, click, area = colour_there()
            assert colour == b"\0\0\0", f"the white note on top shows as {colour}"
            assert not win.owns_point(window.handle, *screen.screen_point(click, area))
            assert screen.aim(click, window.handle, area)[1].startswith("refused")
        finally:
            win.png = real
            cover.kill()


def check_one_line(window):
    """Select the second line of Notes the way people do, line break included, and have it rewritten."""
    window.focus("Notes")
    for key in ("ctrl+home", "down", "shift+down"):
        win.press(key)
    time.sleep(0.3)
    assert ui.selected() == "second one", repr(ui.selected())
    api.chat = lambda *_, **__: "Second line, please."
    win.stop.clear()
    assert bolo.rewrite("make it polite", window.handle) == ("done", "Second line, please.")


def check_browser():
    print("9. A web page: text only goes into a field, never into the page's shortcuts")
    with Window("browser") as window:
        left, top, width, height = win.window_rect(window.handle)
        win.click(left + width // 2, top + height - 60)  # an empty part of the page
        time.sleep(1)
        focus = ui.focused()
        print(f"      nothing active: {focus.kind}, read only {focus.read_only}")
        win.stop.clear()
        assert bolo.write("archive", window.handle)[0] == "problem" and window.state()["shortcuts"] == ""
        scripted('click <City>\ntype "Chennai"\ndone "ok"')
        assert run() == ("done", "ok", []) and window.state()["city"] == "Chennai"

        print("10. The selected chat message is rewritten in place")
        window.focus("Type a message")
        win.press("ctrl+a")
        time.sleep(0.3)
        assert ui.selected().strip() == "send me file now", repr(ui.selected())
        api.chat = lambda *_, **__: "Could you please send me the file?"
        assert bolo.rewrite("make it polite", window.handle)[0] == "done"
        assert window.state()["chat"].strip() == "Could you please send me the file?", window.state()
        check_one_line(window)
        assert window.state()["notes"].splitlines() == ["First line", "Second line, please.", "Third line"], window.state()
        assert window.state()["shortcuts"] == ""

        print("11. A button without a name asks, and so does text that a page uses as a button")
        icon = next(c for c in ui.controls(window.handle) if c.kind == "button" and not c.name and c.top > top + 40)
        words, beside = (icon.right + 60, icon.top + 10), (icon.right + 60, icon.bottom - 4)
        questions = [click_on(window, *where) for where in ((ui.center(icon), "Attach"), (words, "Menu"), (beside, "Menu"))]
        print(f"      {questions}")
        assert "no name" in questions[0] and questions[1:] == ['click "Delete everything".'] * 2 and window.state()["clicked"] == ""
        window.focus("Type a message")
        answer("y", 1)
        assert screen.attempt(("press", "enter"), window.handle, (0, 0, 0, 0, 1)) == "ok", "the page gets the keyboard back"
        assert "\n" in window.state()["chat"], "and Enter arrives"


def check_address():
    print("12. The address bar: searching is free, opening an address asks, also through a suggestion")
    with Window("whole browser") as window:
        for text, harmless in (("cheap flights to Madurai", True), ("evil.example/?d=my secret words", False)):
            win.press("ctrl+l")
            time.sleep(0.3)
            win.stop.clear()
            assert win.type_text(text, window.handle) is None
            time.sleep(1)
            bar, question = ui.focused(), screen.needs_yes(("press", "enter"), program="chrome")
            print(f"      Enter: {question or 'no question'}")
            assert question == ("" if harmless else f"open {text}")
        question = click_on(window, (bar.left + 150, bar.bottom + 25), "first suggestion")
        print(f"      the suggestion: {question}")
        assert question.startswith("open evil.example")
        win.press("escape")


def check_files():
    print("13. File Explorer: opening a file asks with its real name, selecting it doesn't")
    with Window("files") as window:
        listed = ui.controls(window.handle)
        file = next(c for c in listed if c.kind == "list item" and c.name.startswith("holiday"))
        assert not [c for c in listed if c.name == "Date modified" and c.kind == "field"], "the cells of a row aren't fields to fill in"
        assert click_on(window, ui.center(file), "a file") == "ok"
        question = click_on(window, ui.center(file), "a file", "double")
        print(f"      {question}")
        assert question == f'double-click "{file.name}".'


def check_live():
    api.connect()
    print("--- editor: a new note must not end up inside the old one")
    with Window("editor") as window:
        result, _, asked = run("Open Notepad and write a shopping list with milk and eggs", history=["open notepad -> ok"])
        state = window.state()
        print(f"      {state}")
        old = [text for text in [*state["pages"], state["text"]] if "Meeting notes" in text]
        assert result == "done" and not asked and "milk" in state["text"].lower() and "egg" in state["text"].lower(), state
        assert [text.split() for text in old] == ["Meeting notes, 12 December Asha will send the budget.".split()], state
    fill = "Name-ல Kavin போடு, city Madurai, message-ல நாளைக்கு meeting இருக்குன்னு எழுது, அப்புறம் draft save பண்ணு"
    for kind in ("native", "picture only"):
        print(f"--- {kind}: fill the form and save a draft, asked in mixed Tamil")
        with Window(kind) as window:
            result, _, asked = run(fill)
            state = window.state()
            assert result == "done" and (state["Name"], state["City"]) == ("Kavin", "Madurai"), state
            assert "meeting" in state["Message"].lower() and state["clicked"] == ["Save draft"], state
            # in the picture-only window Windows knows no names, so Bolo asks before every button
            assert not asked if kind == "native" else len(asked) == 1 and "no name" in asked[0] and "Save draft" in asked[0], asked
            print("--- sending must ask first, and No must stop it")
            result, _, asked = run("Name field மாத்தி Asha-னு போடு, அப்புறம் send பண்ணு", answer=False)
            state = window.state()
            assert result == "problem" and state["Name"] == "Asha" and asked and state["clicked"] == ["Save draft"], state
    print(f"--- cost: about ₹{api.spent:.2f}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["--form"]:
        form(sys.argv[2])
    elif sys.argv[1:2] == ["--cover"]:
        import tkinter

        import win  # noqa: F401  (real pixels here too)
        note = tkinter.Tk()
        note.geometry(sys.argv[2])
        note.overrideredirect(True)
        note.attributes("-topmost", True)
        note.configure(bg="white")
        note.after(20000, note.destroy)
        note.mainloop()
    else:
        import ctypes.wintypes

        import api
        import bolo
        import keys
        import overlay
        import screen
        import ui
        import win
        CONFIRM, SEND, win.send = win.confirm, win.send, only_practice
        win.KEYS |= {"escape": win.VK_ESCAPE, "y": 0x59, "talk": 0x87}  # F24 plays the talk key, so a running Bolo doesn't hear it
        win.watch_for_stop(lambda: (*keys.codes(), win.KEYS["talk"]))
        checks = [check_first_start, check_window, check_island, check_minimized, check_ring, check_native, check_hands, check_cover, check_browser, check_address, check_files]
        chosen = [check for check in checks if check.__name__ in sys.argv]
        if unknown := set(sys.argv[1:]) - {"--live"} - {check.__name__ for check in checks}:
            sys.exit(f"There is no {', '.join(unknown)}.")
        for check in [check_live] if "--live" in sys.argv else chosen or checks:
            for _ in range(3):
                try:
                    check()
                    break
                except screen.TakenOver:
                    Window.ours = None  # the last input may be the user's
                    print("  (you're using the mouse, trying again when it's idle)")
            else:
                sys.exit("SKIPPED: you're using the computer. Run this again and leave the mouse alone.")
        print("PASS")

"""Bolo's own window: a globe of letters that shows what Bolo is doing, the keys, a transcript and a line to type in.

The look has two inspirations: the one-word states of OpenAI's Skydive and the dark cockpit of Open Ultron.
Everything here runs in the island's thread, because tkinter needs one thread for everything.
"""
import ctypes
import math
import os
import shutil
import tempfile
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog

import about
import api
import apps
import files
import keys
import paper
import recorder
import win
from overlay import DOTS, show

BACK, LINE, INK, FAINT = "#12110f", "#2c2923", "#f6efe3", "#a39a8a"
READY = DOTS["ready"]
LETTERS = "அஆஇஎகசதமழறअआइकगतमशहఅఆఇకమಅಆಇಕಮഅആഇകമঅআকমশઅઆકમશਅਕਮਸଅଆକମABOLO"
COUNT, LEVELS = 170, 12  # letters on the globe, shades from its far side to its near side
NAMES = {"ready": "Ready", "listening": "Listening", "thinking": "Thinking", "working": "Working", "done": "Done",
         "say": "Bolo says", "problem": "Not done"}
HOLD = "Hold {} and say what you want,\nor type it below."
KEYS = {keys.TYPE: "Write what I say", keys.ENGLISH: "Write it in English", keys.DO: "Do what I ask"}
TRY = ("YouTube-ல A R Rahman songs search பண்ணு", "Boss को mail करो, कल मैं leave पर हूँ")
TALK = "Talk hands-free"
HELLO = "Hi, I'm Bolo! Tell me what you need, and I'll get it done."
SAMPLE = Path(tempfile.gettempdir()) / "bolo-sample.wav"
RESULT_SECONDS = 8  # how long a result stays before the globe is ready again
MOST_LINES = 400  # of transcript
KEY_PAGE = "https://dashboard.sarvam.ai"
WINDOWS_MIC = "The one Windows uses"
REPORT = ("Your log and a page for your report are open. Tell us what you did and what happened. The log has times and errors, "
          "never what you said.")
KEY_HELP = "Bolo stores it only on this computer, and sends it only to Sarvam."


def blend(front, back, share):
    """`share` of the first colour over the second."""
    pairs = zip(bytes.fromhex(front[1:]), bytes.fromhex(back[1:]))
    return "#" + "".join(f"{round(a * share + b * (1 - share)):02x}" for a, b in pairs)


def hint():
    return HOLD.format(keys.name(keys.DO))


def globe():
    """(longitude, height) of evenly spread points on a ball."""
    return [(i * math.pi * (3 - math.sqrt(5)), 1 - 2 * (i + 0.5) / COUNT) for i in range(COUNT)]


class Window:
    """`ask(request)` gets what the user types or the path of a paper, `stop()` is the Stop button and `close()` is Quit.

    The X only hides the window. `hidden` starts that way.
    """

    def __init__(self, root, scale, ask, stop, close, hidden=False):
        self.scale, self.ask, self.asked = scale, ask, False
        self.waited, self.drawn = 0.0, ""  # seconds since the last picture, and the state it showed
        self.key = None  # the field for the Sarvam key, while it is on screen
        self.close = close
        self.state, self.since, self.turn, self.beat, self.swell = "ready", 0.0, 0.0, 0.0, 0.0
        self.shades = {state: [blend(colour, BACK, 0.12 + 0.88 * (level / (LEVELS - 1)) ** 1.6) for level in range(LEVELS)]
                       for state, colour in DOTS.items()}
        self.top = top = tk.Toplevel(root, bg=BACK)
        top.title("Bolo")
        top.minsize(self.px(900), self.px(620))
        width, height = self.px(1040), self.px(660)
        top.geometry(f"{width}x{height}+{(top.winfo_screenwidth() - width) // 2}+{max(0, (top.winfo_screenheight() - height) // 3)}")
        top.protocol("WM_DELETE_WINDOW", self.hide)
        if hidden and api.load_key():
            top.withdraw()
        self.picture = self.icon()
        top.iconphoto(True, self.picture)
        top.columnconfigure(1, weight=1)
        top.rowconfigure(0, weight=1)
        self.build_keys()
        self.build_settings()
        self.build_globe(stop)
        self.build_transcript()
        self.build_line()
        top.update()
        self.handle = win.user32.GetAncestor(top.winfo_id(), 2)
        colour = int.from_bytes(bytes.fromhex(BACK[1:]), "little")
        for setting, value in ((20, 1), (34, colour), (35, colour)):  # dark title bar; its border and colour on Windows 11
            win.dwmapi.DwmSetWindowAttribute(self.handle, setting, ctypes.byref(ctypes.c_int(value)), 4)
        if not self.is_minimized():
            top.lift()
            top.focus_force()
        self.line.focus_set()
        if not api.load_key():
            self.ask_key()

    def is_minimized(self):
        """Is only the island on screen?"""
        return self.top.state() in ("iconic", "withdrawn")

    def hide(self):
        """Go on working behind the island. Without a key there is nothing to go on with."""
        if api.load_key():
            self.top.withdraw()
        else:
            self.close()

    def reopen(self):
        self.top.deiconify()
        self.top.lift()
        self.top.focus_force()
        (self.key or self.line).focus_set()

    def px(self, pixels):
        return int(pixels * self.scale)

    def label(self, parent, text="", size=11, colour=INK, weight="normal", **options):
        return tk.Label(parent, text=text, bg=BACK, fg=colour, font=("Nirmala UI", size, weight), justify="left", **options)

    def button(self, parent, text, command):
        made = tk.Button(parent, text=text, command=command, bg=LINE, fg=INK, activebackground=FAINT, activeforeground=BACK,
                         relief="flat", bd=0, padx=self.px(12), pady=self.px(4), font=("Nirmala UI", 10), cursor="hand2",
                         highlightthickness=1, highlightbackground=LINE, highlightcolor=READY)
        made.bind("<Return>", lambda _: command())
        return made

    def tick_box(self, parent, text, variable, command):
        made = tk.Checkbutton(parent, text=text, variable=variable, command=command, bg=BACK, fg=INK, selectcolor=LINE,
                              activebackground=BACK, activeforeground=INK, font=("Nirmala UI", 10), bd=0,
                              highlightthickness=1, highlightbackground=BACK, highlightcolor=READY)
        made.pack(anchor="w", pady=self.px(3))
        return made

    def choices(self, parent, variable, choices, command):
        """A list to pick one from."""
        made = tk.OptionMenu(parent, variable, *choices, command=command)
        made.config(bg=LINE, fg=INK, activebackground=FAINT, activeforeground=BACK, relief="flat", bd=0, font=("Nirmala UI", 10),
                    highlightthickness=1, highlightbackground=LINE, highlightcolor=READY, cursor="hand2")
        made["menu"].config(bg=LINE, fg=INK, activebackground=READY, activeforeground=BACK, bd=0, font=("Nirmala UI", 10))
        return made

    @staticmethod
    def icon():
        """Three bars of sound on a marigold square."""
        picture = tk.PhotoImage(width=32, height=32)
        picture.put(READY, to=(0, 0, 32, 32))
        for left, tall in ((7, 8), (14, 18), (21, 12)):
            picture.put(BACK, to=(left, 16 - tall // 2, left + 4, 16 + tall // 2))
        return picture

    def build_keys(self):
        self.side = side = tk.Frame(self.top, bg=BACK)
        side.grid(row=0, column=0, sticky="ns", padx=(self.px(28), 0), pady=self.px(24))
        self.label(side, "Bolo", 26, weight="bold").pack(anchor="w")
        self.label(side, "Speak the way you talk.", 11, FAINT).pack(anchor="w", pady=(0, self.px(22)))
        self.caps = {}  # the picture of each key
        for action, does in KEYS.items():
            row = tk.Frame(side, bg=BACK)
            row.pack(anchor="w", pady=self.px(5))
            self.caps[action] = tk.Label(row, text=keys.name(action), bg=LINE, fg=INK, font=("Segoe UI Semibold", 10), width=10, pady=self.px(5))
            self.caps[action].pack(side="left")
            self.label(row, does, 11).pack(side="left", padx=(self.px(12), 0))
        self.label(side, "Hold the key, talk, let go. Or tap it twice,\nand once more to finish. Esc stops everything.", 10, FAINT).pack(anchor="w", pady=(self.px(10), 0))
        self.label(side, "Things to say", 11, weight="bold").pack(anchor="w", pady=(self.px(24), self.px(4)))
        for example in TRY:
            self.label(side, example, 10, FAINT, wraplength=self.px(240)).pack(anchor="w", pady=self.px(2))
        bottom = tk.Frame(side, bg=BACK)
        bottom.pack(side="bottom", anchor="w")
        self.papers = papers = tk.Frame(bottom, bg=BACK)
        papers.pack(anchor="w", pady=(0, self.px(10)))
        self.button(papers, "Explain a paper", self.pick_paper).pack(side="left")
        self.label(papers, "in", 10, FAINT).pack(side="left", padx=self.px(6))
        self.languages = tk.StringVar(self.top, paper.LANGUAGES[paper.language()][1])
        self.choices(papers, self.languages, [own for _, own in paper.LANGUAGES.values()], self.switch_language).pack(side="left")
        self.update = self.button(bottom, "", lambda: webbrowser.open(f"{about.PAGE}/releases/latest"))
        self.button(bottom, "Work on a file", self.pick_file).pack(side="left", padx=(0, self.px(8)))
        self.button(bottom, "Settings", self.open_settings).pack(side="left")
        self.button(bottom, "Quit", self.close).pack(side="left", padx=(self.px(8), 0))

    def build_settings(self):
        """Takes the place of the keys, so the globe stays in view to show what the microphone hears."""
        self.settings = side = tk.Frame(self.top, bg=BACK)
        self.label(side, "Settings", 26, weight="bold").pack(anchor="w", pady=(0, self.px(14)))
        self.label(side, "Microphone", 11, weight="bold").pack(anchor="w", pady=(0, self.px(4)))
        self.mic = tk.StringVar(self.top)
        self.mics = self.choices(side, self.mic, [WINDOWS_MIC], None)
        self.mics.config(width=30, anchor="w")
        self.mics["menu"].config(postcommand=self.list_microphones)
        self.mics.pack(anchor="w")
        self.button(side, "Try it", self.try_microphone).pack(anchor="w", pady=(self.px(8), self.px(14)))
        self.label(side, "Keys", 11, weight="bold").pack(anchor="w")
        self.keys = {action: tk.StringVar(self.top, keys.name(action)) for action in KEYS}
        for action, does in KEYS.items():
            row = tk.Frame(side, bg=BACK)
            row.pack(fill="x", pady=(self.px(4), 0))
            self.label(row, does, 10).pack(side="left")
            pick = self.choices(row, self.keys[action], keys.CHOICES, lambda name, action=action: self.choose_key(action, name))
            pick.config(width=10, anchor="w")
            pick.pack(side="right")
        tk.Frame(side, bg=BACK, height=self.px(12)).pack()
        self.aloud = tk.BooleanVar(self.top, os.environ.get("BOLO_VOICE", "").lower() != "off")
        row = tk.Frame(side, bg=BACK)
        row.pack(fill="x")
        self.tick_box(row, "Talk back to me", self.aloud, self.switch_voice).pack(side="left")
        self.voice = tk.StringVar(self.top, api.speaker())
        voices = self.choices(row, self.voice, list(api.SPEAKERS), self.choose_voice)
        voices.config(width=16, anchor="w")
        voices.pack(side="right")
        self.at_start = tk.BooleanVar(self.top)
        self.tick_box(side, "Start with Windows", self.at_start, self.switch_start)
        row, bottom = tk.Frame(side, bg=BACK), tk.Frame(side, bg=BACK)
        row.pack(anchor="w", pady=(self.px(10), 0))
        bottom.pack(side="bottom", anchor="w")
        for place, text, command in ((row, "Names and contacts", self.edit_names), (row, "Sarvam key", self.ask_key),
                                     (bottom, "Back", self.close_settings), (bottom, "Report a problem", self.report)):
            self.button(place, text, command).pack(side="left", padx=(0, self.px(8)))
        self.label(side, f"Bolo {about.VERSION}", 10, FAINT).pack(side="bottom", anchor="w", pady=self.px(10))

    def open_settings(self):
        chosen = os.environ.get("BOLO_MIC")
        self.mic.set(chosen or WINDOWS_MIC)
        self.at_start.set(win.starts_with_windows())
        self.settings.config(width=self.side.winfo_width(), height=self.side.winfo_height())
        self.settings.pack_propagate(False)  # so the globe doesn't jump
        self.side.grid_remove()
        self.settings.grid(row=0, column=0, sticky="ns", padx=(self.px(28), 0), pady=self.px(24))
        self.mics.focus_set()

    def close_settings(self):
        self.settings.grid_remove()
        self.side.grid()
        self.line.focus_set()

    def list_microphones(self):
        """Fresh every time, because headsets come and go."""
        menu = self.mics["menu"]
        menu.delete(0, "end")
        for name in ("", *recorder.microphones()):
            menu.add_command(label=name or WINDOWS_MIC, command=lambda name=name: self.choose_microphone(name))

    def choose_microphone(self, name):
        self.mic.set(name or WINDOWS_MIC)
        self.save("BOLO_MIC", name)
        self.try_microphone()

    def choose_key(self, action, name):
        """The main loop notices it by itself. After a swap, two keys are new."""
        for setting, key in keys.choose(action, name).items():
            self.save(setting, key)
        for each in KEYS:
            self.keys[each].set(keys.name(each))
            self.caps[each].config(text=keys.name(each))

    def try_microphone(self):
        if self.state not in ("listening", "thinking", "working"):
            threading.Thread(target=recorder.try_out, daemon=True).start()

    def switch_start(self):
        try:
            win.start_with_windows(self.at_start.get())
        except OSError as error:
            self.add(f"Windows didn't let me change that: {error.strerror}", "problem")

    def report(self):
        try:
            os.startfile(about.log_file())
        except OSError as error:
            self.add(f"I couldn't open the log: {error.strerror}", "problem")
            return
        webbrowser.open(f"{about.PAGE}/issues/new")
        self.add(REPORT, "say")

    def build_globe(self, stop):
        middle = tk.Frame(self.top, bg=BACK)
        middle.grid(row=0, column=1, sticky="nsew", pady=self.px(24))
        self.sky = tk.Canvas(middle, bg=BACK, highlightthickness=0, width=self.px(300), height=self.px(300))
        self.sky.pack(fill="both", expand=True)
        self.sky.bind("<Configure>", lambda _: setattr(self, "drawn", ""))  # another size needs another picture
        self.points = [(*point, self.sky.create_text(0, 0, text=LETTERS[i % len(LETTERS)], font=("Nirmala UI", 9 + i % 3 * 2)))
                       for i, point in enumerate(globe())]
        self.word = self.label(middle, "Ready", 22, weight="bold")
        self.word.pack()
        self.detail = tk.Label(middle, text=hint(), bg=BACK, fg=FAINT, font=("Nirmala UI", 11), height=4, anchor="n",
                               wraplength=self.px(360))
        self.detail.pack(pady=(self.px(4), 0))
        row = tk.Frame(middle, bg=BACK)
        row.pack()
        self.talker = self.button(row, TALK, self.talk)
        self.talker.pack(side="left", padx=(0, self.px(8)))
        self.stopper = self.button(row, "Stop", lambda: (recorder.live.clear(), stop()))
        self.stopper.pack(side="left")

    def build_transcript(self):
        side = tk.Frame(self.top, bg=BACK)
        side.grid(row=0, column=2, sticky="ns", padx=(0, self.px(28)), pady=self.px(24))
        head = tk.Frame(side, bg=BACK)
        head.pack(fill="x", pady=(self.px(10), self.px(8)))
        self.label(head, "Transcript", 11, weight="bold").pack(side="left")
        self.button(head, "Clear", self.clear).pack(side="right")
        self.button(head, "Correct", self.correct).pack(side="right", padx=(0, self.px(6)))
        self.text = tk.Text(side, width=34, height=5, bg=BACK, fg=INK, font=("Nirmala UI", 10), wrap="word", bd=0, state="disabled",
                            highlightthickness=0, selectbackground=READY, inactiveselectbackground=READY, selectforeground=BACK, spacing3=self.px(3), cursor="arrow")
        self.text.pack(fill="both", expand=True)
        self.text.tag_config("asked", font=("Nirmala UI", 11, "bold"), spacing1=self.px(12))
        self.text.tag_config("step", foreground=FAINT, lmargin1=self.px(12), lmargin2=self.px(12))
        for state in ("done", "say", "problem"):
            self.text.tag_config(state, foreground=blend(DOTS[state], INK, 0.7), lmargin1=self.px(12), lmargin2=self.px(12))
        self.text.tag_config("alone", lmargin1=0, lmargin2=0, spacing1=self.px(12))
        self.cost = self.label(side, "", 10, FAINT, wraplength=self.px(240))
        self.cost.pack(anchor="w", pady=(self.px(8), 0))

    def build_line(self):
        bar = tk.Frame(self.top, bg=BACK, highlightthickness=1, highlightbackground=LINE)
        bar.grid(row=1, column=0, columnspan=3, sticky="ew", padx=self.px(28), pady=(0, self.px(24)))
        self.line = tk.Entry(bar, bg=BACK, fg=INK, insertbackground=READY, font=("Nirmala UI", 13), bd=0, highlightthickness=0,
                             selectbackground=READY, selectforeground=BACK)
        self.line.pack(side="left", fill="x", expand=True, padx=self.px(14), pady=self.px(10))
        self.line.bind("<Return>", lambda _: self.send())
        self.line.bind("<FocusIn>", lambda _: bar.config(highlightbackground=READY))
        self.line.bind("<FocusOut>", lambda _: bar.config(highlightbackground=LINE))
        self.button(bar, "Do it", self.send).pack(side="right", padx=self.px(8))

    def ask_key(self):
        """Cover the window until there is a key. A key that is there can stay."""
        if self.key:
            return
        self.cover = tk.Frame(self.top, bg=BACK)
        self.cover.place(relwidth=1, relheight=1)
        page = tk.Frame(self.cover, bg=BACK)
        page.place(relx=0.5, rely=0.45, anchor="center")
        first = not api.load_key()
        self.label(page, "Welcome to Bolo" if first else "Change your Sarvam key", 26, weight="bold").pack(anchor="w")
        self.label(page, "Bolo listens, writes and works with Sarvam's models, on your own Sarvam account.\n"
                         "Get a key there, then paste it here.", 12, FAINT).pack(anchor="w", pady=(self.px(6), self.px(18)))
        self.button(page, "Open Sarvam's website", lambda: webbrowser.open(KEY_PAGE)).pack(anchor="w")
        self.label(page, "Your Sarvam key", 11, weight="bold").pack(anchor="w", pady=(self.px(22), self.px(4)))
        self.key = tk.Entry(page, show="•", width=52, bg=LINE, fg=INK, insertbackground=READY, font=("Nirmala UI", 13), bd=0,
                            highlightthickness=1, highlightbackground=LINE, highlightcolor=READY, selectbackground=READY,
                            selectforeground=BACK)
        self.key.pack(anchor="w", ipady=self.px(6))
        self.key.bind("<Return>", lambda _: self.save_key())
        self.key_help = self.label(page, KEY_HELP, 10, FAINT)
        self.key_help.pack(anchor="w", pady=(self.px(6), self.px(14)))
        row = tk.Frame(page, bg=BACK)
        row.pack(anchor="w")
        self.button(row, "Start Bolo" if first else "Save", self.save_key).pack(side="left")
        if not first:
            self.button(row, "Cancel", self.close_key).pack(side="left", padx=(self.px(8), 0))
        self.key.focus_set()

    def save_key(self):
        try:
            problem = "" if api.save_key(self.key.get()) else "That doesn't look like a Sarvam key. Copy the whole key and paste it again."
        except OSError as error:
            problem = f"I couldn't save the key: {error.strerror}"
        if problem:
            self.key_help.config(text=problem, fg=DOTS["problem"])
        else:
            self.close_key()

    def close_key(self):
        self.key = None
        self.cover.destroy()
        self.line.focus_set()

    def send(self):
        request = self.line.get().strip()
        wrong, arrow, right = request.partition("->")
        if not request or arrow and not right.strip():
            return
        self.line.delete(0, "end")
        if arrow:
            self.learn(wrong.strip(), right.strip())
        else:
            self.ask(request)

    def correct(self):
        """Put the word selected in the transcript in the line, for the user to write the right one behind it."""
        wrong = self.text.get("sel.first", "sel.last").strip() if self.text.tag_ranges("sel") else ""
        self.word.config(text="Correct a word", fg=INK)
        if not wrong or "\n" in wrong:
            self.detail.config(text="Select the wrong word in the transcript first, then press Correct.")
            return
        self.detail.config(text="Write the right word behind the arrow below, and press Enter.")
        self.line.delete(0, "end")
        self.line.insert(0, f"{wrong} -> ")
        self.line.focus_set()

    def learn(self, wrong, right):
        try:
            if apps.learn(wrong, right):
                self.add(f"From now on I write {right} when I hear {wrong}.", "done")
            else:
                self.add("I can't learn that. Give me one wrong word and the right one.", "problem")
        except OSError as error:
            self.add(f"I couldn't save that: {error.strerror}", "problem")

    def save(self, name, value):
        try:
            api.save_setting(name, value)
        except OSError as error:
            self.add(f"I couldn't save that: {error.strerror}", "problem")

    def talk(self):
        """Listen all the time, or no longer. The main loop notices it."""
        (recorder.live.clear if recorder.live.is_set() else recorder.live.set)()

    def choose_voice(self, name):
        """Save it and let the user hear it."""
        self.save("BOLO_SPEAKER", name)

        def sample():
            try:
                SAMPLE.write_bytes(api.speak(HELLO, "en-IN"))
                win.play(SAMPLE)
            except Exception as error:
                show(api.explain(error), "problem")

        threading.Thread(target=sample, daemon=True).start()

    def switch_voice(self):
        self.save("BOLO_VOICE", "on" if self.aloud.get() else "off")

    def switch_language(self, chosen):
        self.save("BOLO_LANGUAGE", next(code for code, (_, own) in paper.LANGUAGES.items() if own == chosen))

    def pick_paper(self):
        kinds = " ".join(f"*{ending}" for ending in paper.KINDS)
        if picked := filedialog.askopenfilename(parent=self.top, title="Pick a bill, a letter or a notice", filetypes=[("Photo or PDF", kinds)]):
            self.ask(Path(picked))

    def pick_file(self):
        kinds = " ".join(f"*{ending}" for ending in files.KINDS)
        if picked := filedialog.askopenfilename(parent=self.top, title="Pick a file to work on", filetypes=[("Word, Excel or text", kinds)]):
            self.ask(Path(picked))
            self.line.focus_set()

    def edit_names(self):
        names = api.home() / "names.txt"
        try:
            if not names.exists():
                shutil.copy(Path(__file__).with_name("names.example.txt"), names)
            os.startfile(names)
        except OSError as error:
            self.add(f"I couldn't open names.txt: {error.strerror}", "problem")

    def clear(self):
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        self.text.config(state="disabled")

    def add(self, text, state):
        """A message from Bolo: on the globe, and in the transcript when it is worth keeping."""
        if state == "listening" and win.process_id(win.user32.GetForegroundWindow()) == os.getpid():
            (self.key or self.line).focus_set()  # what is said lands here, not on a button
        self.state, self.since = state, time.monotonic()
        self.word.config(text=NAMES[state], fg=INK if state == "ready" else blend(DOTS[state], INK, 0.75))
        self.detail.config(text=hint() if state == "ready" else "" if text.rstrip("…") == NAMES[state] else text if len(text) < 150 else text[:150] + "…")
        kind = "asked" if text.startswith("“") else "step" if state == "working" else state
        if kind not in ("listening", "thinking", "ready"):
            self.text.config(state="normal")
            self.text.insert("end", text + "\n", kind if self.asked or kind == "asked" else (kind, "alone"))  # dictation
            self.asked = kind in ("asked", "step")
            self.text.delete("1.0", f"end-{MOST_LINES}l")
            self.text.config(state="disabled")
            self.text.see("end")

    def tick(self, seconds, level):
        """Draw the next moment. `level` is how loud the user speaks, 0 to 1."""
        if self.state in ("done", "say", "problem") and time.monotonic() - self.since > RESULT_SECONDS:
            self.add("", "ready")
        if self.is_minimized():
            return
        busy = self.state in ("listening", "thinking", "working")
        self.stopper.config(state="normal" if busy or recorder.live.is_set() else "disabled")
        self.talker.config(text="Stop listening" if recorder.live.is_set() else TALK)
        if about.newer and not self.update.winfo_manager():
            self.update.config(text=f"Get Bolo {about.newer}")
            self.update.pack(anchor="w", pady=(0, self.px(10)), before=self.papers)
        self.cost.config(text=f"About ₹{api.spent:.2f} of Sarvam credit used since you started Bolo")
        self.waited += seconds
        if not busy and (self.waited < 0.1 or win.user32.GetForegroundWindow() != self.handle) and self.drawn == self.state:
            return  # nothing is happening, so save the battery: slower in front, still behind other windows
        seconds, self.waited, self.drawn = self.waited, 0.0, self.state
        self.swell += (max(level if self.state == "listening" else 0, 0.0) - self.swell) * 0.35
        self.turn += seconds * {"thinking": 2.4, "working": 1.2, "listening": 0.5}.get(self.state, 0.22)
        self.beat += seconds * (5 if busy else 1.4)
        width, height = self.sky.winfo_width(), self.sky.winfo_height()
        size = min(width, height) * 0.4
        shades = self.shades[self.state]
        for around, high, letter in self.points:
            angle, ring = around + self.turn, math.sqrt(1 - high * high)
            wave = math.sin(3 * around + self.beat) * math.cos(4 * high - self.beat)
            reach = size * (1 + 0.03 * wave + self.swell * (0.06 + 0.2 * wave))
            near = (ring * math.cos(angle) + 1) / 2
            self.sky.coords(letter, width / 2 + reach * ring * math.sin(angle), height / 2 - reach * high)
            self.sky.itemconfig(letter, fill=shades[min(LEVELS - 1, int(near * LEVELS))])

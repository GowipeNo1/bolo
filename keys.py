"""The three keys to talk with. The user can change them in Settings."""
import os

TYPE, ENGLISH, DO = 0xA3, 0x77, 0x78  # what a key does, numbered after the key it is until the user chooses another
SETTINGS = {TYPE: "BOLO_KEY_WRITE", ENGLISH: "BOLO_KEY_ENGLISH", DO: "BOLO_KEY_DO"}
FIRST = {TYPE: "Right Ctrl", ENGLISH: "F8", DO: "F9"}
# Left out: F2 and F5, which Bolo needs to rename and reload; F4, because Alt+F4 closes windows; F11 and F12, which browsers
# need; and Pause, which a keyboard lets go of at once.
CHOICES = {"Right Ctrl": 0xA3, **{f"F{n}": 0x6F + n for n in (1, 3, 6, 7, 8, 9, 10)}, "Insert": 0x2D, "Scroll Lock": 0x91}


def name(action):
    """What is written on the key for this."""
    chosen = os.environ.get(SETTINGS[action])
    return chosen if chosen in CHOICES else FIRST[action]


def code(action):
    """The number Windows has for it."""
    return CHOICES[name(action)]


def codes():
    return [code(action) for action in SETTINGS]


def choose(action, new):
    """{setting: key} to save, so that this key does this. When another action has it, the two swap."""
    other = next((a for a in SETTINGS if a != action and name(a) == new), None)
    return {SETTINGS[action]: new} | ({SETTINGS[other]: name(action)} if other else {})

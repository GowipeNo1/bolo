"""The microphone: records while a talk key is held, or hands-free after two quick taps on it.

Sarvam takes 30 seconds at a time, so hands-free cuts at a pause in the speech and hands over each piece at once.
"""
import ctypes
import tempfile
import time
from concurrent.futures import Future
from pathlib import Path

import overlay
import win
from overlay import show

MIN_SECONDS = 0.4  # shorter is a tap
MAX_SECONDS = 29  # Sarvam's simple speech request allows 30s
SECOND_TAP = 0.4  # how quickly the second tap must follow
LONG_PRESS = 1.5  # from the first tap. A second press beyond it is a normal hold after a slip, and letting go ends it
CUT_AFTER, CUT_AT_ONCE = 15, 28  # seconds: from here on a pause ends a piece, and here it ends without one
PAUSE, LONG_SILENCE, LONGEST = 0.4, 20, 300  # seconds: between words, before hands-free stops by itself, and at most
QUIET = 0.35  # of the loudest so far counts as a pause. On the scale of loudness(), where speech is about 0.5
# With any other key or mouse button, Right Ctrl was a shortcut and not a tap. Left out: Esc, and what Right Ctrl itself reports.
OTHER_KEYS = set(range(1, 0xFF)) - {win.VK_ESCAPE, 0x11, 0xA2, 0xA3}
SOUND = Path(tempfile.gettempdir()) / "bolo-heard.wav"

winmm = ctypes.WinDLL("winmm")
winmm.mciSendStringW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]


def mci(command):
    error = winmm.mciSendStringW(command, None, 0, None)
    if error:
        text = ctypes.create_unicode_buffer(256)
        winmm.mciGetErrorStringW(error, text, 256)
        raise OSError(f"Sound: {text.value}")


def microphone():
    """The name of the microphone Windows records from, or None."""
    number, flags = ctypes.c_uint(0xFFFFFFFF), ctypes.c_uint(0)
    winmm.waveInMessage(ctypes.c_void_p(-1), 0x2015, ctypes.byref(number), ctypes.byref(flags))  # which one is preferred
    about = (ctypes.c_ubyte * 80)()  # WAVEINCAPSW: 8 bytes, then the name in 32 letters
    if number.value == 0xFFFFFFFF or winmm.waveInGetDevCapsW(ctypes.c_size_t(number.value), about, 80):
        return None
    return bytes(about)[8:72].decode("utf-16-le").partition("\0")[0]


def no_sound():
    return (f"I heard no sound from “{microphone() or 'your microphone'}”. If that is the wrong one, choose yours in Windows "
            "Settings, System, Sound, Input. Or is it muted?")


def start(name):
    mci(f"open new type waveaudio alias {name}")
    mci(f"set {name} time format ms bitspersample 16 channels 1 samplespersec 16000 bytespersec 32000 alignment 2")
    mci(f"record {name}")


def finish(name):
    """The recording as WAV bytes. Nothing of it stays on the computer."""
    try:
        mci(f"stop {name}")
        mci(f'save {name} "{SOUND}"')
        return SOUND.read_bytes()
    finally:
        close(name)


def close(name):
    winmm.mciSendStringW(f"close {name}", None, 0, None)  # an error only means it wasn't open
    SOUND.unlink(missing_ok=True)


def loudness(name):
    """How loud the microphone is right now, 0 to 1, on a scale where normal speech is about the middle."""
    answer = ctypes.create_unicode_buffer(32)
    winmm.mciSendStringW(f"status {name} level", answer, 32, None)
    return min(1.0, (abs(int(answer.value or 0)) / 32767) ** 0.5 * 1.5)


def let_go(vk):
    """Wait for it, because typing with the key down would trigger shortcuts."""
    while win.is_held(vk):
        time.sleep(0.01)


def is_shortcut(vk):
    return any(win.is_held(key) for key in OTHER_KEYS if key != vk)


def failed(error):
    """Stands in for the answer to a piece that got lost, so the others survive."""
    answer = Future()
    answer.set_exception(error)
    return answer


def tapped_again(vk):
    end = time.monotonic() + SECOND_TAP
    while time.monotonic() < end and not win.stop.is_set():
        if win.is_held(vk):
            return True
        time.sleep(0.01)
    return False


def record(vk, label, key_name, may_go_on=lambda: True, send=None):
    """A WAV for what was said while the key was held. After two taps, a list with what `send(wav)` returned for each piece.

    None for a single tap, Esc, or when `may_go_on()` forbids it. It is asked before each piece is sent.
    """
    try:
        start("bolo")
        began, shortcut = time.monotonic(), False
        show(label, "listening")
        while win.is_held(vk) and not win.stop.is_set() and time.monotonic() - began < MAX_SECONDS:
            overlay.level = loudness("bolo")
            shortcut = shortcut or is_shortcut(vk)
            time.sleep(0.01)
        seconds = time.monotonic() - began
        if seconds < MIN_SECONDS and send and not shortcut and not win.stop.is_set() and tapped_again(vk):
            pieces = hands_free(vk, label, key_name, may_go_on, send, began)
            let_go(vk)
            return pieces
        if win.is_held(vk) and not win.stop.is_set():
            show(f"I can only listen for {MAX_SECONDS} seconds. Let go, and I'll use what I heard.", "listening")
        wav = finish("bolo")
        let_go(vk)
        if shortcut and seconds < MIN_SECONDS:
            show("Ready.", "ready")
            return None
        if win.stop.is_set() or seconds < MIN_SECONDS:
            show("Cancelled." if win.stop.is_set() else f"Too short. Hold {key_name} while you speak, or tap it twice to talk hands-free.",
                 "problem")
            return None
        return wav
    finally:
        overlay.level = 0.0
        close("bolo")


def hands_free(vk, label, key_name, may_go_on, send, began):
    """Keep recording until the next tap, Esc, a long silence or the limit. The first piece is being recorded since `began`."""
    name, other, pieces = "bolo", "bolo2", []
    piece_began, spoke, released = began, time.monotonic(), None
    loudest, shown = 0.1, -1  # the start value keeps a quiet room from counting as speech
    try:
        while True:
            now, held, overlay.level = time.monotonic(), win.is_held(vk), loudness(name)
            loudest = max(loudest, overlay.level)
            if overlay.level > QUIET * loudest:
                spoke = now
            if win.stop.is_set():
                show("Cancelled.", "problem")
                return None
            if not released and is_shortcut(vk):
                show("Ready.", "ready")
                return None
            if int(now - began) != shown:
                shown = int(now - began)
                overlay.update(f"{label} {shown // 60}:{shown % 60:02}. Tap {key_name} to finish.", "listening")
            slipped = not released and not held and now - began > LONG_PRESS
            released = released or not held
            ends = slipped or released and held or now - began > LONGEST or now - spoke > LONG_SILENCE
            length = now - piece_began
            if ends or length > CUT_AT_ONCE or length > CUT_AFTER and now - spoke > PAUSE:
                if not may_go_on():
                    return None
                lost = []
                try:
                    if not ends:
                        start(other)  # before the old one stops, so no word gets lost
                        piece_began = now
                except OSError as error:
                    lost = [failed(error)]
                try:
                    pieces.append(send(finish(name)))
                except OSError as error:
                    lost = [failed(error)]
                pieces += lost
                if ends or lost:
                    return pieces
                name, other = other, name
            time.sleep(0.01)
    finally:
        close("bolo2")

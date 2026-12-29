"""The microphone: records while a talk key is held, hands-free after two quick taps on it, or all the time with the button.

Sarvam takes 30 seconds at a time, so longer speech is cut at a pause, and each piece is handed over at once.
"""
import ctypes
import os
import tempfile
import threading
import time
from concurrent.futures import Future
from pathlib import Path

import overlay
import win
from overlay import show

MIN_SECONDS = 0.4  # shorter is a tap
MAX_SECONDS = 29  # in one recording. Sarvam's simple speech request allows 30s
SECOND_TAP = 0.4  # how quickly the second tap must follow
LONG_PRESS = 1.5  # from the first tap. A second press beyond it is a normal hold after a slip, and letting go ends it
CUT_AFTER, CUT_AT_ONCE = 15, 28  # seconds: from here on a pause ends a piece, and here it ends without one
PAUSE, LONG_SILENCE, LONGEST = 0.4, 20, 300  # seconds: between words, before hands-free stops by itself, and at most
TRY_SECONDS, HEARD = 4, 0.05  # to try a microphone, and how loud it must be on the scale of loudness()
QUIET = 0.35  # of the loudest so far counts as a pause. On the scale of loudness(), where speech is about 0.5
# With any other key or mouse button, Right Ctrl was a shortcut and not a tap. Left out: Esc, and what Right Ctrl itself reports.
OTHER_KEYS = set(range(1, 0xFF)) - {win.VK_ESCAPE, 0x11, 0xA2, 0xA3}
SOUNDS = Path(tempfile.gettempdir())
THOUGHT, FRESH, WORD = 0.8, 5, 0.15  # seconds, when it listens all the time: the pause that ends a request, how much silence
# to keep before the first word, and the shortest sound that is speech
FORGOTTEN = 180  # seconds without a word before it stops listening all the time

live = threading.Event()  # the button in Bolo's window: listen all the time

told = None  # the missing microphone that the user already knows about

winmm = ctypes.WinDLL("winmm")
winmm.mciSendStringW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]


def mci(command):
    error = winmm.mciSendStringW(command, None, 0, None)
    if error:
        text = ctypes.create_unicode_buffer(256)
        winmm.mciGetErrorStringW(error, text, 256)
        raise OSError(f"Sound: {text.value}")


def name_of(number):
    """What Windows calls a microphone, in at most 31 letters, or None."""
    about = (ctypes.c_ubyte * 80)()  # WAVEINCAPSW: 8 bytes, then the name
    if winmm.waveInGetDevCapsW(ctypes.c_size_t(number), about, 80):
        return None
    return bytes(about)[8:72].decode("utf-16-le").partition("\0")[0]


def microphones():
    """The names of all that are connected. The place in this list is the number that recording needs."""
    return [name_of(number) or "" for number in range(winmm.waveInGetNumDevs())]


def default_microphone():
    number, flags = ctypes.c_uint(0xFFFFFFFF), ctypes.c_uint(0)
    winmm.waveInMessage(ctypes.c_void_p(-1), 0x2015, ctypes.byref(number), ctypes.byref(flags))  # which one Windows prefers
    return None if number.value == 0xFFFFFFFF else name_of(number.value)


def missing():
    """The microphone the user chose, when it isn't connected."""
    chosen = os.environ.get("BOLO_MIC")
    return chosen if chosen and chosen not in microphones() else None


def microphone():
    """The name of the one Bolo listens to, or None."""
    chosen = os.environ.get("BOLO_MIC")
    return chosen if chosen and not missing() else default_microphone()


def no_sound():
    return (f"I heard no sound from “{microphone() or 'your microphone'}”. Is it muted? If it is the wrong one, choose yours in "
            "Bolo's Settings.")


def start(name):
    mci(f"open new type waveaudio alias {name}")
    chosen, connected = os.environ.get("BOLO_MIC"), microphones()
    if chosen in connected:
        mci(f"set {name} input {connected.index(chosen)}")
    mci(f"set {name} time format ms bitspersample 16 channels 1 samplespersec 16000 bytespersec 32000 alignment 2")
    mci(f"record {name}")


def finish(name):
    """The recording as WAV bytes. Nothing of it stays on the computer."""
    sound = SOUNDS / f"{name}-heard.wav"
    try:
        mci(f"stop {name}")
        mci(f'save {name} "{sound}"')
        return sound.read_bytes()
    finally:
        close(name)
        sound.unlink(missing_ok=True)


def close(name):
    winmm.mciSendStringW(f"close {name}", None, 0, None)  # an error only means it wasn't open


def loudness(name):
    """How loud the microphone is right now, 0 to 1, on a scale where normal speech is about the middle."""
    answer = ctypes.create_unicode_buffer(32)
    winmm.mciSendStringW(f"status {name} level", answer, 32, None)
    return min(1.0, (abs(int(answer.value or 0)) / 32767) ** 0.5 * 1.5)


def try_out():
    """Listen for a moment, so the user sees whether the microphone hears them. Nothing is kept or sent."""
    loudest = 0.0
    try:
        start("trying")
        end = time.monotonic() + TRY_SECONDS
        show(f"Say something. I'm listening to “{microphone() or 'your microphone'}”…", "listening")
        while time.monotonic() < end and not win.stop.is_set():
            overlay.level = loudness("trying")
            loudest = max(loudest, overlay.level)
            time.sleep(0.02)
        show("I hear you." if loudest > HEARD else no_sound(), "done" if loudest > HEARD else "problem")
    except OSError as error:
        show(str(error), "problem")
    finally:
        overlay.level = 0.0
        close("trying")


def with_warning(label):
    """The label, and once also that the chosen microphone is gone."""
    global told
    gone, known, told = missing(), told, missing()
    return label if gone in (None, known) else f"{label} “{gone}” isn't connected, so I use “{microphone() or 'another one'}”."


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
    """A WAV for what was said while the key was held. After two taps, or a long hold, a list with what `send(wav)` returned
    for each piece. Without `send` there are no pieces, and it ends at MAX_SECONDS.

    None for a single tap, Esc, or when `may_go_on()` forbids it. It is asked before each piece is sent.
    """
    label = with_warning(label)
    try:
        start("bolo")
        began, shortcut = time.monotonic(), False
        show(label, "listening")
        while win.is_held(vk) and not win.stop.is_set() and time.monotonic() - began < (CUT_AFTER if send else MAX_SECONDS):
            overlay.level = loudness("bolo")
            shortcut = shortcut or is_shortcut(vk)
            time.sleep(0.01)
        seconds = time.monotonic() - began
        tapped = seconds < MIN_SECONDS and send and not shortcut and not win.stop.is_set() and tapped_again(vk)
        if tapped or send and win.is_held(vk) and not win.stop.is_set():
            pieces = hands_free(vk, label, key_name, may_go_on, send, began, tapped)
            if pieces and not tapped and win.is_held(vk):
                show(f"I can only listen for {LONGEST // 60} minutes. Let go, and I'll use what I heard.", "listening")
            let_go(vk)
            if pieces and win.stop.is_set():
                show("Cancelled.", "problem")
                return None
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


def listen_on(send, deaf):
    """Listen while `live` is set, and `send(wav)` each request as soon as the user pauses. The next one is recorded meanwhile.

    Nothing counts while `deaf()`: Bolo is speaking, or the user holds a talk key. Runs in its own thread. Returns why it ended.
    """
    name, other = "bolo-live", "bolo-live2"
    began = last = active = time.monotonic()
    loudest, spoken, spoke, skip = 0.1, 0.0, began, False
    win.escaped.clear()
    try:
        start(name)
        while live.is_set():
            now, level, covered = time.monotonic(), loudness(name), deaf()
            if win.escaped.is_set():
                return "I stopped listening."
            if now - active > FORGOTTEN:
                return "I heard nothing for a while, so I stopped listening."
            loudest = max(0.1, loudest * 0.999, 0 if covered else level)
            if not covered:
                overlay.level = level
                if level > max(HEARD, QUIET * loudest):
                    spoken, spoke, active = spoken + now - last, now, now
            last, said, length = now, spoken >= WORD and not skip, now - began
            if covered and not skip or skip and not covered or said and now - spoke > THOUGHT or length > CUT_AT_ONCE and not covered \
                    or length > FRESH and now - spoke > THOUGHT and not covered:
                start(other)  # before the old one stops, so no word gets lost
                if said:
                    send(finish(name))
                else:
                    close(name)
                name, other, began, spoken, skip = other, name, now, 0.0, covered
            time.sleep(0.01)
        return "I stopped listening."
    except OSError as error:  # such as a microphone that was unplugged
        return str(error)
    finally:
        live.clear()
        overlay.level = 0.0
        close(name)
        close(other)


def hands_free(vk, label, key_name, may_go_on, send, began, tapped=True):
    """Keep recording until the next tap, Esc, a long silence or the limit. The first piece is being recorded since `began`.

    When it wasn't `tapped`, the key is being held, and letting go ends it.
    """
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
            if tapped and not released and is_shortcut(vk):
                show("Ready.", "ready")
                return None
            if int(now - began) != shown:
                shown = int(now - began)
                overlay.update(f"{label} {shown // 60}:{shown % 60:02}. {f'Tap {key_name}' if tapped else 'Let go'} to finish.", "listening")
            slipped = not released and not held and now - began > LONG_PRESS
            released = released or not held
            ends = slipped or released and held or now - began > LONGEST or tapped and now - spoke > LONG_SILENCE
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

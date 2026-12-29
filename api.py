"""Every call to Sarvam goes through here, so one place knows the key, the models and the cost."""
import array
import base64
import errno
import io
import os
import re
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from sarvamai import SarvamAI, TooManyRequestsError
from sarvamai.core.api_error import ApiError

import overlay
import win
from instant import same_letters

PLANNER = "sarvam-105b"
EYES = "glm5.3-flash"  # aims steadily in pixels; qwen38-27b switches between scales at random
SPEAKS = ["bulbul:v4-pro", "bulbul:v4-flash"]  # the first one that works; Sarvam switches Pro on for each account
# What the user can choose in Settings: the voice and its pace. Each one speaks every language. The first is the usual one.
SPEAKERS = {"Shubh, lively": ("shubh_enhi_ads", 1.15), "Ishita, lively": ("ishita_enhi_customer_expressive", 1.15),
            "Ashwin, energetic": ("ashwin_en_sports_energetic", 1.1), "Shubh, calm": ("shubh_en_narration_gentle", 1.0)}
# Rupees before GST, from Sarvam's price list on 25 December 2026. Bulbul v4 Pro isn't on it, so it counts as much as v3.
HEAR_MINUTE, DICTATE_MINUTE, SPEAK_LETTER, READ_PAGE = 0.49, 0.50, 0.003, 0.50
PER_MILLION = {PLANNER: (10, 0.25, 25), EYES: (13.5, 2.5, 45)}  # tokens in, tokens in from the cache, tokens out
VOICES = {"bn-IN", "en-IN", "gu-IN", "hi-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN"}

READ_SECONDS = 120  # the longest to wait for a paper
BUSY_PAUSES = (2, 4, 8)  # seconds to wait when Sarvam says there were too many requests
OFFLINE_PAUSES = (1, 2, 4, 8, 15, 15, 15)  # and when it can't be reached, such as just after the computer woke up
MOST_SPOKEN = 500  # letters of an answer that are said aloud

client = None
spent = 0.0  # rupees since Bolo started
stops = 0  # how often the user stopped Bolo. What was asked before the last time isn't tried again
later = ThreadPoolExecutor(4).submit  # runs a call in the background, so Esc works while Sarvam thinks
pause = win.stop.wait  # sleeps, but not longer than until Esc. True when that came


def home():
    """Where .env and names.txt are: next to the code, or in %APPDATA%\\Bolo for Bolo.exe."""
    if not getattr(sys, "frozen", False):
        return Path(__file__).parent
    folder = Path(os.environ["APPDATA"]) / "Bolo"
    folder.mkdir(exist_ok=True)
    return folder


def read_lines(path, errors="ignore"):
    """The lines of .env or names.txt, also when Notepad or PowerShell saved it as UTF-16."""
    data = path.read_bytes() if path.exists() else b""
    return data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", errors).replace("\0", "").splitlines()


def load_key():
    """The key from .env or the environment, or None. What is in .env wins, so a key saved in the window stays."""
    for line in read_lines(home() / ".env"):
        name, _, value = line.partition("=")
        if (value := value.strip().strip("\"'")) and re.fullmatch(r"\w+", name.strip()):
            os.environ[name.strip()] = value
    return os.environ.get("SARVAM_API_KEY")


def save_key(key):
    """Keep a key the user typed, and use it from now on. False if it can't be one."""
    key = key.strip().strip("\"'")
    if not re.fullmatch(r"[\w-]{16,200}", key, re.ASCII):
        return False
    save_setting("SARVAM_API_KEY", key)
    connect()
    return True


def connect():
    global client
    key = load_key()
    if not key:
        raise SystemExit("There is no Sarvam key yet. Copy .env.example to .env and put your key after SARVAM_API_KEY=")
    client = SarvamAI(api_subscription_key=key, timeout=30)


def save_line(path, line, replaces):
    """Add a line to a file, in place of those that `replaces` picks. Every other line stays as it is."""
    try:
        kept = [old for old in read_lines(path, "strict") if not replaces(old)]
    except UnicodeDecodeError:  # writing it back would lose letters
        raise OSError(errno.EINVAL, f"open {path.name} in Notepad and save it as UTF-8 first") from None
    fresh = path.with_name(".env.new")  # swapped in when complete, so a crash can't lose anything. Git ignores this name
    fresh.write_text("\n".join([*kept, line]) + "\n", encoding="utf-8")
    os.replace(fresh, path)


def save_setting(name, value):
    """Use a setting now, and keep it in .env for the next start."""
    save_line(home() / ".env", f"{name}={value}", lambda line: line.partition("=")[0].strip() == name)
    os.environ[name] = value  # last, so nothing goes on when it couldn't be saved


def charge(rupees):
    global spent
    spent += rupees


def measure(wav):
    """(seconds, loudest sample out of 32767) of a recording."""
    with wave.open(io.BytesIO(wav)) as sound:
        samples = array.array("h", sound.readframes(sound.getnframes()))
        return len(samples) / sound.getframerate(), max(max(samples, default=0), -min(samples, default=0))


def patient(ask):
    """The answer of a request to Sarvam. A busy moment, or a minute without internet, doesn't lose what the user said."""
    busy, offline, before = iter(BUSY_PAUSES), iter(OFFLINE_PAUSES), stops
    while True:
        try:
            return ask()
        except TooManyRequestsError as error:
            problem, seconds = error, next(busy, None)
        except httpx.TransportError as error:
            if isinstance(error, httpx.TimeoutException) and not isinstance(error, httpx.ConnectTimeout):
                raise  # it has the request, and may still be busy with it
            problem, seconds = error, next(offline, None)
            if stops == before:
                overlay.update("I can't reach Sarvam. I kept your request and will keep trying. Esc stops it.", "thinking")
        if seconds is None or stops != before or pause(seconds):
            raise problem


def hear(wav, terms):
    """What was said, word for word, and the language, such as 'ta-IN'."""
    result = patient(lambda: client.speech_to_text.transcribe(
        file=("speech.wav", wav, "audio/wav"), model="saaras:v4", mode="codemix", language_code="unknown",
        keyterms=terms[:50]))
    charge(measure(wav)[0] / 60 * HEAR_MINUTE)
    return same_letters((result.transcript or "").strip()), result.language_code


def dictate(wav, words, english=False):
    """Finished text: punctuated, without "um" and false starts, with the user's own words spelled right."""
    style = {"preset": "clean"} | ({"rules": "Translate the text into English."} if english else {})
    vocabulary = {"vocabulary": [{"word": word} for word in words[:1000]]} if words else {}
    result = patient(lambda: client.dictate.transcribe(
        file=("speech.wav", wav, "audio/wav"), language_code="auto", mode="codemix", style=style, **vocabulary))
    charge(measure(wav)[0] / 60 * DICTATE_MINUTE)
    return result.text.strip()


def chat(model, system, user, **options):
    response = patient(lambda: client.chat.completions_v2(
        model=model, temperature=0, messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        **options))
    if usage := response.usage:
        cached = (usage.prompt_tokens_details and usage.prompt_tokens_details.cached_tokens) or 0
        fresh_price, cached_price, reply_price = PER_MILLION[model]
        charge(((usage.prompt_tokens - cached) * fresh_price + cached * cached_price
                + usage.completion_tokens * reply_price) / 1e6)
    return response.choices[0].message.content or ""


def read_paper(data, ending, kind):
    """(the text on a photo or PDF, how many pages Sarvam couldn't read). The file's own name stays here."""
    job = client.doc_ai.parse(file=[(f"paper{ending}", data, kind)], output_format="md")
    end = time.monotonic() + READ_SECONDS
    while (state := client.doc_ai.get_status(job_id=job.job_id)).status not in ("completed", "partially_completed"):
        if state.status in ("failed", "rejected") or time.monotonic() > end:
            raise OSError("Sarvam couldn't read that paper. Try a sharper photo.")
        time.sleep(1)
    charge((state.usage.pages_processed or 0) * READ_PAGE)
    found = client.doc_ai.get_results(job_id=job.job_id)
    pages = [page for document in found.documents for page in document.pages or []]
    blocks = [block for page in pages for block in sorted(page.blocks or [], key=lambda b: b.reading_order or 0)]
    return same_letters("\n".join(block.text for block in blocks if block.text)), state.usage.pages_failed or 0


def speaker():
    """The name of the voice that the user chose."""
    chosen = os.environ.get("BOLO_SPEAKER")
    return chosen if chosen in SPEAKERS else next(iter(SPEAKERS))


def speak(text, language):
    """The text as a spoken WAV, in the user's language when Sarvam has a voice for it."""
    text = text[:MOST_SPOKEN]
    voice, pace = SPEAKERS[speaker()]
    for model in list(SPEAKS):
        try:
            result = client.text_to_speech.convert(
                text=text, language_code=language if language in VOICES else "en-IN", model=model, speaker=voice,
                pace=pace, output_audio_codec="wav")
            break
        except ApiError as error:
            if model == SPEAKS[-1]:
                raise
            if error.status_code == 422:  # this account doesn't have it
                SPEAKS.remove(model)
    charge(len(text) * SPEAK_LETTER)
    return base64.b64decode(result.audios[0])


def explain(error):
    """A failed request, in words the user can act on."""
    status = getattr(error, "status_code", None)
    if status in (401, 403):
        return "Sarvam didn't accept your key. You can change it with the Sarvam key button in Bolo's window."
    if status == 402:
        return "Your Sarvam credit is used up."
    if status == 429:
        return "Too many requests for the moment. Wait a few seconds and try again."
    if status:
        return f"Sarvam couldn't handle that (error {status}). Try again."
    if isinstance(error, httpx.TimeoutException):
        return "Sarvam took too long to answer. Try again."
    if isinstance(error, httpx.TransportError):
        return "I can't reach Sarvam. Check your internet connection."
    return str(error) if isinstance(error, OSError) else f"Something went wrong: {type(error).__name__}"

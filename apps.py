"""What Bolo can open: apps, sites, searches and ready-filled links. Nothing in here sends anything."""
import difflib
import functools
import math
import os
import re
import time
import unicodedata
import webbrowser
from collections import namedtuple
from datetime import datetime, timedelta
from urllib.parse import quote, urlencode

import comtypes
import comtypes.client

import api
import keys

APPS = {
    "notepad": "notepad.exe", "calculator": "calc.exe", "file explorer": "explorer.exe", "settings": "ms-settings:",
    "paint": "mspaint.exe", "downloads": "shell:Downloads", "documents": "shell:Personal", "desktop": "shell:Desktop",
    "pictures": "shell:My Pictures", "videos": "shell:My Video", "music": "shell:My Music", "recycle bin": "shell:RecycleBinFolder",
}
FILE_PLACES = ("shell:Desktop", "shell:Downloads", "shell:Personal", "shell:My Pictures", "shell:My Music", "shell:My Video")
# Files that only show something. A program or a script must be opened by the user.
FILE_KINDS = set(".pdf .doc .docx .xls .xlsx .csv .ppt .pptx .odt .ods .odp .rtf .txt .md .jpg .jpeg .png .gif .webp .heic .bmp "
                 ".mp3 .m4a .wav .flac .ogg .mp4 .mkv .mov .avi .webm".split())
FILE_SECONDS = 4  # to look for one
DOMAIN = re.compile(r"(?:[a-z0-9-]{1,63}\.)+[a-z]{2,24}", re.I)
BROWSERS = {"brave": "brave.exe", "chrome": "chrome.exe", "edge": "msedge.exe", "firefox": "firefox.exe"}
SITES = {
    "whatsapp": "https://web.whatsapp.com", "gmail": "https://mail.google.com", "youtube": "https://www.youtube.com",
    "calendar": "https://calendar.google.com", "maps": "https://www.google.com/maps", "google": "https://www.google.com",
    "drive": "https://drive.google.com", "docs": "https://docs.google.com/document/", "meet": "https://meet.google.com",
    "amazon": "https://www.amazon.in", "flipkart": "https://www.flipkart.com", "swiggy": "https://www.swiggy.com",
    "zomato": "https://www.zomato.com", "irctc": "https://www.irctc.co.in/nget/train-search",
    "digilocker": "https://www.digilocker.gov.in", "hotstar": "https://www.hotstar.com/in",
    "spotify": "https://open.spotify.com", "github": "https://github.com", "linkedin": "https://www.linkedin.com",
    "instagram": "https://www.instagram.com", "wikipedia": "https://en.wikipedia.org",
}
SEARCH = {
    "web": "https://www.google.com/search?q=", "google": "https://www.google.com/search?q=",
    "youtube": "https://www.youtube.com/results?search_query=", "maps": "https://www.google.com/maps/search/?api=1&query=",
    "amazon": "https://www.amazon.in/s?k=", "flipkart": "https://www.flipkart.com/search?q=",
    "spotify": "https://open.spotify.com/search/", "github": "https://github.com/search?q=",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search=",
}
ALIASES = {
    "google chrome": "chrome", "microsoft edge": "edge", "brave browser": "brave", "mozilla firefox": "firefox",
    "google maps": "maps", "google calendar": "calendar", "google drive": "drive", "google docs": "docs",
    "google meet": "meet", "jiohotstar": "hotstar", "insta": "instagram", "vs code": "visual studio code",
    "vscode": "visual studio code", "explorer": "file explorer", "files": "file explorer",
}
WEB_ONLY = {"maps", "calendar"}  # Windows has other apps with these names
# Left out of the Start menu list, because they run commands, or remove or reset things.
BLOCKED = re.compile(
    r"uninstall|\binstall|setup|prompt|powershell|terminal|\bbash\b|registry|command|console|shell|\breset\b|\bremove\b"
    r"|recovery|\bcmd\b|\bwsl\b|^run$|\bidle\b|^python\b|^node[ .]?js$|\blinux\b|ubuntu|debian|^services$|component services"
    r"|task scheduler|computer management|\bpolicy\b|system configuration|memory diagnostic|disk clean|remote desktop"
    r"|firewall", re.I)
LONGEST_LINK = 2000  # Windows cuts longer ones
FRESH = 60  # seconds before the Start menu is worth reading again for an app that wasn't in it

read_at = math.inf  # when it was read

Person = namedtuple("Person", "name phone email")


def clean(name):
    """The name as the tables spell it: 'the Brave app' -> 'brave'."""
    name = " ".join(re.sub(r"[\"',!?]|\.(?!\w)", " ", name.lower()).split())
    name = re.sub(r"^(the|my) | (app|application|website|folder)$", "", name)
    name = name.removesuffix(".exe")
    return ALIASES.get(name, name)


@functools.cache
def installed():
    """{name: how to start it} for everything in the Start menu. Takes about a second, once."""
    global read_at
    read_at = time.monotonic()
    try:
        folder = comtypes.client.CreateObject("Shell.Application", dynamic=True).NameSpace("shell:AppsFolder")
        items = folder.Items()
        entries = [items.Item(i) for i in range(items.Count)]
        return {entry.Name.lower(): entry.Path for entry in entries if not BLOCKED.search(entry.Name)}
    except (comtypes.COMError, OSError):
        return {}


def find(name):
    """The Start menu entry the user most likely means, or None. An app can be newer than this run of Bolo."""
    if entry := best(name):
        return entry
    if time.monotonic() - read_at < FRESH:
        return None
    installed.cache_clear()
    return best(name)


def best(name):
    names, words = installed(), set(name.split())
    if name in names:
        return names[name]
    fuller = [other for other in names if words and words <= set(other.split())]  # photoshop -> adobe photoshop 2026
    close = difflib.get_close_matches(name, names, 1, 0.85)
    return names.get(min(fuller, key=len) if fuller else close[0] if close else None)


def is_known(name, only_common=False):
    """True for a name that needs no guessing."""
    name = clean(name)
    return name in BROWSERS or name in APPS or name in SITES or (not only_common and name in installed())


CONTACT = re.compile(r"\S+@\S+|[+(]*\d[\d\s()./–—-]{5,}")  # an email address or a phone number


def starter(name, browser="default"):
    """The action that opens something, or None. An installed app wins over its website, unless a browser was named."""
    if name in BROWSERS or name in APPS:
        return "run", BROWSERS.get(name) or APPS[name]
    if name in SITES and (browser != "default" or name in WEB_ONLY or name not in installed()):
        return "url", SITES[name], browser
    if entry := find(name):
        return "run", f"shell:AppsFolder\\{entry}"
    return ("url", f"https://{name}", browser) if is_address(name) else None


def is_address(name):
    """Is this a web address such as bbc.com, and not a program or a file?"""
    return bool(DOMAIN.fullmatch(name)) and not BLOCKED.search(name) and os.path.splitext(name)[1] not in FILE_KINDS


def folder(place):
    """The path of one of the user's folders, which can also be inside OneDrive. "" when there is none."""
    try:
        return comtypes.client.CreateObject("Shell.Application", dynamic=True).NameSpace(place).Self.Path
    except (AttributeError, comtypes.COMError, OSError):
        return ""


def find_file(name):
    """The newest document, picture or song whose name has all these words, or None."""
    wanted = [w for w in re.findall(r"\w+", name.lower()) if w not in {"my", "the", "file", "document", "photo", "picture", "song", "a"}]
    end, found = time.monotonic() + FILE_SECONDS, []
    for place in FILE_PLACES if wanted else ():
        for where, folders, files in os.walk(folder(place)):
            folders[:] = [f for f in folders if not f.startswith((".", "$")) and f not in {"node_modules", "AppData"}]
            for file in files:
                stem, kind = os.path.splitext(file.lower())
                if kind in FILE_KINDS and all(word in stem + kind for word in wanted):
                    path = os.path.join(where, file)
                    try:
                        found.append((os.path.getmtime(path), path))
                    except OSError:
                        pass  # it was deleted meanwhile
            if time.monotonic() > end:
                return max(found)[1] if found else None
    return max(found)[1] if found else None


def corrections():
    """The lines in names.txt such as 'Byju -> Baiju', as {'byju': 'Baiju'}."""
    parts = (line.partition("#")[0].partition("->") for line in api.read_lines(api.home() / "names.txt"))
    return {unicodedata.normalize("NFC", wrong.strip()).lower(): right.strip() for wrong, _, right in parts if wrong.strip() and right.strip()}


def corrected(text):
    """What Sarvam heard, with the words the user corrected before. Only whole words, but 'Byju-க்கு' counts as one."""
    learned = corrections()
    if not learned:
        return text
    letters = {wrong: "A-Za-z0-9_" if wrong.isascii() else r"\w\u0900-\u0dff" for wrong in learned}  # \w misses vowel signs
    either = "|".join(f"(?<![{letters[wrong]}]){re.escape(wrong)}(?![{letters[wrong]}])" for wrong in sorted(learned, key=len, reverse=True))
    return re.sub(either, lambda found: learned[found[0].lower()], text, flags=re.I)


def learn(wrong, right):
    """Keep a correction in names.txt. False if it can't be one."""
    wrong, right = (" ".join(unicodedata.normalize("NFC", word).split(" ")).strip() for word in (wrong, right))
    for word in (wrong, right):
        if len(word) > 64 or not any(map(str.isalnum, word)) or re.search(r"[#=@\r\n\t]|->", word) or CONTACT.search(word):
            return False
    if wrong == right:
        return False
    api.save_line(api.home() / "names.txt", f"{wrong} -> {right}",
                  lambda line: "->" in line and line.partition("->")[0].strip().lower() == wrong.lower())
    return True


def people():
    """names.txt, the user's own list. 'Amma = 98765 43210, amma@example.com'; a line with only a name teaches spelling."""
    found = {}
    for line in api.read_lines(api.home() / "names.txt"):
        wrong, learned, right = line.partition("#")[0].partition("->")
        name, given, details = (right if learned else wrong).partition("=")
        details = details if given else name  # "Amma 98765 43210" works too
        # Names go to Sarvam to be spelled right. A number or an address must never go with them.
        name = " ".join(re.sub(rf"{CONTACT.pattern}|[:,]", " ", name).split())[:64]
        email = re.search(r"[^\s,=]+@[^\s,=]+", details)
        phone = re.sub(r"\D", "", details.replace(email[0], "") if email else details).lstrip("0")
        if name and not (learned and name.lower() in found):
            phone = "91" + phone if len(phone) == 10 else phone  # an Indian number without its country code
            found[name.lower()] = Person(name, phone if 8 <= len(phone) <= 15 else "", email[0] if email else "")
    return found


def person(name):
    return people().get(" ".join(name.lower().split()), Person(name, "", ""))


def whatsapp_link(name, text):
    """Opens the chat with the message filled in. Without a number, WhatsApp lets the user pick the chat."""
    return f"https://wa.me/{person(name).phone}?text={quote(text)}"


def email_link(name, subject, text):
    return "https://mail.google.com/mail/?" + urlencode(
        {"view": "cm", "fs": 1, "to": person(name).email, "su": subject, "body": text}, quote_via=quote)


def event_link(title, start, minutes):
    begin = datetime.strptime(start, "%Y-%m-%d %H:%M")
    end = begin + timedelta(minutes=int(minutes))
    return "https://calendar.google.com/calendar/render?" + urlencode(
        {"action": "TEMPLATE", "text": title, "dates": f"{begin:%Y%m%dT%H%M%S}/{end:%Y%m%dT%H%M%S}"}, quote_via=quote)


def directions_link(place):
    return "https://www.google.com/maps/dir/?api=1&destination=" + quote(place)


LINKS = {  # verb: the site it belongs to, how to build its link, what the user does next
    "whatsapp": ("whatsapp", whatsapp_link, "Check the message, then press send yourself."),
    "email": ("gmail", email_link, "Check the email, then press send yourself."),
    "event": ("calendar", event_link, "Check the event, then press save yourself."),
    "directions": ("maps", directions_link, "Here is the way."),
}


def look_up(name, browser):
    return ("url", SEARCH["web"] + quote(name, safe=""), browser,
            f"I couldn't find {name} on this computer, so I looked it up on the web.")


def resolve(commands):
    """Turn commands into actions, so 'open brave' + 'search x' becomes one Brave search. Repeats are dropped."""
    actions, browser, page, waiting = [], "default", None, False

    def flush():
        if waiting:
            actions.append((starter(page, browser) or look_up(page, browser)) if page else ("run", BROWSERS[browser]))

    for verb, *values in commands:
        name = clean(values[0]) if verb == "open" else None
        if verb in LINKS:
            site, link, note = LINKS[verb]
            if page not in (None, site):
                flush()
            actions.append(("url", link(*values), browser, note))
            page, waiting = None, False
        elif verb == "search" and (page is None or page in SEARCH):
            actions.append(("url", SEARCH[page or "web"] + quote(values[0], safe=""), browser))
            page, waiting = None, False
        elif name in BROWSERS:
            flush()
            browser, page, waiting = name, None, True
        elif verb == "search" and page not in SITES:  # an unknown site: search the web for both
            actions.append(("url", SEARCH["web"] + quote(f"{page} {values[0]}", safe=""), browser))
            page, waiting = None, False
        elif name in SITES or name and not BLOCKED.search(name) and not starter(name):
            if page:
                flush()
            page, waiting = name, True
        else:
            flush()
            page, waiting = None, False
            if verb == "open":
                actions.append(starter(name) or ("say", f"I don't open {values[0]}, because it can change your computer."))
            else:  # a site without a search link needs someone to look at the page
                actions.append(("look",) if verb == "search" else (verb, *values))
    flush()
    return list(dict.fromkeys(actions))


def start(target):
    try:
        os.startfile(target)
    except OSError as error:
        raise OSError("I couldn't open that. Is it installed?") from error


def open_url(url, browser="default"):
    """Open a link. Returns None, or something the user should know."""
    if len(url) > LONGEST_LINK:
        raise OSError(f"That message is too long for a link. Open the app and dictate it with {keys.name(keys.TYPE)} instead.")
    if browser in BROWSERS:
        try:
            os.startfile(BROWSERS[browser], arguments=url)
            return None
        except OSError:
            webbrowser.open(url)
            return f"{browser.title()} isn't installed, so I used your default browser."
    webbrowser.open(url)
    return None

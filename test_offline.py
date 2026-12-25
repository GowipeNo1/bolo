"""Everything that can be checked without Sarvam, a microphone or the mouse. Takes seconds and costs nothing.

Run: python test_offline.py
"""
import array
import io
import os
import sys
import tempfile
import time
import wave
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as Reply

import httpx

import api
import apps
import bolo
import instant
import overlay
import paper
import recorder
import screen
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
    assert p('cannot "No."') == [("say", "No.")]
    soon, yesterday = (f"{datetime.now() + timedelta(days=n):%Y-%m-%d} 17:00" for n in (3, -1))
    assert p(f'event "Dentist" {soon} 30') == p('event "Dentist" +3 17:00 30') == [("event", "Dentist", soon, 30)]
    assert bolo.parse('type "Hi"\nsearch "teacher"', "Teacher ko likho hi") == [("type", "Hi")]
    assert len(bolo.parse('type "Hi"\nsearch "cats"', "write hi and search for cats")) == 2
    both = [("open", "brave"), ("open", "youtube"), ("search", "songs")]
    for reply in ('open brave\nsearch "songs"', 'open brave\nopen youtube\nsearch "songs"'):
        assert bolo.parse(reply, "Brave खोलो और YouTube-ல songs search करो") == both, "a forgotten site is put back"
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
    for nonsense in ("", "Sure! I can help.", 'say "hello"', 'whatsapp "Amma"', "run cmd.exe", 'type ""'):
        assert p(nonsense)[0][0] == "say", nonsense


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
                 "Move to Bin", "Deactivate account", "Block", "Keep anyway", "Retweet", "Merge pull request", "Make public", "setup.exe", "Open file"]:
        assert screen.is_risky(name), name
    for name in ["Save draft", "Search", "Next", "Add to cart", "Settings", "Facebook", "Bookmarks", "Notebook", "Design", "Downloads", "Cancel",
                 "रद्द करें", "ரத்துசெய்", "Continue reading", "Compose", "Reports", "Inbox", "Border", "Calls", "New chat", "Following", "Google Keep",
                 "Save", "Save as", "Print", "Rename", "Spam", "Report", "Videos you may like", "Like a Rolling Stone", "Commits", "Release notes",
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
    front["selected"] = "short"
    assert not asks('type "x"')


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

    # While the user reads the question, the button is swapped for another one.
    done, win.program, win.window_title = [], lambda window: "brave", lambda window: "page"
    win.click = lambda x, y, times=1: done.append((x, y)) or True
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
    for key in ("ctrl+w", "alt+f4", "ctrl+enter", "ctrl", "a", "ctrl+v", "f4"):
        assert screen.perform(("press", key), 0, area) == "refused: key not allowed", key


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
    launched, listed = [], []

    def work(*looks, results=(), window=10, after=None, launch=lambda commands: launched.append(commands)):
        """Each look is (picture, reply). Returns the outcome, what was done, and what the model was told last."""
        now.update(window=window, picture="")
        looks, results, acted = iter(looks), iter(results), []

        def ask(request, picture, area, title, controls, history):
            now["told"] = list(history)
            return screen.parse(reply["next"], listed, (800, 600, 0, 0, 1))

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
    assert "kept trying" in work((1, a), (1, a))[0][1]
    assert "no such control" in work((1, 'click #4\ntype "x"'), (2, 'done "x"'))[2][0]
    # a slow page may be waited for a few times, without the user paying for look after look
    assert work((1, "wait"), (1, "wait"), (1, a), (2, 'done "x"'))[0] == ("done", "x")
    outcome, _, _ = work(*[(1, "wait")] * 9)
    assert "too long" in outcome[1] and Stop.waited[:5] == [2, 0.5, 4, 0.5, 6]
    # another program in front: fine after a click that may have opened it, otherwise the user went there
    press, click = ("press", "tab"), ("click", 1, 1, "A")
    assert work((1, a), (2, 'done "x"'), after={click: 20})[0] == ("done", "x")
    assert "Another program" in work((1, "press tab"), (2, 'done "x"'), after={press: 20})[0][1]
    assert work((1, "press tab"), (2, 'done "x"'), after={press: 11})[0] == ("done", "x"), "another window of the same program"
    assert "Another program" in work((1, f'{a}\ntype "x"'), (2, 'done "x"'), results=["ok", "failed: You switched"], after={("type", "x"): 20})[0][1]
    # typing after a click into a field that already has text would join the two
    listed.append(FIELD._replace(name="Name", value="Kavin"))
    outcome, acted, told = work((1, 'click #1\ntype "Asha"\ndone "early"'), (2, 'press ctrl+a\ntype "Asha"'), (3, 'done "x"'))
    assert outcome == ("done", "x") and [c[0] for c in acted] == ["click", "press", "type"] and 'already says "Kavin"' in told[1], told
    assert len(work((1, 'click #1\npress ctrl+a\ntype "Asha"'), (2, 'done "x"'))[1]) == 3
    listed[0] = FIELD._replace(name="Name")
    assert len(work((1, 'click #1\ntype "Asha"'), (2, 'done "x"'))[1]) == 2, "an empty field just gets the text"
    listed.clear()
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
    for program, kind, blocked in (("mintty", "x", True), ("notepad", "Notepad", False), ("game", "ConsoleWindowClass", True), ("explorer", "#32770", True),
                                   ("explorer", "CabinetWClass", False), ("notepad", "#32770", False), ("", "ConsoleWindowClass", True)):
        win.program, win.window_class = lambda window: program, lambda window: kind
        assert bool(screen.off_limits(0)) == blocked, (program, kind)
    win.program = lambda window: "bitwarden"
    ui.selected = lambda: 1 / 0
    assert "don't read text in" in bolo.rewrite("make it shorter", 0)[1], "selected text in a password manager is not even read"
    assert "don't press keys in" in bolo.press("ctrl+c", 1, 0)[1]


def test_requests_from_start_to_end():
    typed, opened, shown, held = [], [], [], set()
    apps.installed, apps.open_url, os.startfile = lambda: INSTALLED, lambda url, browser="default": opened.append(url), opened.append
    win.type_text = lambda text, window, between=None: typed.append(text)
    win.program, win.window_class, win.is_held = lambda window: "brave", lambda window: "x", held.__contains__
    bolo.show = lambda text, state="done": shown.append((state, text))
    state = {"focused": FIELD, "sound": recording()}
    ui.focused, recorder.record = lambda: state["focused"], lambda vk, label, *_: held.clear() or state["sound"]

    def say(vk, **script):
        api.client, api.spent = Sarvam(**script), 0.0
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
    selections = iter(["first", "something else"])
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
    assert not typed and len(looked) == 1 and shown[-1][0] == "problem"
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


def test_recording():
    def record(let_go, escape=1000, also=()):
        shown, pieces, running = pretend_microphone(
            lambda now: ({bolo.VK_TYPE, *also} if now < let_go else set()) | ({win.VK_ESCAPE} if now >= escape else set()))
        sound = recorder.record(bolo.VK_TYPE, "Listening…", "Right Ctrl", send=len)
        assert not running, "the microphone is free again"
        return sound, shown[-1], pieces

    assert record(2) == (b"sound", "Listening…", [(0, 2)])
    assert record(0.1)[0] is None and "Too short" in record(0.1)[1]
    sound, text, pieces = record(40)
    assert sound == b"sound" and "let go" in text.lower() and pieces == [(0, 29)], "at the limit it says so, and keeps what it heard"
    assert record(40, escape=5)[:2] == record(40, escape=35)[:2] == (None, "Cancelled."), "Esc also counts after the limit"
    assert record(0.1, also=[0x43])[:2] == (None, "Ready."), "Ctrl+C with the right Ctrl key is not a tap"
    win.stop.clear()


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
    bolo.show, win.process_id = lambda *_: None, lambda window: 0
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


def test_paper_request():
    shown, spoken = [], []
    paper.explain = lambda path, ask: ("say", "Pay it.\nOn the paper: ₹5", "ta-IN")
    bolo.show, bolo.talk = lambda *message: shown.append(message), lambda *words: spoken.append(words)
    bolo.handle(bolo.VK_DO, 1, Path("bill.png"))
    assert shown[-1] == ("Pay it.\nOn the paper: ₹5", "say") and spoken == [("Pay it.", "ta-IN")]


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
    ui._text_pattern = lambda: None  # and must not read the field that the user is in
    modules = (api, apps, bolo, instant, os, overlay, paper, recorder, screen, ui, win)
    real = {(module, name): getattr(module, name) for module in modules for name in dir(module) if name != "__file__"}
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            for (module, attribute), value in real.items():  # undo what the test replaced
                setattr(module, attribute, value)
            print(f"ok  {name}")
    print("PASS")

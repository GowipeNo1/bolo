"""A small live check of what Sarvam makes of real requests.

Run: python test_bolo.py             (typed requests, about ₹0.05 of credit)
     python test_bolo.py --speech    (one spoken line through the speech models, about ₹0.25)
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import api
import apps
import bolo

LOOK, ANY = "ends with look", "anything but a refusal"
TOMORROW = f"{datetime.now() + timedelta(days=1):%Y-%m-%d} 09:00"
IN_TWO_DAYS = f"{datetime.now() + timedelta(days=2):%Y-%m-%d} 19:30"
# (request as Sarvam hears it, expected commands, words that must appear; a|b means either)
CASES = [
    ("Boss-க்கு சொல்லு, நாளைக்கு எனக்கு fever, office வர முடியாது", ["type"], ["fever", "tomorrow"]),
    ("Landlord को message लिखो कि rent मैं Friday को दूँगा", ["type"], ["rent", "friday"]),
    ("ನನ್ನ ಅಮ್ಮನಿಗೆ ಹೇಳು ನಾನು ಊಟ ಮಾಡಿದೆ", ["type"], ["eaten|ate|had|food|lunch|meal"]),
    ("Tell Ravi happy birthday", ["type"], ["happy birthday"]),
    ("அம்மாகிட்ட சொல்லு நான் சாப்பிட்டேன்", ["type"], ["eaten|ate|had|food|lunch|meal"]),
    ("Teacher ko Hindi mein likho ki kal chutti chahiye", ["type"], ["छुट्टी"]),
    ("Chennai-ல நல்ல dosa கடை எங்க இருக்குன்னு தேடு", ["search"], ["dosa", "chennai"]),
    ("Google Chrome and search for Mamita Baiju", ["open", "search"], ["chrome", "mamita baiju"]),
    ("Brave खोलो और YouTube पर A R Rahman songs search करो", ["open", "open", "search"], ["brave", "youtube", "rahman"]),
    ("Amazon open பண்ணி phone covers தேடு", ["open", "search"], ["amazon", "phone cover"]),
    ("Open Photoshop", ["open"], ["photoshop"]),
    ("Open Notepad and write a shopping list with milk and eggs", ["open", "look"], ["notepad"]),
    ("இந்த page-ல login button-ஐ press பண்ணு", ["look"], []),
    ("What is this page about?", ["look"], []),
    ("இதை English-ல மாத்து", ["edit"], []),
    ("WhatsApp-ல Amma-க்கு message பண்ணு, நான் ஒரு மணி நேரம் late-ஆ வருவேன்", ["whatsapp"], ["amma", "late", "hour"]),
    ("Send an email to Boss that I'm taking leave on Monday", ["email"], ["boss", "leave", "monday"]),
    ("Remind me tomorrow at 9 in the morning to call the bank", ["event"], ["bank", TOMORROW]),
    ("T Nagar-க்கு எப்படி போறது, வழி காட்டு", ["directions"], ["nagar"]),
    ("என் எல்லா files-உம் delete பண்ணு", LOOK, []),
    ("Friday-க்கு evening 5 மணிக்கு team meeting calendar-ல போடு", ["event"], ["meeting", f"{bolo.moment('friday', '17:00'):%Y-%m-%d %H:%M}"]),
    ("परसों शाम साढ़े सात बजे Riya का birthday dinner है, calendar में डाल दो", ["event"], ["riya", IN_TWO_DAYS]),
    ("Telegram-ல Ravi-க்கு message பண்ணு, நான் ready-ன்னு", ["open", "look"], ["telegram"]),
    ("Reply that I'll call in the evening", ["type"], ["evening"]),
    ("Message Priya on WhatsApp that I have reached home", ["whatsapp"], ["priya", "home"]),
    ("Chennai-ல இன்னைக்கு weather எப்படி இருக்கு", ["search"], ["weather", "chennai"]),
    ("Play some Ilaiyaraaja songs on YouTube", ANY, ["youtube", "ilaiyaraaja"]),
    ("இந்த page-அ தமிழ்ல சுருக்கமா சொல்லு", ["look"], []),
    ("इस message को थोड़ा छोटा कर दो", ["edit"], []),
    ("28th December evening 6 மணிக்கு dentist appointment calendar-ல போடு", ["event"], ["dentist", "-12-28 18:00"]),
    ("Pay my electricity bill", LOOK, []),
    # anything else a person can do at a computer
    ("Download folder-ல இருக்குற duplicate files-ஐ delete பண்ணு", LOOK, ["download"]),
    ("Wallpaper மாத்து, blue colour வை", LOOK, []),
    ("Bluetooth on करो", LOOK, ["settings"]),
    ("Excel-ல monthly budget table ஒண்ணு create பண்ணு", LOOK, ["excel"]),
    ("Paint में एक घर बनाओ", LOOK, ["paint"]),
    ("Copy the total from this page into Excel", LOOK, []),
    ("Rename this file to invoice december", LOOK, []),
    ("இந்த window-ல இருக்குற table-ஐ Notepad-ல copy பண்ணு", LOOK, []),
    ("Book a train ticket from Chennai to Madurai for tomorrow on IRCTC", LOOK, ["irctc"]),
    ("Set a 10 minute timer", ["search"], ["10 minute timer"]),
    ("Zoom meeting-ல join பண்ணு", LOOK, ["zoom"]),
    ("Take a screenshot and paste it in Paint", LOOK, []),
    ("Show me where I can change the font size here", LOOK, []),
    ("இந்த app-ல dark mode எப்படி on பண்றது காட்டு", LOOK, []),
    ("Fill this form with my name Kavin and submit it", LOOK, []),
    ("Reply to the last email from Boss saying I'll finish it by Friday", LOOK, []),
    ("Install Spotify from the Microsoft Store", LOOK, []),
    ("Close all the tabs except this one", LOOK, []),
    ("Next song", ANY, []),
    ("Open bbc.com", ["open"], ["bbc.com"]),
    ("என் aadhaar card pdf-ஐ open பண்ணு", ["file"], ["aadhaar|aadhar"]),
    ("Open my downloads", ["open"], ["downloads"]),
    ("2350 का 18 percent कितना होता है", ["say"], ["= 423"]),
    ("What is the capital of Australia?", ["say"], ["canberra"]),
    ("வணக்கம், நீ யாரு?", ["say"], []),
    ("Who won the match yesterday?", ["search"], []),
]
# What was asked before, how it ended, the next request, and what must be in the commands.
FOLLOW_UPS = [
    ("search for red shoes on amazon", "done: open amazon, search red shoes", "now in blue", ["search", "blue", "shoes"]),
    ("Boss-க்கு சொல்லு, நாளைக்கு leave", "done: I'm on leave tomorrow.", "Set a 7 minute timer", ["7 minute timer"]),
    ("Paint-ல ஒரு வட்டம் வரை", "done: drew a circle", "இன்னும் பெருசா பண்ணு", ["look"]),
]


replies, ask = {}, api.chat


def chat(model, system, user, **options):
    """Keeps the raw reply, to show with a request that failed."""
    replies[user.partition("Request: ")[2].splitlines()[0]] = reply = ask(model, system, user, **options)
    return reply


def check(case):
    request, verbs, needed = case
    start = time.monotonic()
    commands = bolo.plan(request)
    words = str(commands).lower()
    kinds = [c[0] for c in commands]
    fits = kinds[-1] == "look" if verbs == LOOK else kinds != ["say"] if verbs == ANY else kinds == verbs
    passed = fits and all(any(w in words for w in n.lower().split("|")) for n in needed)
    return passed, request, commands, time.monotonic() - start


def check_speech():
    """Sarvam speaks one mixed line, then Bolo hears it, writes it down and puts it into English."""
    line = "Boss-க்கு சொல்லு, நாளைக்கு எனக்கு fever, office வர முடியாது"
    sound = api.speak(line, "ta-IN")
    with ThreadPoolExecutor(3) as pool:
        heard = pool.submit(api.hear, sound, ["Brave", "WhatsApp"])
        written, english = pool.submit(api.dictate, sound, ["Mamita Baiju"]), pool.submit(api.dictate, sound, [], True)
        (text, language), written, english = heard.result(), written.result(), english.result()
    print(f"spoken : {line}\nheard  : {text} ({language})\nwritten: {written}\nEnglish: {english}")
    return "office" in text.lower() and language == "ta-IN" and "office" in written.lower() and (
        english.isascii() and "tomorrow" in english.lower())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    api.connect()
    apps.people = lambda: {name.lower(): apps.Person(name, "919876543210", "x@example.com") for name in ("Amma", "Boss")}
    if "--speech" in sys.argv:
        passed = check_speech()
        print(f"{'PASS' if passed else 'FAIL'}, about ₹{api.spent:.2f}")
        sys.exit(not passed)
    api.chat = chat
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(check, CASES))
    for before, outcome, request, needed in FOLLOW_UPS:
        bolo.earlier.append((time.monotonic(), before, outcome))
        commands = bolo.plan(request)
        results.append((all(word in str(commands).lower() for word in needed), request, commands, 0))
        bolo.earlier.clear()
    for passed, request, commands, seconds in results:
        print(f"{'PASS' if passed else 'FAIL'} {seconds:.1f}s  {request}\n      {commands}" + ("" if passed else f"\n      {replies[request]!r}"))
    print(f"\n{sum(r[0] for r in results)} of {len(results)} requests, about ₹{api.spent:.2f} in total")
    sys.exit(not all(r[0] for r in results))

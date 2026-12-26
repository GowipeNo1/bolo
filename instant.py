"""Requests Bolo understands on its own: no model call, no tokens, no waiting.

Freefall (MIT, https://github.com/walidboulanouar/freefall) does this for English. Here it works across Indian
languages: drop the small words and the "open" word, and if exactly one known name or phrase is left, that is the
command. Anything else goes to the model.
"""
import re
import unicodedata

import apps

BROWSER_PROGRAMS = {"brave", "chrome", "msedge", "firefox", "opera", "vivaldi", "arc", "comet"}


def same_letters(text):
    """Indian scripts can store one letter in two ways. Compare them in one."""
    return unicodedata.normalize("NFC", text)


def pattern(words):
    return re.compile(same_letters(words), re.I)


def words_of(text):
    return re.findall(r"[^\s.,!?।…'\"“”‘’-]+", same_letters(text).lower())


# Grammar only: please, the, "do it", "go", and the endings that mark an object.
SMALL = set(words_of("""
please the a an app bolo hey ok okay now for me can could you just it this that to
பண்ணு பண்ணுங்க பண்ணுங்கள் பண்ணவும் செய் செய்யவும் செய்யுங்க செய்யுங்கள் கொஞ்சம் ப்ளீஸ் ஐ அ யை வை இதை அதை இத அத போ போங்க
करो कर दो करिए कीजिए करें करना करा प्लीज़ प्लीज कृपया ज़रा जरा को इसे इसको उसे यह ये जाओ जाइए
చేయి చెయ్యి చేయండి చెయ్యండి చెయ్ ని ను దయచేసి వెళ్ళు వెళ్లు ಮಾಡು ಮಾಡಿ ಅನ್ನು ದಯವಿಟ್ಟು ಹೋಗು
ചെയ്യൂ ചെയ്യുക ചെയ്യ് ദയവായി പോകൂ করো করুন কর টা দয়া করে যাও કરો કર ને જાઓ ਕਰੋ ਕਰ ਦਿਓ ਨੂੰ ਜਾਓ କର କରନ୍ତୁ କୁ ଯାଅ
"""))
OPEN = set(words_of("""
open launch start go திற திறக்கவும் திறங்க திறங்கள் ஓபன் खोलो खोल खोलिए खोलें खोलना ओपन उघड उघडा తెరువు తెరవండి ఓపెన్
ತೆರೆ ತೆರೆಯಿರಿ ಓಪನ್ തുറക്കൂ തുറക്കുക ഓപ്പൺ খোলো খুলুন খোল ওপেন ખોલો ખોલ ઓપન ਖੋਲ੍ਹੋ ਖੋਲ੍ਹ ਖੋਲੋ ଖୋଲ ଖୋଲନ୍ତୁ
"""))
DOWN = "down கீழே கீழ கீழ் नीचे కిందకి కిందికి ಕೆಳಗೆ താഴേക്ക് নিচে નીચે ਹੇਠਾਂ ତଳକୁ"
UP = "up மேலே மேல மேல் ऊपर वर పైకి ಮೇಲೆ മുകളിലേക്ക് উপরে ઉપર ਉੱਪਰ ଉପରକୁ"
BACK = "back|பின்னாடி|பின்னால்|पीछे|वापस|मागे|వెనక్కి|ಹಿಂದೆ|പിന്നോട്ട്|পিছনে|પાછળ|ਪਿੱਛੇ|ପଛକୁ"
NEW = "new புது புதிய नया नई नवीन కొత్త ಹೊಸ പുതിയ নতুন નવી ਨਵੀਂ ਨਵਾਂ ନୂଆ"

# What is left of the request, in any order -> what to do. "browser" keys mean other things in other apps.
PHRASES = {frozenset(words_of(phrase)): command for phrases, command in (
    ("|".join(f"{word}|scroll {word}" for word in DOWN.split()) + "|scroll|scroll खाली", ("scroll", 5)),  # खाली alone is "empty" in Hindi
    ("|".join(f"{word}|scroll {word}" for word in UP.split()), ("scroll", -5)),
    ("scroll down little|scroll down little bit", ("scroll", 2)),
    ("scroll up little|scroll up little bit", ("scroll", -2)),
    ("page down|scroll page down", ("scroll", 8)),
    ("page up|scroll page up", ("scroll", -8)),
    ("top|scroll top", ("key", "ctrl+home")),
    ("bottom|scroll bottom", ("key", "ctrl+end")),
    ("undo", ("key", "ctrl+z")),
    ("copy", ("key", "ctrl+c")),
    ("paste|paste here", ("key", "ctrl+v")),
    ("select all|select everything", ("key", "ctrl+a")),
    ("volume up|increase volume|turn up volume|volume கூட்டு|volume बढ़ाओ", ("key", "volumeup", 5)),
    ("volume down|reduce volume|decrease volume|lower volume|turn down volume|volume குறை|volume कम", ("key", "volumedown", 5)),
    ("mute|unmute|mute volume|mute sound", ("key", "mute")),
    ("pause|resume|pause video|pause music|pause song|play video", ("key", "playpause")),
    (BACK, ("browser", "alt+left")),
    ("forward", ("browser", "alt+right")),
    ("refresh|reload|refresh page|reload page", ("browser", "ctrl+r")),
    ("|".join(f"{word} tab" for word in NEW.split()), ("browser", "ctrl+t")),
    ("next tab|அடுத்த tab|अगला tab|अगली tab", ("browser", "ctrl+tab")),
    ("previous tab|முந்தைய tab|पिछला tab|पिछली tab", ("browser", "ctrl+shift+tab")),
    ("zoom in", ("browser", "ctrl+plus")),
    ("zoom out", ("browser", "ctrl+minus")),
    ("type again|paste again|மறுபடியும் type|திரும்ப type|दोबारा type|फिर से type", ("again",)),
    ("stop|cancel|never mind|நிறுத்து|வேண்டாம்|रुको|रहने|छोड़ो|थांब|नको|ఆపు|వద్దు|ನಿಲ್ಲಿಸು|ಬೇಡ|വേണ്ട|থামো", ("stop",)),
) for phrase in phrases.split("|")}

# "google photos" may mean that app, so "google" needs at least two words to search for.
ASK = re.compile(
    r"(?:please )?(?:(?:open|launch|go to) (.+?) and )?(?:(?:(?:search|look up)(?: for)?|google for) (.+)|google (\S+ .+))", re.I)
# Words that make a search something other than a plain web search, or that add a second task.
NOT_PLAIN = re.compile(
    r"\b(and|then|this|that|it|my|here|pages?|files?|folders?|e?mails?|chats?|messages?|inbox|documents?|settings|contacts?)\b", re.I)


def essence(text):
    """The words that say what it is about: without the small words and without "open"."""
    return [word for word in words_of(text) if word not in SMALL | OPEN]


def match(text, program=""):
    """The commands for this request, or None when the model should decide. `program` is the app in front."""
    left = essence(text)
    name = " ".join(left)
    if OPEN & set(words_of(text)) and apps.is_known(name) or apps.is_known(name, only_common=True) and name != "google":
        return [("open", name)]
    command = PHRASES.get(frozenset(left)) if len(left) == len(set(left)) else None
    if command == PHRASES[frozenset(["resume"])] and OPEN & set(words_of(text)):
        return None  # "open my resume" is about a file
    if command is None:
        return plain_search(text.strip(" .!?"))
    if command[0] == "browser":
        return [("key", *command[1:])] if program in BROWSER_PROGRAMS else None
    return [command]


def plain_search(text):
    """'open brave and search for x', 'search for x on youtube', 'google x', when all of it is English."""
    found = ASK.fullmatch(text) if text.isascii() else None
    if not found:
        return None
    place, query = found[1], found[2] or found[3]
    if not place and (tail := re.fullmatch(r"(.+) (?:on|in) (.+)", query)):
        if is_searchable(tail[2]):
            query, place = tail.groups()
        elif apps.starter(apps.clean(tail[2])):
            return None  # "search for Ravi in WhatsApp" is not for the web
    if NOT_PLAIN.search(query) or place and not is_searchable(place):
        return None
    return ([("open", apps.clean(place))] if place else []) + [("search", query)]


def is_searchable(place):
    return apps.clean(place) in apps.BROWSERS or apps.clean(place) in apps.SEARCH

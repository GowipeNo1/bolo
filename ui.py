"""Read the real controls in a window (name, kind, position, text) from Windows UI Automation."""
import re
import time
from collections import namedtuple
from ctypes import wintypes

import comtypes
import comtypes.client

comtypes.client.gen_dir = None  # keep generated wrappers in memory, not on disk
comtypes.gen.__path__ = list(comtypes.gen.__path__) or comtypes.__path__  # Bolo.exe has no folder for them; it must have a name
comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as uia  # noqa: E402

KINDS = {
    50000: "button", 50002: "checkbox", 50003: "dropdown", 50004: "field", 50005: "link", 50007: "list item",
    50011: "menu item", 50013: "radio", 50019: "tab", 50024: "tree item", 50030: "document", 50031: "split button",
}
# Not listed for the model, but their names help to tell what a click would hit.
PARTS = {50006: "image", 50020: "text", 50025: "custom", 50026: "group", 50029: "row"}
NO_TEXT = {"button", "checkbox", "link", "list item", "menu item", "radio", "tab", "tree item", "split button"}
NAME, KIND, RECT, PASSWORD, OFFSCREEN, CLASS = 30005, 30003, 30001, 30019, 30022, 30012
HAS_VALUE, VALUE, READ_ONLY = 30043, 30045, 30046
TEXT_PATTERN = 10014
MAX_CONTROLS = 150
MAX_CELLS = 400
MAX_LEVELS = 12  # from the innermost element out to the button it belongs to
LONGEST_LABEL = 40  # letters; anything longer is content, not the name of a button
# Enter in these only searches or goes to an address. "Email address" must not count, and neither must the
# "Address Bar" of File Explorer, because that one also runs commands.
SEARCH_FIELD = re.compile(
    r"\bsearch\b|\burl\b|^find\b|தேட|खोज|शोध|వెతక|శోధ|ಹುಡುಕ|തിരയ|খুঁজ|অনুসন্ধান|શોધ|ਖੋਜ|ଖୋଜ", re.I)

# read_only is True only for text the app says cannot be edited, such as a web page.
Control = namedtuple("Control", "name kind left top right bottom password value read_only", defaults=(False, "", False))
FAILURES = (comtypes.COMError, OSError, ValueError)
_automation = None


def automation():
    global _automation
    if _automation is None:
        _automation = comtypes.client.CreateObject(uia.CUIAutomation8, interface=uia.IUIAutomation2)
        _automation.ConnectionTimeout = _automation.TransactionTimeout = 1500  # a frozen app must not freeze Bolo
    return _automation


def _cache():
    cache = automation().CreateCacheRequest()
    for prop in (NAME, KIND, RECT, PASSWORD, HAS_VALUE, VALUE, READ_ONLY):
        cache.AddProperty(prop)
    return cache


def _control(element):
    box, password = element.CachedBoundingRectangle, bool(element.CachedIsPassword)
    has_value = bool(element.GetCachedPropertyValue(HAS_VALUE))
    value = element.GetCachedPropertyValue(VALUE) if has_value and not password else ""
    return Control(
        " ".join((element.CachedName or "").split()),
        KINDS.get(element.CachedControlType) or PARTS.get(element.CachedControlType, "other"),
        box.left, box.top, box.right, box.bottom, password, " ".join((value or "").split()),
        has_value and bool(element.GetCachedPropertyValue(READ_ONLY)))


def controls(window):
    """Visible controls you can act on. Empty when the app doesn't describe itself; Bolo then uses the picture alone."""
    try:
        auto = automation()
        wanted = auto.CreatePropertyCondition(KIND, 50000)
        for kind in list(KINDS)[1:]:
            wanted = auto.CreateOrCondition(wanted, auto.CreatePropertyCondition(KIND, kind))
        cells = auto.CreatePropertyCondition(CLASS, "UIProperty")  # File Explorer calls every cell of a file's row a field
        shown = auto.CreateAndCondition(auto.CreatePropertyCondition(OFFSCREEN, False), auto.CreateNotCondition(cells))
        found = auto.ElementFromHandle(window).FindAllBuildCache(
            uia.TreeScope_Descendants, auto.CreateAndCondition(wanted, shown), _cache())
        result = [_control(found.GetElement(i)) for i in range(min(found.Length, MAX_CONTROLS))]
        return [c for c in result if c.right > c.left and c.bottom > c.top]
    except FAILURES:
        return []


def cells(window):
    """(address, what it shows) for each filled cell on screen in Excel. A picture only suggests what a number is."""
    try:
        auto = automation()
        filled = auto.CreateNotCondition(auto.CreatePropertyCondition(VALUE, ""))
        shown = auto.CreateAndCondition(auto.CreatePropertyCondition(OFFSCREEN, False), filled)
        found = auto.ElementFromHandle(window).FindAllBuildCache(
            uia.TreeScope_Descendants, auto.CreateAndCondition(auto.CreatePropertyCondition(CLASS, "XLSpreadsheetCell"), shown), _cache())
        listed = [_control(found.GetElement(i)) for i in range(min(found.Length, MAX_CELLS))]
        return [(c.name, c.value) for c in listed]
    except FAILURES:
        return []


def holds(control, x, y):
    return control.left <= x < control.right and control.top <= y < control.bottom


def center(control):
    return (control.left + control.right) // 2, (control.top + control.bottom) // 2


def _label(elements, chain, cache):
    """The words inside a nameless thing, as one more part of the chain. A click beside them still hits that thing."""
    auto = automation()
    words = auto.CreateOrCondition(auto.CreatePropertyCondition(KIND, 50020), auto.CreatePropertyCondition(KIND, 50006))
    for element, control in zip(elements, chain):
        if control.name or control.kind == "document":
            return []
        inside = element.FindAllBuildCache(uia.TreeScope_Descendants, words, cache)
        name = " ".join(" ".join(inside.GetElement(i).CachedName or "" for i in range(min(inside.Length, 20))).split())
        if name:
            return [control._replace(name=name, kind="text")] if len(name) <= LONGEST_LABEL else []
        if control.kind in KINDS.values():
            return []  # a button that is only a picture; the words around it belong to its neighbours
    return []


def under(x, y):
    """What is at this point right now, from the innermost element outwards. Empty when the app doesn't say."""
    found, elements = [], []
    try:
        auto, point, cache = automation(), wintypes.POINT(x, y), _cache()
        auto.ElementFromPoint(point)  # browsers answer the first time from memory, and look it up meanwhile
        time.sleep(0.05)
        element = auto.ElementFromPointBuildCache(point, cache)
        while element and len(found) < MAX_LEVELS and "document" not in [c.kind for c in found]:
            found.append(_control(element))
            elements.append(element)
            element = auto.ControlViewWalker.GetParentElementBuildCache(element, cache)
        found = _label(elements, found, cache) + found
    except FAILURES:
        pass
    return found if any(c.kind != "other" for c in found) else []  # a bare window: the app draws everything itself


def acting(chain):
    """Of what `under` found, the button, link or field that a click would act on, or None."""
    return next((c for c in chain if c.kind in KINDS.values() and c.kind != "document"), None)


def is_still_there(control, chain):
    """False when a click would now hit something else: the page moved, or a list opened on top."""
    if not chain or (control.name, control.kind) in [(c.name, c.kind) for c in chain]:
        return True
    return acting(chain) is None and holds(control, *center(chain[0])) and chain[0].kind != "document"  # its own label


def focused():
    """The control that has the keyboard, or None when the app doesn't say."""
    try:
        return _control(automation().GetFocusedElementBuildCache(_cache()))
    except FAILURES:
        return None


def takes_text(control):
    """False when letters would act as shortcuts instead of being written, as in Gmail with no field active."""
    return control is None or control.kind not in NO_TEXT and not (control.kind == "document" and control.read_only)


def is_search(control):
    return control is not None and control.kind in ("field", "dropdown") and bool(SEARCH_FIELD.search(control.name))


def _text_pattern():
    pattern = automation().GetFocusedElement().GetCurrentPattern(TEXT_PATTERN)
    return pattern.QueryInterface(uia.IUIAutomationTextPattern) if pattern else None


def written():
    """The text in the field that has the keyboard, or "" when the app doesn't say."""
    control = focused()
    if control is None or control.password:
        return ""
    if control.value:
        return control.value
    try:
        pattern = _text_pattern()
        return " ".join(pattern.DocumentRange.GetText(5000).split()) if pattern else ""
    except FAILURES:
        return ""


def select(text):
    """Select these words in the text that has the keyboard. False when they aren't there, or the app doesn't let Bolo."""
    try:
        pattern = _text_pattern()
        found = pattern and (pattern.DocumentRange.FindText(text, False, False) or pattern.DocumentRange.FindText(text, False, True))
        if found:
            found.Select()
        return bool(found)
    except FAILURES:
        return False


def selected(limit=4000):
    """The text that typing would replace, or "" when nothing is selected or the app doesn't say.

    A selected line often ends with its line break. That break is dropped from the selection, so replacing the
    line doesn't join it to the next one.
    """
    try:
        pattern = _text_pattern()
        ranges = pattern.GetSelection() if pattern else None
        if not ranges or not ranges.Length:
            return ""
        chosen = ranges.GetElement(0)
        text = chosen.GetText(limit)
        for _ in range(len(text) - len(text.rstrip("\r\n"))):
            chosen.MoveEndpointByUnit(uia.TextPatternRangeEndpoint_End, uia.TextUnit_Character, -1)
            chosen.Select()
            text = chosen.GetText(limit)
            if not text.endswith(("\r", "\n")):
                break
        return text
    except FAILURES:
        return ""

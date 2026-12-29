"""What this copy of Bolo is: its version, whether there is a newer one, and a log for when something goes wrong.

The log has times, kinds of steps and names of errors. Never what the user said, wrote or saw.
"""
import logging
import re
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

import httpx

import api

VERSION = "1.1.0"
PAGE = "https://github.com/GowipeNo1/bolo"
LATEST = "https://api.github.com/repos/GowipeNo1/bolo/releases/latest"
LOG_BYTES = 300_000  # then the old half makes room

newer = ""  # the version on GitHub, when it is newer than this one
log = logging.getLogger("bolo")
log.setLevel(logging.INFO)
log.propagate = False
log.addHandler(logging.NullHandler())


def log_file():
    return api.home() / "bolo.log"


def open_log():
    try:
        writer = RotatingFileHandler(log_file(), maxBytes=LOG_BYTES, backupCount=1, encoding="utf-8")
    except OSError as error:
        print(f"  (no log: {error.strerror})")
        return
    writer.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S"))
    log.addHandler(writer)


def close_log():
    for writer in log.handlers[1:]:
        log.removeHandler(writer)
        writer.close()


def failed(error):
    """Note what broke and where in the code. The error's own words stay out: they can contain what the user said."""
    places = [f"{Path(step.filename).name}:{step.lineno}" for step in traceback.extract_tb(error.__traceback__)]
    log.info("failed: %s, status %s, at %s", type(error).__name__, getattr(error, "status_code", None), " > ".join(places[-5:]))


def numbers(version):
    return tuple(map(int, re.findall(r"\d+", version)))


def look_for_newer():
    """Ask GitHub once for the latest version. Nothing about the user or this computer goes along, and nothing gets installed."""
    global newer
    try:
        answer = httpx.get(LATEST, timeout=10)
        latest = answer.json().get("tag_name", "") if answer.status_code == 200 else ""
    except (httpx.HTTPError, ValueError):
        return
    if numbers(latest) > numbers(VERSION):
        newer = latest.lstrip("v")

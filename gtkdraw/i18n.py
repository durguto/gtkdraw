"""UI translations. Strings are English; translations live in locale/<lang>.json."""
import json
from pathlib import Path

from gi.repository import GLib


def _pick():
    for name in GLib.get_language_names():
        language = name.split(".")[0].split("@")[0]
        if language == "C" or language.split("_")[0] == "en":
            return {}
        for candidate in (language, language.split("_")[0]):
            path = Path(__file__).resolve().parent / "locale" / f"{candidate}.json"
            if path.is_file():
                try:
                    return json.loads(path.read_text("utf-8"))
                except (OSError, ValueError):
                    return {}
    return {}


_catalog = _pick()


def _(text: str) -> str:
    return _catalog.get(text, text)


def tags() -> list[str]:
    """System languages as BCP 47 tags, e.g. tr-TR, for Excalidraw."""
    found = []
    for name in GLib.get_language_names():
        tag = name.split(".")[0].split("@")[0].replace("_", "-")
        if tag != "C" and tag not in found:
            found.append(tag)
    return found

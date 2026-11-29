"""Search drawing names and text across the drawings folder."""
import json
import os
from dataclasses import dataclass
from pathlib import Path

from .storage import SUFFIX

SKIP_DIRS = {"node_modules", "__pycache__"}


@dataclass
class Hit:
    path: Path
    snippet: str  # empty when the name matched


def fold(text: str) -> str:
    """Case-insensitive key that also folds the Turkish dotted and dotless i."""
    return text.replace("İ", "i").replace("I", "i").replace("ı", "i").casefold()


class Index:
    def __init__(self):
        self._cache = {}

    def _texts(self, path: Path):
        stat = path.stat()
        key = (stat.st_mtime_ns, stat.st_size)
        cached = self._cache.get(path)
        if cached and cached[0] == key:
            return cached[1]
        texts = []
        try:
            scene = json.loads(path.read_text("utf-8"))
            for el in scene.get("elements", []):
                if el.get("isDeleted"):
                    continue
                for field in ("originalText", "text", "name"):
                    value = el.get(field)
                    if isinstance(value, str) and value.strip():
                        texts.append(" ".join(value.split()))
                        break
        except (ValueError, AttributeError, TypeError):
            pass
        self._cache[path] = (key, texts)
        return texts

    def search(self, root: Path, query: str, cancelled=lambda: False, limit=200):
        words = fold(query).split()
        hits = []
        if not words:
            return hits
        for base, dirs, files in os.walk(root):
            if cancelled():
                return []
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)
            for name in sorted(files):
                if not name.endswith(SUFFIX) or name.startswith("."):
                    continue
                path = Path(base, name)
                stem = fold(path.stem)
                try:
                    texts = self._texts(path)
                except OSError:
                    texts = []
                folded = [fold(t) for t in texts]
                if not all(w in stem or any(w in t for t in folded) for w in words):
                    continue
                snippet = ""
                for word in words:
                    if word in stem:
                        continue
                    snippet = next(t for t, f in zip(texts, folded, strict=True) if word in f)
                    break
                hits.append(Hit(path, snippet))
                if len(hits) >= limit:
                    return hits
        hits.sort(key=lambda h: bool(h.snippet))
        return hits

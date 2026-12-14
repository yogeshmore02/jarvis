"""Everything Jarvis keeps on this PC: settings, personal notes, past chats, and the Gemini key."""
import ctypes
import json
import os
import re
import threading
import uuid
from ctypes import wintypes
from datetime import date, datetime, timedelta
from pathlib import Path

CATEGORIES = ("Profession", "About me", "Preferences", "People", "Goals")


def _write(path: Path, data):
    """Replace the file in one step so a crash cannot leave it half written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


def _read(path: Path, default):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, type(default)) else default
    except FileNotFoundError:
        return default
    except ValueError:
        os.replace(path, path.with_suffix(".damaged"))  # keep it, but carry on
        return default


class Settings:
    def __init__(self, path: Path, defaults: dict):
        self.path, self.data = path, {**defaults, **_read(path, {})}

    def __getitem__(self, key):
        return self.data[key]

    def __setitem__(self, key, value):
        self.data[key] = value
        _write(self.path, self.data)


class Profile:
    """Personal notes, one fact each."""

    def __init__(self, path: Path):
        self.path, self.lock = path, threading.Lock()
        self.items = _read(path, [])

    def add(self, text: str, category: str = "About me") -> dict:
        text = " ".join(text.split())[:500]
        if not text:
            raise ValueError("There is nothing to remember.")
        if category not in CATEGORIES:
            category = "About me"
        with self.lock:
            for item in self.items:
                if item["text"].lower() == text.lower():
                    return item
            item = {"id": uuid.uuid4().hex[:8], "category": category, "text": text,
                    "added": date.today().isoformat()}
            self.items.append(item)
            _write(self.path, self.items)
            return item

    def remove(self, item_id: str) -> bool:
        with self.lock:
            kept = [i for i in self.items if i["id"] != item_id]
            changed = len(kept) != len(self.items)
            if changed:
                self.items = kept
                _write(self.path, kept)
            return changed

    def as_text(self) -> str:
        with self.lock:
            return "\n".join(f"- ({i['id']}) {i['category']}: {i['text']}" for i in self.items)[:12000] or "(nothing yet)"


class Chats:
    """One file per day, one line per message."""

    def __init__(self, folder: Path):
        self.folder, self.lock = folder, threading.Lock()

    def add(self, who: str, text: str, model: str):
        if not text.strip():
            return
        now = datetime.now()
        line = json.dumps({"time": now.isoformat(timespec="seconds"), "who": who, "text": text.strip(),
                           "model": model}, ensure_ascii=False)
        with self.lock:
            self.folder.mkdir(parents=True, exist_ok=True)
            with open(self.folder / f"{now:%Y-%m-%d}.jsonl", "a", encoding="utf-8") as file:
                file.write(line + "\n")

    def search(self, query: str = "", days: int = 30, limit: int = 40) -> list:
        """Newest matches first. An empty query returns the latest messages."""
        first = (date.today() - timedelta(days=max(0, min(int(days), 3650)))).isoformat()
        words = [w for w in re.findall(r"\w+", query.lower()) if len(w) > 2]
        found = []
        for path in sorted(self.folder.glob("????-??-??.jsonl"), reverse=True):
            if path.stem < first:
                break
            for line in reversed(path.read_text(encoding="utf-8").splitlines()):
                try:
                    item = json.loads(line)
                    text = item["text"].lower()
                except (ValueError, KeyError):
                    continue
                score = sum(w in text for w in words)
                if not words or score:
                    found.append((score, item))
            if not words and len(found) >= limit:
                break
        found.sort(key=lambda pair: -pair[0])  # stable, so newest stays first within a score
        return [item for _, item in found[:limit]]

    def clear(self):
        with self.lock:
            for path in self.folder.glob("????-??-??.jsonl"):
                path.unlink()


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _dpapi(name: str, data: bytes) -> bytes:
    """Windows encrypts this so only the current Windows user can read it back."""
    crypt, kernel = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32")
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    buffer, out = ctypes.create_string_buffer(data, len(data)), _Blob()
    source = _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    if not getattr(crypt, name)(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(out)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel.LocalFree(out.data)


class Secret:
    def __init__(self, path: Path):
        self.path = path

    def get(self) -> str:
        try:
            return _dpapi("CryptUnprotectData", self.path.read_bytes()).decode()
        except OSError:
            return ""

    def set(self, value: str):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_bytes(_dpapi("CryptProtectData", value.encode()))

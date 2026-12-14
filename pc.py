"""Jarvis's own tools. Claude and Gemini both use these."""
import difflib
import json
import logging
import re
import subprocess
import threading

from store import CATEGORIES

MODELS = {
    "claude:opus": "Claude Opus", "claude:sonnet": "Claude Sonnet", "claude:haiku": "Claude Haiku",
    "gemini:gemini-4-hydrogen": "Gemini 4 Hydrogen", "gemini:gemini-4-neon": "Gemini 4 Neon",
    "gemini:gemini-4-carbon": "Gemini 4 Carbon",
}


def _text(description):
    return {"type": "string", "description": description}


def _tool(name, description, properties=None, required=()):
    return {"name": name, "description": description, "parameters": {
        "type": "object", "properties": properties or {}, "required": list(required)}}


SPECS = [
    _tool("remember", "Save one lasting fact about the user to their personal notes on this PC. Use it whenever the "
          "user asks, and when they tell you a lasting fact about themselves such as their profession or a preference. "
          "Never save passwords, keys or card numbers.",
          {"fact": _text("One short sentence"), "category": {"type": "string", "enum": list(CATEGORIES)}},
          ("fact", "category")),
    _tool("forget", "Delete one personal note.", {"id": _text("The note's id")}, ("id",)),
    _tool("list_notes", "List the user's current personal notes with their ids."),
    _tool("open_app", "Open an app installed on this PC, by name.", {"name": _text("For example: WhatsApp")}, ("name",)),
    _tool("search_past_chats", "Search earlier conversations between the user and you, stored on this PC.",
          {"query": _text("Words to look for. Leave empty for the latest messages."),
           "days": {"type": "integer", "description": "How many days back to look. Default 30."}}),
    _tool("switch_model", "Change which AI model you run on, when the user asks. It takes effect after this reply.",
          {"model": {"type": "string", "enum": list(MODELS)}}, ("model",)),
    _tool("start_task", "Start a longer job that runs in the background while the user carries on, such as research or "
          "preparing a report. You are told when it finishes. Use it when the user asks for this or the job will "
          "clearly take minutes, not for quick questions. Documents it writes go to Jarvis's own reports folder, so "
          "do not name another place unless the user did.",
          {"goal": _text("Complete instructions, including everything needed from this conversation")}, ("goal",)),
]


def find_app(apps: list, name: str):
    """Returns (app, []) for a clear match, otherwise (None, suggestions)."""
    def simple(text):
        return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()

    wanted = simple(name)
    apps = [a for a in apps if "uninstall" not in a["Name"].lower()]
    if not wanted:
        return None, []
    for test in (lambda n: n == wanted, lambda n: n.startswith(wanted + " "),
                 lambda n: f" {wanted} " in f" {n} ", lambda n: wanted.replace(" ", "") == n.replace(" ", "")):
        hits = [a for a in apps if test(simple(a["Name"]))]
        if len(hits) == 1:
            return hits[0], []
        if hits:
            return None, [a["Name"] for a in hits[:6]]
    close = difflib.get_close_matches(wanted, [simple(a["Name"]) for a in apps], 3, 0.6)
    return None, [a["Name"] for a in apps if simple(a["Name"]) in close]


class Toolbox:
    def __init__(self, hub):
        self.hub, self.apps, self.lock = hub, [], threading.Lock()

    def specs(self, background=False) -> list:
        """A background task may not start more tasks or change the model."""
        return [s for s in SPECS if not background or s["name"] not in ("start_task", "switch_model")]

    def run(self, name: str, args: dict, background=False) -> str:
        if name not in {s["name"] for s in self.specs(background)}:
            raise ValueError(f"Unknown tool: {name}")
        return getattr(self, "_" + name)(**{k: v for k, v in args.items() if re.fullmatch(r"[a-z_]+", k)})

    def _remember(self, fact, category="About me"):
        item = self.hub.profile.add(str(fact), category)
        self.hub.profile_changed(from_window=False)
        return f"Saved as note {item['id']}."

    def _forget(self, id):
        if not self.hub.profile.remove(str(id)):
            return "There is no note with that id."
        self.hub.profile_changed(from_window=False)
        return "Deleted."

    def _list_notes(self):
        return self.hub.profile.as_text()

    def _search_past_chats(self, query="", days=30):
        found = self.hub.chats.search(str(query), days)
        return json.dumps(found, ensure_ascii=False)[:20000] if found else "No matching messages."

    def _switch_model(self, model):
        return self.hub.request_model(model)

    def _start_task(self, goal):
        return self.hub.tasks.start(str(goal))

    def _open_app(self, name):
        app, others = find_app(self._installed(), str(name))
        if not app:
            app, others = find_app(self._installed(refresh=True), str(name))
        if not app:
            return "No clear match. Similar: " + (", ".join(others) or "none")
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + app["AppID"]])
        return f"Asked Windows to open {app['Name']}."

    def preload(self):
        """Listing apps takes a few seconds, so do it before the first request."""
        try:
            self._installed()
        except Exception:
            logging.exception("could not list apps")

    def _installed(self, refresh=False):
        with self.lock:
            if refresh or not self.apps:
                script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                          "ConvertTo-Json -Compress @(Get-StartApps | Select-Object Name,AppID)")
                out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script], capture_output=True,
                                     encoding="utf-8", timeout=30, creationflags=0x08000000, check=True).stdout
                self.apps = json.loads(out)
            return self.apps

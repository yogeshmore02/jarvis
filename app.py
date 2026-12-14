"""Jarvis desktop app: runs in the background, listens for "Hey Jarvis" and shows
its interface in an Edge window served from this PC only."""
import ctypes
import json
import logging
import os
import queue
import secrets
import subprocess
import sys
import threading
import time
import urllib.request
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from brain import Brain
from gemini import GeminiBrain, GeminiError, check_key
from pc import MODELS, Toolbox
from store import CATEGORIES, Chats, Profile, Secret, Settings
from tasks import Tasks

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
if (ROOT / "config.json").exists():  # your own settings, kept out of Git
    CONFIG.update(json.loads((ROOT / "config.json").read_text(encoding="utf-8")))
WORKSPACE = ROOT / "workspace"
GEMINI_KEY = Secret(Path(os.environ.get("LOCALAPPDATA", ROOT)) / "Jarvis" / "gemini.key")
TOKEN = secrets.token_urlsafe(32)
TITLE = "J.A.R.V.I.S."
FILES = {"/style.css": "text/css; charset=utf-8",
         **{f"/{n}.js": "text/javascript; charset=utf-8" for n in ("app", "core", "echo")}}
STATES = {"idle", "listening", "thinking", "speaking", "waiting"}
EDGE = [Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")]
user32 = ctypes.WinDLL("user32")
user32.OpenInputDesktop.restype = ctypes.c_void_p
user32.CloseDesktop.argtypes = [ctypes.c_void_p]


class Hub:
    """Connects the window, the wake word, the overlay and Claude."""

    def __init__(self, port):
        self.port = port
        self.clients, self.lock = [], threading.Lock()
        self.state, self.called_at = "idle", None
        self.overlay = self.wake = None
        self.quit = threading.Event()
        self.settings = Settings(WORKSPACE / "settings.json",
                                 {"wake": True, "always": False, "model": "claude:" + CONFIG["model"]})
        if self.settings["model"] not in MODELS or (self._is_gemini() and not GEMINI_KEY.get()):
            self.settings["model"] = "claude:opus"
        self.profile, self.chats = Profile(WORKSPACE / "profile.json"), Chats(WORKSPACE / "chats")
        self.toolbox = Toolbox(self)
        self.tasks = Tasks(lambda emit: self.make_brain(emit, background=True), self.emit, self.task_finished)
        self.transcript, self.reply, self.next_model = [], "", None
        self.brain = self.make_brain(self.from_brain)

    def _is_gemini(self) -> bool:
        return self.settings["model"].startswith("gemini:")

    def make_brain(self, emit, note="", background=False):
        model = self.settings["model"].split(":", 1)[1]
        if self._is_gemini():
            return GeminiBrain(CONFIG, model, GEMINI_KEY.get(), emit, self.toolbox, self.profile, note, background)
        return Brain(CONFIG, WORKSPACE, emit, self.toolbox, self.profile, model, note, background)

    def from_brain(self, event: dict):
        """Keeps the chat history on this PC while passing events to the window."""
        kind, model = event["type"], self.settings["model"]
        if kind == "user":
            self.reply = ""
            self._log("user", event["text"], model)
        elif kind == "text":
            self.reply += event["text"]
        elif kind == "block_end" and self.reply:
            self.reply += "\n"
        elif kind in ("done", "error"):
            self._log("jarvis", self.reply, model)
            self.reply = ""
        elif kind == "cleared":
            self.transcript = []
        self.emit(event)
        if kind == "done" and self.next_model:
            chosen, self.next_model = self.next_model, None
            threading.Thread(target=self.set_model, args=(chosen,), daemon=True).start()

    def _log(self, who, text, model):
        if text.strip():
            self.transcript = (self.transcript + [f"{who}: {text.strip()}"])[-20:]
            self.chats.add(who, text, model)

    def request_model(self, model: str) -> str:
        if model not in MODELS:
            return "Unknown model."
        if model.startswith("gemini:") and not GEMINI_KEY.get():
            self.emit({"type": "need_key", "model": model})
            return "Gemini needs an API key first. The window now shows where to enter it."
        self.next_model = model
        return f"Switching to {MODELS[model]} after this reply."

    def set_model(self, model: str):
        """Swap the model and hand over the conversation so far."""
        if model == self.settings["model"]:
            return
        self.settings["model"] = model
        note = "[You have just taken over from another AI model. The conversation so far:\n" + \
               "\n".join(self.transcript)[-8000:] + "]" if self.transcript else ""
        old, self.brain = self.brain, self.make_brain(self.from_brain, note)
        for card in old.snapshot()["approvals"]:
            self.emit({"type": "approval_done", "id": card["id"], "allowed": False})
        old.stop()
        self.emit({"type": "model", "model": model})
        self.brain.start()

    def profile_changed(self, from_window: bool):
        self.emit({"type": "profile", "items": self.profile.items})
        if from_window:  # the model has not seen this yet
            self.brain.note += "\n[The user edited their personal notes. They are now:\n" + self.profile.as_text() + "]"

    def task_finished(self, goal, result, ok):
        self.chats.add("jarvis", f"Background task: {goal}\nResult: {result}", self.settings["model"])
        self.brain.note += f"\n[Background task {'finished' if ok else 'failed'}: {goal[:500]}\nResult: {result[:6000]}]"
        self.emit({"type": "task_done", "goal": goal, "result": result, "ok": ok})

    def emit(self, event: dict):
        with self.lock:
            nobody = not self.clients
            for q in self.clients:
                q.put(event)
        if event["type"] == "approval":
            if nobody:
                open_window(self.port)  # it receives the card when it connects
            else:
                show_window()

    def connect(self, q):
        hello = {"type": "hello", "call_me": CONFIG["call_me"], **self.brain.snapshot(), **self.wake_info(),
                 "always": self.settings["always"], "model": self.settings["model"], "models": MODELS,
                 "categories": CATEGORIES, "profile": self.profile.items, "tasks": self.tasks.summary()}
        hello["approvals"] = hello["approvals"] + self.tasks.approvals()
        with self.lock:
            hello["called"] = self.called_at is not None and time.monotonic() - self.called_at < 30
            self.called_at = None
            q.put(hello)
            self.clients.append(q)

    def disconnect(self, q):
        with self.lock:
            self.clients.remove(q)
            empty = not self.clients
        if empty:
            self.set_state("idle", True)

    def set_state(self, state, focused):
        self.state = state
        if self.overlay:
            # The window has its own reactor, so only float one when it is not in front.
            self.overlay.set_state("idle" if focused else state)

    def wake_info(self) -> dict:
        wake = self.wake
        return {"wake_on": bool(wake and wake.enabled.is_set()), "wake_ok": bool(wake and wake.working)}

    def set_wake(self, on: bool):
        if self.wake:
            self.wake.set_enabled(on)
            self.settings["wake"] = on
            self.emit({"type": "wake_status", **self.wake_info()})

    def called(self):
        """Heard "Hey Jarvis"."""
        if is_locked():
            return  # when locked, a passer-by must not be able to ask for your email
        user32.mouse_event(1, 0, 0, 0, 0)  # turns a dark screen back on
        if self.overlay:
            self.overlay.set_state("listening")
        with self.lock:
            if self.clients:
                for q in self.clients[-1:]:
                    q.put({"type": "wake"})
                return
            self.called_at = time.monotonic()
        open_window(self.port)

    def show(self):
        if not show_window():
            open_window(self.port)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # a second copy must fail to bind, not share the port

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):  # a closed window is normal
            logging.exception("connection failed")


class Handler(BaseHTTPRequestHandler):
    hub = None
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _trusted(self) -> bool:
        """Block other websites from driving Jarvis through localhost."""
        host = f"127.0.0.1:{self.server.server_port}"
        origin = self.headers.get("Origin")
        return self.headers.get("Host") == host and origin in (None, f"http://{host}")

    def _respond(self, code, body=b"", kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._trusted():
            return self._respond(403)
        path, _, query = self.path.partition("?")
        if path == "/":
            page = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
            return self._respond(200, page.replace("{{TOKEN}}", TOKEN).encode(), "text/html; charset=utf-8")
        if path in FILES:
            return self._respond(200, (ROOT / "web" / path[1:]).read_bytes(), FILES[path])
        if path == "/ping":
            return self._respond(200, b'{"app":"jarvis"}')
        if path == "/events" and secrets.compare_digest(query.encode(), f"token={TOKEN}".encode()):
            return self._events()
        self._respond(404)

    def _events(self):
        q = queue.Queue()
        self.hub.connect(q)
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            while True:
                try:
                    data = f"data: {json.dumps(q.get(timeout=2))}\n\n"
                except queue.Empty:
                    data = ": keep-alive\n\n"
                self.wfile.write(data.encode())
                self.wfile.flush()
        except OSError:
            pass
        finally:
            self.hub.disconnect(q)
            self.close_connection = True

    def do_POST(self):
        token = self.headers.get("X-Jarvis-Token", "")
        if not self._trusted() or not secrets.compare_digest(token.encode(), TOKEN.encode()):
            self.close_connection = True
            return self._respond(403)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 <= size <= 100_000:
                self.close_connection = True
                return self._respond(413)
            body = json.loads(self.rfile.read(size) or b"{}")
            self._respond(self._act(self.path, body), b"{}")
        except ValueError:
            self._respond(400)
        except Exception as error:
            logging.exception("request failed")
            self.hub.emit({"type": "error", "text": str(error)})
            self._respond(500)

    def _act(self, path, body) -> int:
        hub, brain = self.hub, self.hub.brain
        if path == "/api/say":
            text = str(body.get("text", "")).strip()
            return 200 if text and brain.say(text) else 409
        if path == "/api/approve":
            # Only a literal true approves.
            request_id, allow = str(body.get("id")), body.get("allow") is True
            return 200 if brain.answer(request_id, allow) or hub.tasks.answer(request_id, allow) else 404
        if path == "/api/state":
            if body.get("state") not in STATES:
                return 400
            hub.set_state(body["state"], body.get("focused") is True)
        elif path == "/api/wake":
            hub.set_wake(body.get("on") is True)
        elif path == "/api/always":
            hub.settings["always"] = body.get("on") is True
        elif path == "/api/model":
            model = body.get("model")
            if model not in MODELS:
                return 400
            if model.startswith("gemini:") and not GEMINI_KEY.get():
                hub.emit({"type": "need_key", "model": model})
            else:
                hub.set_model(model)
        elif path == "/api/gemini_key":
            key = str(body.get("key", "")).strip()
            try:
                if not key.isascii() or not 20 <= len(key) <= 200 or any(c.isspace() for c in key):
                    raise GeminiError("That does not look like a Gemini API key.")
                check_key(key)
            except GeminiError as error:
                hub.emit({"type": "need_key", "model": body.get("model"), "error": str(error)})
                return 200
            GEMINI_KEY.set(key)
            if body.get("model") in MODELS:
                hub.set_model(body["model"])
        elif path == "/api/note_add":
            hub.profile.add(str(body.get("text", "")), body.get("category"))
            hub.profile_changed(from_window=True)
        elif path == "/api/note_remove":
            hub.profile.remove(str(body.get("id")))
            hub.profile_changed(from_window=True)
        elif path == "/api/task_stop":
            return 200 if hub.tasks.stop(str(body.get("id"))) else 404
        elif path == "/api/clear_history":
            hub.chats.clear()
        elif path == "/api/interrupt":
            brain.interrupt()
        elif path == "/api/new":
            brain.reset()
        elif path == "/api/quit":
            hub.quit.set()
        else:
            return 404
        return 200


class Memory(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("load", wintypes.DWORD)] + [(f"n{i}", ctypes.c_ulonglong) for i in range(7)]


def send_readings(hub):
    """CPU and memory use for the window, every two seconds while it is open."""
    kernel, before = ctypes.WinDLL("kernel32"), None
    while not hub.quit.wait(2):
        times = [wintypes.FILETIME() for _ in range(3)]
        kernel.GetSystemTimes(*map(ctypes.byref, times))
        idle, system, user = ((t.dwHighDateTime << 32) + t.dwLowDateTime for t in times)
        now, memory = (idle, system + user), Memory(size=ctypes.sizeof(Memory))  # system time includes idle
        kernel.GlobalMemoryStatusEx(ctypes.byref(memory))
        if before and now[1] > before[1] and hub.clients:
            load = 100 * (1 - (now[0] - before[0]) / (now[1] - before[1]))
            hub.emit({"type": "stats", "cpu": round(max(0, load)), "memory": memory.load})
        before = now


def is_locked() -> bool:
    desktop = user32.OpenInputDesktop(0, False, 0x0100)
    if desktop:
        user32.CloseDesktop(desktop)
    return not desktop


def show_window() -> bool:
    """Bring the Jarvis window to the front. False if it is not open."""
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def check(hwnd, _):
        text, kind = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(64)
        user32.GetWindowTextW(wintypes.HWND(hwnd), text, 64)
        user32.GetClassNameW(wintypes.HWND(hwnd), kind, 64)
        if text.value == TITLE and kind.value.startswith("Chrome_WidgetWin"):
            found.append(hwnd)
        return not found

    user32.EnumWindows(check, 0)
    if not found:
        return False
    hwnd = wintypes.HWND(found[0])
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    user32.SetForegroundWindow(hwnd)
    return True


def open_window(port):
    edge = next((p for p in EDGE if p.exists()), None)
    if not edge:
        raise FileNotFoundError("Microsoft Edge was not found.")
    subprocess.Popen([
        str(edge), f"--app=http://127.0.0.1:{port}/", f"--user-data-dir={ROOT / 'edge-profile'}",
        "--no-first-run", "--no-default-browser-check", "--start-maximized",
        "--autoplay-policy=no-user-gesture-required",  # lets the greeting play unprompted
        # Keep listening and speaking while minimised or covered.
        "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
        "--disable-backgrounding-occluded-windows",
    ])


def already_running(port) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/ping", timeout=2) as reply:
            return json.load(reply).get("app") == "jarvis"
    except (OSError, ValueError):
        return False


def main():
    logging.basicConfig(filename=ROOT / "jarvis.log", level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    port, headless = CONFIG["port"], "--headless" in sys.argv
    if already_running(port):
        if not headless and not show_window():
            open_window(port)
        return
    try:
        server = Server(("127.0.0.1", port), Handler)
    except OSError as error:
        logging.warning("not starting, port %s is in use (is Jarvis already opening?): %s", port, error)
        return
    WORKSPACE.mkdir(exist_ok=True)
    hub = Handler.hub = Hub(port)
    if not headless:
        from overlay import Overlay
        from wake import WakeListener
        hub.overlay = Overlay(on_click=hub.show)
        hub.wake = WakeListener(hub.called, lambda: hub.emit({"type": "wake_status", **hub.wake_info()}),
                                hub.settings["wake"])
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=send_readings, args=(hub,), daemon=True).start()
    try:
        try:
            hub.brain.start()
        except FileNotFoundError as error:  # the window still opens, so Gemini can be chosen
            logging.warning("%s", error)
        if headless:
            hub.quit.wait()
        else:
            hub.wake.start()
            threading.Thread(target=hub.toolbox.preload, daemon=True).start()
            open_window(port)
            threading.Thread(target=lambda: (hub.quit.wait(), hub.overlay.quit()), daemon=True).start()
            hub.overlay.run()
    except KeyboardInterrupt:
        pass
    finally:
        hub.tasks.stop_all()
        hub.brain.stop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logging.exception("Jarvis failed to start")
        raise

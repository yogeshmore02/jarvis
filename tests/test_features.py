import json
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gemini
from pc import Toolbox, find_app
from policy import Policy
from store import Chats, Profile, Secret, Settings
from tasks import Tasks


class Storage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)

    def test_notes_survive_a_restart(self):
        notes = Profile(self.dir / "p.json")
        item = notes.add("I am a  data scientist", "Profession")
        self.assertEqual(notes.add("i am a data scientist", "Profession")["id"], item["id"])
        notes.add("Likes tea", "nonsense")
        again = Profile(self.dir / "p.json")
        self.assertEqual([i["category"] for i in again.items], ["Profession", "About me"])
        self.assertTrue(again.remove(item["id"]))
        self.assertFalse(again.remove(item["id"]))

    def test_damaged_file_is_kept(self):
        (self.dir / "p.json").write_text("{oops", encoding="utf-8")
        self.assertEqual(Profile(self.dir / "p.json").items, [])
        self.assertTrue((self.dir / "p.damaged").exists())

    def test_settings_keep_each_other(self):
        path, defaults = self.dir / "s.json", {"wake": True, "always": False}
        Settings(path, defaults)["wake"] = False
        Settings(path, defaults)["always"] = True
        self.assertEqual(Settings(path, defaults).data, {"wake": False, "always": True})

    def test_chat_search_and_delete(self):
        chats = Chats(self.dir / "c")
        chats.add("user", "Remind me about the sales dashboard", "m")
        chats.add("jarvis", "Very good, sir", "m")
        self.assertEqual([i["who"] for i in chats.search("SALES")], ["user"])
        self.assertEqual(len(chats.search()), 2)
        chats.clear()
        self.assertEqual(chats.search(), [])

    def test_key_is_encrypted(self):
        secret = Secret(self.dir / "k")
        self.assertEqual(secret.get(), "")
        secret.set("AIza-test-key")
        self.assertNotIn(b"AIza", (self.dir / "k").read_bytes())
        self.assertEqual(secret.get(), "AIza-test-key")

    def test_only_new_reports_are_saved_without_asking(self):
        policy = Policy("x", self.dir)
        (self.dir / "reports").mkdir()
        (self.dir / "reports" / "old.md").write_text("x")
        for path, expected in (("reports/new.md", "allow"), ("reports/old.md", "ask"), ("reports/x.ps1", "ask"),
                               ("reports/../profile.md", "ask"), ("C:/Windows/x.md", "ask")):
            request = {"tool_name": "Write", "input": {"file_path": path}}
            self.assertEqual(policy.decide(request), expected, path)


class Apps(unittest.TestCase):
    apps = [{"Name": n, "AppID": n} for n in ("WhatsApp", "Zoom", "Uninstall Zoom", "Google Chrome", "Word", "WordPad")]

    def test_matching(self):
        for said, name in (("whatsapp", "WhatsApp"), ("zoom", "Zoom"), ("chrome", "Google Chrome"), ("word", "Word"),
                           ("whats app", "WhatsApp")):
            self.assertEqual(find_app(self.apps, said)[0]["Name"], name)
        self.assertIsNone(find_app(self.apps, "uninstall zoom")[0])
        self.assertIsNone(find_app(self.apps, "")[0])


class FakeGemini(BaseHTTPRequestHandler):
    bodies = []

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.bodies.append(body)
        last = body["input"][-1]
        if last["type"] == "function_result":
            steps = [{"type": "model_output", "content": [{"type": "text", "text": "Noted, sir."}]}]
        elif "fail" in last["content"]:
            data = json.dumps([{"error": {"message": "API key not valid."}}]).encode()
            self.send_response(400)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        else:
            steps = [{"type": "thought", "signature": "SIG"},
                     {"type": "function_call", "id": "c1", "name": "remember",
                      "arguments": {"fact": "Likes tea", "category": "Preferences"}}]
        data = json.dumps({"status": "completed", "steps": steps}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Gemini(unittest.TestCase):
    def setUp(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGemini)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        original = gemini.API
        gemini.API = f"http://127.0.0.1:{server.server_port}/"
        self.addCleanup(lambda: (setattr(gemini, "API", original), server.shutdown(), server.server_close()))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        FakeGemini.bodies.clear()
        self.profile, self.events, self.done = Profile(Path(temp.name) / "p.json"), [], threading.Event()
        hub = type("Hub", (), {"profile": self.profile, "profile_changed": lambda *a, **k: None})()
        self.brain = gemini.GeminiBrain({"call_me": "sir"}, "m", "k", self.emit, Toolbox(hub), self.profile)

    def emit(self, event):
        self.events.append(event)
        if event["type"] == "done":
            self.done.set()

    def ask(self, text):
        self.done.clear()
        self.assertTrue(self.brain.say(text))
        self.assertTrue(self.done.wait(10))
        return self.events[-1]["error"]

    def test_uses_tools_and_returns_steps_unchanged(self):
        self.assertIsNone(self.ask("I like tea"))
        self.assertEqual(self.profile.items[0]["text"], "Likes tea")
        second = FakeGemini.bodies[1]
        self.assertFalse(second["store"])
        self.assertEqual([s["type"] for s in second["input"]],
                         ["user_input", "thought", "function_call", "function_result"])
        self.assertEqual(second["input"][1]["signature"], "SIG")
        self.assertEqual(second["input"][3]["call_id"], "c1")
        self.assertIn({"type": "text", "text": "Noted, sir."}, self.events)

    def test_error_is_shown_and_not_kept(self):
        self.assertIn("API key not valid", self.ask("fail"))
        self.assertEqual(self.brain.history, [])
        self.assertFalse(self.brain.busy)


class StubBrain:
    def __init__(self, emit):
        self.emit, self.stopped = emit, False

    def start(self):
        pass

    def say(self, text):
        for event in ({"type": "text", "text": "Looking"}, {"type": "tool", "name": "search"},
                      {"type": "text", "text": "All done."}, {"type": "done", "error": None}):
            self.emit(event)

    def stop(self):
        self.stopped = True


class BackgroundTasks(unittest.TestCase):
    def test_reports_only_the_final_words(self):
        finished = []
        tasks = Tasks(StubBrain, lambda e: None, lambda *args: finished.append(args))
        tasks.start("Research tea")
        for _ in range(100):
            if finished:
                break
            time.sleep(0.02)
        self.assertEqual(finished, [("Research tea", "All done.", True)])
        self.assertEqual(tasks.summary(), [])


if __name__ == "__main__":
    unittest.main()

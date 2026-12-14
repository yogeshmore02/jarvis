import http.client
import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
from brain import Brain
from policy import APOLLO, BLOCKED, CALENDAR, CHROME, GMAIL, LOOK_ONLY, Policy


class PolicyRules(unittest.TestCase):
    def setUp(self):
        self.policy = Policy("Default")

    def decide(self, name, ask_only=False, **data):
        return self.policy.decide({"tool_name": name, "input": data, "server_policy_ask_only": ask_only})

    def test_email_is_never_sent(self):
        for name in BLOCKED + [APOLLO + "emailer_messages_send_now", "mcp__outlook__send_mail"]:
            self.assertEqual(self.decide(name), "deny", name)
        for url in ("https://mail.google.com/mail/u/0", "outlook.live.com", "mailto:a@b.c"):
            self.assertEqual(self.decide(CHROME + "navigate", url=url, tabId=1), "deny", url)
        self.assertEqual(self.decide(CHROME + "browser_batch", actions=[{"url": "https://mail.google.com"}]), "deny")

    def test_calendar(self):
        self.assertEqual(self.decide(CALENDAR + "list_events", ask_only=True), "allow")
        self.assertEqual(self.decide(CALENDAR + "create_event", ask_only=True, summary="Gym"), "allow")
        self.assertEqual(self.decide(CALENDAR + "create_event", attendees=["a@b.c"]), "ask")
        self.assertEqual(self.decide(CALENDAR + "delete_event", eventId="1"), "ask")

    def test_changes_ask(self):
        for name in ("PowerShell", "Write", "WebFetch", GMAIL + "create_draft", "something_new"):
            self.assertEqual(self.decide(name), "ask", name)

    def test_connector_policy_is_respected_elsewhere(self):
        self.assertEqual(self.decide(GMAIL + "search_threads"), "allow")
        self.assertEqual(self.decide(GMAIL + "search_threads", ask_only=True), "ask")

    def test_only_the_exact_chrome_command_is_allowed(self):
        self.assertEqual(self.decide("PowerShell", command=self.policy.open_chrome), "allow")
        self.assertEqual(self.decide("PowerShell", command=self.policy.open_chrome + "; calc"), "ask")

    def test_browser_is_free_only_on_spotify(self):
        click = dict(action="left_click", tabId=5)
        self.assertEqual(self.decide(CHROME + "computer", **click), "ask")
        self.assertEqual(self.decide(CHROME + "navigate", url="https://open.spotify.com/search/x", tabId=5), "allow")
        self.assertEqual(self.decide(CHROME + "computer", **click), "allow")
        self.assertEqual(self.decide(CHROME + "computer", action="left_click", tabId=6), "ask")
        self.assertEqual(self.decide(CHROME + "javascript_tool", tabId=5), "ask")
        self.assertEqual(self.decide(CHROME + "navigate", url="https://example.com", tabId=5), "ask")
        self.assertEqual(self.decide(CHROME + "computer", **click), "ask")
        for url in ("https://open.spotify.com.evil.example", "https://open.spotify.com@evil.example",
                    "http://open.spotify.com"):
            self.assertEqual(self.decide(CHROME + "navigate", url=url, tabId=5), "ask", url)

    def test_look_only_list_has_no_actions(self):
        for name in LOOK_ONLY:
            self.assertNotRegex(name, "delete|update|share|trash|create_(draft|file|event)")


class Approvals(unittest.TestCase):
    def test_nothing_is_sent_until_answered_and_only_once(self):
        sent, shown = [], []
        brain = Brain({}, Path("."), shown.append)
        brain._send = sent.append
        brain._handle({"type": "control_request", "request_id": "r", "request": {
            "subtype": "can_use_tool", "tool_name": "Write", "input": {"a": 1}}})
        self.assertEqual(sent, [])
        self.assertEqual(shown[0]["type"], "approval")
        self.assertEqual(brain.snapshot()["approvals"][0]["id"], "r")
        self.assertTrue(brain.answer("r", False))
        self.assertEqual(sent[0]["response"]["response"]["behavior"], "deny")
        self.assertFalse(brain.answer("r", True))
        self.assertEqual(len(sent), 1)


class Services(unittest.TestCase):
    def test_restarts_only_an_unused_session(self):
        brain, events = Brain({}, Path("."), lambda e: None), []
        brain.proc = proc = object()
        brain.stop, brain.start = lambda: events.append("stop"), lambda: events.append("start")
        brain.turns = 1
        brain._restart_unused(proc)
        self.assertEqual(events, [])
        brain.turns = 0
        brain._restart_unused(proc)
        self.assertEqual(events, ["stop", "start"])


class LocalServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.calls = []
        brain = SimpleNamespace(answer=lambda i, allow: cls.calls.append((i, allow)) or True)
        app.Handler.hub = SimpleNamespace(brain=brain)
        cls.server = app.Server(("127.0.0.1", 0), app.Handler)
        cls.port = cls.server.server_port
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.calls.clear()

    def call(self, method, path, body=None, **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path, body, headers)
        code = conn.getresponse().status
        conn.close()
        return code

    def test_rejects_outsiders(self):
        self.assertEqual(self.call("GET", "/", Host="evil.example"), 403)
        self.assertEqual(self.call("GET", "/events?token=wrong"), 404)
        self.assertEqual(self.call("POST", "/api/approve", "{}"), 403)
        self.assertEqual(self.call("POST", "/api/approve", "{}", Origin="https://evil.example",
                                   **{"X-Jarvis-Token": app.TOKEN}), 403)
        self.assertEqual(self.calls, [])

    def test_only_literal_true_approves(self):
        for value, expected in ((True, True), ("true", False), (1, False)):
            self.calls.clear()
            code = self.call("POST", "/api/approve", json.dumps({"id": "x", "allow": value}),
                             **{"X-Jarvis-Token": app.TOKEN})
            self.assertEqual((code, self.calls), (200, [("x", expected)]))


if __name__ == "__main__":
    unittest.main()

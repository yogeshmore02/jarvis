"""Decides what Jarvis may do: "allow" runs, "ask" shows a card, "deny" never runs."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

GMAIL = "mcp__claude_ai_Gmail__"
APOLLO = "mcp__claude_ai_Apollo_io__apollo_"
CALENDAR = "mcp__claude_ai_Google_Calendar__"
CHROME = "mcp__claude-in-chrome__"
JARVIS = "mcp__jarvis__"  # our own tools in pc.py, all safe to run

# Email sending is switched off. These are also removed from Claude's tool list.
BLOCKED = [
    GMAIL + "send_message", GMAIL + "reply", GMAIL + "forward",
    APOLLO + "emailer_messages_create", APOLLO + "emailer_messages_bulk_create",
    APOLLO + "emailer_messages_send_now", APOLLO + "emailer_campaigns_approve",
    APOLLO + "emailer_campaigns_add_contact_ids",
    APOLLO + "website_visitor_domain_tracker_send_install_email",
]
MAIL_SEND = re.compile(r"mcp__.*(mail|outlook).*__.*(send|reply|forward)", re.I)
MAIL_SITES = re.compile(
    r"mail\.google\.|gmail\.com|outlook\.(live|office|office365|com)|hotmail\.com|"
    r"mail\.yahoo\.|mail\.proton\.|icloud\.com/mail|mail\.zoho\.|mailto:", re.I)

# Runs without a click even if the connector is set to always ask (the user's choice).
CALENDAR_ALLOW = {CALENDAR + n for n in (
    "list_events", "list_calendars", "get_event", "search_events", "suggest_time", "create_event")}

# Look-only tools. WebFetch is deliberately absent: a malicious email could use a URL to leak data.
LOOK_ONLY = {
    "WebSearch", "ToolSearch",
    *(GMAIL + n for n in ("search_threads", "get_thread", "get_message", "list_labels", "list_drafts")),
    *("mcp__claude_ai_Google_Drive__" + n for n in (
        "search_files", "list_recent_files", "read_file_content", "get_file_metadata")),
    "mcp__claude_ai_Indeed__search_jobs", "mcp__claude_ai_Indeed__get_job_details",
    "mcp__claude_ai_PubMed__search_articles", "mcp__claude_ai_PubMed__get_article_metadata",
    CHROME + "list_connected_browsers", CHROME + "tabs_context_mcp", CHROME + "tabs_create_mcp",
}
SPOTIFY_TOOLS = {CHROME + n for n in ("computer", "find", "read_page", "get_page_text")}


def chrome_command(profile: str) -> str:
    return f"Start-Process chrome -ArgumentList '--profile-directory=\"{profile}\"'"


def _is_spotify(url: str) -> bool:
    parts = urlsplit(url if "://" in url else "https://" + url)
    return parts.scheme == "https" and parts.netloc.lower() == "open.spotify.com"


def _invites_people(event: dict) -> bool:
    """Guests get an invitation email, so that counts as sending email."""
    return any(value and re.search("attendee|guest|invit", key, re.I) for key, value in event.items())


class Policy:
    def __init__(self, chrome_profile: str = "Default", workspace: Path = None):
        self.reports = workspace.resolve() / "reports" if workspace else None
        self.open_chrome = chrome_command(chrome_profile)
        self.spotify_tabs = set()

    def decide(self, request: dict) -> str:
        name, data = request.get("tool_name", ""), request.get("input") or {}
        if name in BLOCKED or MAIL_SEND.search(name):
            return "deny"
        if name.startswith(JARVIS) or (name == "Write" and self._is_report(data)):
            return "allow"
        if name.startswith(CHROME):
            return self._chrome(name, data)
        if name in CALENDAR_ALLOW:
            return "ask" if name.endswith("create_event") and _invites_people(data) else "allow"
        if name == "PowerShell" and data.get("command", "").strip() == self.open_chrome:
            return "allow"
        if name in LOOK_ONLY and not request.get("server_policy_ask_only"):
            return "allow"
        return "ask"

    def _is_report(self, data) -> bool:
        """Jarvis may save new documents in its own reports folder, but not replace any."""
        if not self.reports or not data.get("file_path"):
            return False
        path = (self.reports.parent / data["file_path"]).resolve()
        return path.suffix.lower() in (".md", ".txt", ".csv") and self.reports in path.parents and not path.exists()

    def _chrome(self, name, data):
        tab = data.get("tabId")
        if name == CHROME + "navigate":
            url = str(data.get("url", ""))
            if MAIL_SITES.search(url):
                return "deny"
            if _is_spotify(url):
                self.spotify_tabs.add(tab)
                return "allow"
            self.spotify_tabs.discard(tab)  # it may now show a different site
            return "ask"
        if name in LOOK_ONLY or (name in SPOTIFY_TOOLS and tab in self.spotify_tabs):
            return "allow"
        return "deny" if MAIL_SITES.search(json.dumps(data)) else "ask"

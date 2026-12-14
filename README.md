# Jarvis

[![Tests](https://github.com/yogeshmore02/jarvis/actions/workflows/tests.yml/badge.svg)](https://github.com/yogeshmore02/jarvis/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A voice assistant for Windows. Say "Hey Jarvis", talk normally, and interrupt whenever you like. It runs on Claude or Google Gemini.

![Jarvis showing a sample conversation](docs/conversation.png)

## What it can do

- **Talk:** it answers aloud, waits for you to finish, and stops when you speak over it.
- **Remember:** tell it about your work and preferences. Notes and past chats are stored on your PC.
- **Open apps:** "Open WhatsApp".
- **Work in the background:** hand it a longer job and it tells you when the report is ready.
- **Use your services (Claude only):** Google Calendar, Gmail and Drive, and Spotify in Chrome.
- **Ask first:** sending email is blocked, and sensitive actions show an approval card.
- **Change its look:** five themes, with controls for glow, particles, voice and speed.

## Install

You need:

- Windows 10 or 11, with Microsoft Edge and a microphone
- [Python 3.10](https://www.python.org/downloads/), including the `py` launcher
- One AI model:
  - **Claude:** install [Claude Code](https://code.claude.com/docs) and run `claude` once to sign in, or set `ANTHROPIC_API_KEY`.
  - **Gemini:** create a [Gemini API key](https://aistudio.google.com/apikey). Jarvis asks for it when you pick Gemini in Settings.

Then:

```
git clone https://github.com/yogeshmore02/jarvis.git
cd jarvis
setup.bat
```

Setup adds Jarvis to the Desktop, the Start menu and Windows startup. To leave out startup, run `setup.bat --no-startup`, or delete `Jarvis.lnk` from `shell:startup` later.

## Use

Say **"Hey Jarvis"**, wait for the reply, then talk. You can also click the glowing brain or type.

- Jarvis starts when you sign in to Windows and greets you.
- Closing the window leaves Jarvis running. Say "Hey Jarvis" or open the shortcut to bring it back.
- When the Jarvis window is not in front, an arc reactor glides up from the bottom of the screen. Click it to open the window.
- **Talk over Jarvis** at any time and it stops and listens. It recognises its own voice coming back through the microphone and ignores it.
- After an answer, Jarvis keeps listening for follow-ups for a few seconds. You can change how long in Settings.
- **Always on** keeps the conversation open, so you never need to say "Hey Jarvis". Everything said near the PC then goes to Jarvis.
- **Hey Jarvis** turns the wake word on or off. **Stop** cancels the current request. **Shut down** closes Jarvis completely.

The wake word works while the PC is awake, including when the screen has turned off. It cannot work while the PC is asleep, because Windows pauses apps. Jarvis ignores it while the PC is locked.

## Permissions

These rules are in `policy.py`.

| Action | Rule |
| --- | --- |
| Read the calendar, create events | Allowed |
| Create events with guests (Google emails them) | Asks |
| Change or delete events | Asks |
| Send, reply to or forward email | Blocked, including opening webmail in Chrome |
| Control Spotify in Chrome | Allowed |
| Search the web, open apps, keep notes, search past chats | Allowed |
| Save a new document in `workspace/reports` | Allowed |
| Other websites in Chrome | Asks |
| Commands, files, drafts and everything else that changes something | Asks |

If any other connector is set to always ask in Claude, Jarvis asks every time. Claude Code itself lets a few harmless steps through, such as reading files inside `workspace/`.

## Connect your services

Gmail, Calendar and Drive come from the connectors in your Claude account, so they need Claude Code signed in with that account. They are not available with an API key or with Gemini.

Spotify needs Chrome with the [Claude extension](https://claude.ai/chrome), and you must be logged in to Spotify there.

## Settings

Most settings are in the app. The rest are in `config.json`, which setup creates and Git ignores. Shut Jarvis down and reopen it after a change.

| Setting | Meaning |
| --- | --- |
| `model` | Claude model used the first time: `opus`, `sonnet` or `haiku` |
| `effort` | How hard Claude thinks: `low` is fastest |
| `port` | Local port for the window |
| `call_me` | What Jarvis calls you |
| `chrome_profile` | Folder name of the Chrome profile with the Claude extension, such as `Default` or `Profile 1` |
| `use_api_key` | `true` uses `ANTHROPIC_API_KEY` if you have set one, billed to that account. `false` ignores it. |

![Themes and settings](docs/settings.png)

## Privacy

- "Hey Jarvis" is detected on this PC. That audio is not saved or sent anywhere.
- After the wake word, your request is turned into text by Edge's online speech service. The microphone stays open during a conversation, including while Jarvis talks, and all the time when Always on is enabled.
- Online voices send the reply text to Microsoft to be spoken.
- Your messages, and what Jarvis reads to answer them, go to the model you chose. Claude counts towards your plan's usage limits.
- Notes (`workspace/profile.json`) and past chats (`workspace/chats`) are stored only on this PC, unencrypted. Notes are sent to the model with each conversation, and past chats only when Jarvis searches them.
- The Gemini key is encrypted by Windows for your account, in `%LOCALAPPDATA%\Jarvis`.

## How it works

| File | Job |
| --- | --- |
| `app.py` | Local server, window and startup |
| `brain.py`, `gemini.py` | Talk to Claude Code and the Gemini API |
| `policy.py` | Decides what is allowed, asks or is blocked |
| `pc.py`, `tasks.py`, `store.py` | Jarvis's own tools, background tasks and storage |
| `wake.py`, `overlay.py` | Wake word and the floating arc reactor |
| `web/` | The interface |

The server accepts connections only from your own PC.

Run the tests with `.venv\Scripts\python -m unittest discover -s tests`.

## Known limits

- Windows only, and speech recognition needs an internet connection.
- Tested on one laptop so far. Spotify playback and Gemini with a real key have not been confirmed yet. Please [open an issue](https://github.com/yogeshmore02/jarvis/issues) if something fails.

## Contributing

Issues and pull requests are welcome. Please run the tests first, and add one if you change `policy.py`.

## Credits and license

Created by **Yogesh More** ([@yogeshmore02](https://github.com/yogeshmore02)), built with Claude Code. Inspired by [friday-tony-stark-demo](https://github.com/SAGAR-TAMANG/friday-tony-stark-demo). The wake word uses [openWakeWord](https://github.com/dscripka/openWakeWord).

The code is under the [MIT License](LICENSE). Copies must keep the copyright notice. If you build on Jarvis, please also credit Yogesh More and link to [this repository](https://github.com/yogeshmore02/jarvis).

The "Hey Jarvis" wake word model is downloaded during setup and has its own license, which allows **non-commercial use only**.

This is a fan project. It is not connected to or endorsed by Marvel, Disney, Anthropic or Google.

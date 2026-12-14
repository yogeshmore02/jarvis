const TOKEN = document.querySelector("meta[name=jarvis-token]").content, $ = id => document.getElementById(id), log = $("log");
const store = { get(k) { try { return localStorage.getItem(k); } catch { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch { /* not essential */ } } };
const api = (path, body = {}) => fetch("/api/" + path, { method: "POST", headers: { "X-Jarvis-Token": TOKEN, "Content-Type": "application/json" }, body: JSON.stringify(body) });
let busy = false, muted = store.get("muted") === "1", bubble = null, spoken = 0, speaking = 0, speechGen = 0, approvals = 0, sir = "sir",
  session = false, always = false, silent = false, greeted = false, wakeOn = false, wakeOk = false, closed = false, lastState = "", caption = "",
  model = "", keyFor = "", asked = 0, replies = [], messages = 0;

/* ---- tabs ---- */
const TABS = { chat: "CONVERSATION", notes: "PERSONAL NOTES", tasks: "BACKGROUND TASKS", services: "SERVICES", safety: "SAFEGUARDS", settings: "SETTINGS & THEMES" };
const ICONS = { chat: "M3 4h14v9H9l-4 4v-4H3z", notes: "M5 2h10v16H5zM8 6h4M8 9h4M8 12h3", tasks: "M4 5h2M4 10h2M4 15h2M9 5h8M9 10h8M9 15h8", services: "M10 3v5M10 12v5M3 10h5M12 10h5M8 8h4v4H8z", safety: "M10 2l7 3v5c0 4-3 7-7 8-4-1-7-4-7-8V5z", settings: "M3 6h14M3 14h14M7 4v4M13 12v4" };
function show(tab) {
  document.querySelectorAll(".tab").forEach(t => t.hidden = t.dataset.tab !== tab);
  document.querySelectorAll("[data-go]").forEach(b => b.setAttribute(b.parentElement.id === "tabs" ? "aria-selected" : "aria-pressed", b.dataset.go === tab));
  $("righttitle").textContent = TABS[tab]; if (tab === "chat") log.parentElement.scrollTop = log.scrollHeight;
}
{
  const link = (tab, name, icon) => { const b = document.createElement("button"); b.dataset.go = tab; if (icon) b.innerHTML = `<svg viewBox="0 0 20 20" aria-hidden="true"><path d="${ICONS[tab]}"/></svg>`; b.append(name); b.onclick = () => show(tab); return b; };
  for (const [t, n] of Object.entries(TABS)) { const b = link(t, n); b.role = "tab"; $("tabs").append(b); }
  const sub = document.createElement("div"); sub.append(...["notes", "tasks", "services", "safety", "settings"].map(t => link(t, TABS[t], true)));
  $("tree").append(link("chat", "CONVERSATION", true), sub);
}

/* ---- looks and manner, saved on this PC ---- */
const THEMES = [["", "ICE CORE", "Ice cyan, silver, deep navy", "#e9f7fb", "#9fd3e0", "#0b2630", ["#ffffff", "#a9e6f2", "#16303d"]], ["stark", "STARK HUD", "Crimson, amber gold", "#561a20", "#b3393f", "#fff3e0", ["#d4373f", "#ffc861", "#40151a"]], ["violet", "VIOLET", "Deep purple, amethyst", "#371f66", "#8a5fd0", "#f5eeff", ["#7d48d6", "#cda6ff", "#2c1a4d"]], ["crimson", "CRIMSON", "Scarlet, dark iron", "#2b2629", "#8a4a4e", "#fff0ef", ["#c8262c", "#ff8d86", "#0b0b0d"]], ["teal", "CYBER TEAL", "Electric teal, carbon", "#0f4443", "#2a8582", "#e4fffc", ["#168c8c", "#4ff0e4", "#03100f"]]];
const SLIDERS = { // key: label, min, max, step, default, how to show it, where
  glow: ["GLOW", 0, 1.5, .01, .78, v => Math.round(v / 1.5 * 100) + "%", "looks"], clear: ["PANEL TRANSPARENCY", 0, .8, .01, .38, v => Math.round(v * 100) + "%", "looks"],
  density: ["PARTICLE DENSITY", 0, 1, .01, .9, v => Math.round(v * 100) + "%", "looks"], depth: ["HOLOGRAM DEPTH", 0, 1, .01, .65, v => Math.round(v * 100) + "%", "looks"], hue: ["COLOUR SHIFT", 0, 360, 1, 0, v => v + "°", "looks"],
  rate: ["SPEAKING SPEED", .7, 1.6, .05, 1.05, v => v.toFixed(2) + "×", "manner"], pause: ["WAIT BEFORE ANSWERING", .6, 2.5, .1, 1.1, v => v.toFixed(1) + " s", "manner"], quiet: ["KEEP LISTENING FOR", 4, 60, 1, 9, v => v + " s", "manner"] };
const defaults = () => ({ theme: "", font: "0", ...Object.fromEntries(Object.entries(SLIDERS).map(([k, s]) => [k, s[4]])) });
let ui = defaults();
try { const saved = JSON.parse(store.get("ui") || "{}"); for (const k in ui) if (typeof saved[k] === typeof ui[k]) ui[k] = saved[k]; } catch { /* use the defaults */ }
for (const [k, [name, min, max, step, , , where]] of Object.entries(SLIDERS)) {
  const l = document.createElement("label"), i = document.createElement("input"); l.innerHTML = `${name} <b id="v-${k}"></b>`; i.type = "range"; Object.assign(i, { min, max, step, id: "r-" + k });
  i.oninput = () => { ui[k] = +i.value; look(); }; l.append(i); $(where).append(l);
}
for (const [id, name, text, bg, line, ink, dots] of THEMES) {
  const b = document.createElement("button"); b.role = "radio"; b.dataset.theme_ = id; b.style = `--tb:${bg};--tl:${line};--tt:${ink}`; b.innerHTML = `<b>${name}</b><small>${text}</small>` + dots.map(d => `<i style="background:${d}"></i>`).join("");
  b.onclick = () => { ui.theme = id; look(); }; $("themes").append(b);
}
function look() {
  const root = document.documentElement, s = root.style; root.dataset.theme = ui.theme;
  s.setProperty("--glow", ui.glow); s.setProperty("--alpha", 1 - ui.clear); s.setProperty("--hue", ui.hue + "deg"); if (!ui.hue) s.filter = "none"; else s.filter = "";
  s.setProperty("--font", ['Bahnschrift,"Segoe UI",sans-serif', '"Segoe UI",sans-serif', "Consolas,monospace"][ui.font]); s.setProperty("--stretch", ui.font === "0" ? "80%" : "100%");
  for (const [k, v] of Object.entries(SLIDERS)) { $("r-" + k).value = ui[k]; $("v-" + k).textContent = v[5](ui[k]); }
  $("font").value = ui.font; document.querySelectorAll("#themes button").forEach(b => b.ariaChecked = b.dataset.theme_ === ui.theme);
  Core.look(ui); charts(); store.set("ui", JSON.stringify(ui));
}
$("font").onchange = e => { ui.font = e.target.value; look(); };
$("reset").onclick = () => { ui = defaults(); look(); };

/* ---- readings ---- */
const cpu = [], mem = [];
function charts() { Core.chart("c-cpu", cpu, 100); Core.chart("c-mem", mem, 100); Core.chart("c-rep", replies); }
function reading(e) { cpu.push(e.cpu); mem.push(e.memory); if (cpu.length > 60) { cpu.shift(); mem.shift(); } $("m-cpu").textContent = e.cpu + "%"; $("m-mem").textContent = e.memory + "%"; charts(); }
function firstWords() { if (!asked) return; const s = (Date.now() - asked) / 1000; asked = 0; replies.push(s); replies = replies.slice(-20); $("n-reply").textContent = $("m-rep").textContent = s.toFixed(1) + " s"; charts(); }
function event(name) { $("stream").prepend(new Date().toLocaleTimeString("en-GB") + "  " + name + "\n"); while ($("stream").childNodes.length > 40) $("stream").lastChild.remove(); }
function tick() { $("clock").textContent = new Date().toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).toUpperCase(); $("s-net").textContent = navigator.onLine ? "ONLINE" : "OFFLINE"; }
tick(); setInterval(tick, 5000); addEventListener("resize", charts);
navigator.getBattery?.().then(b => { const f = () => $("s-power").textContent = Math.round(b.level * 100) + "%" + (b.charging ? " CHARGING" : ""); f(); b.onlevelchange = b.onchargingchange = f; }).catch(() => {});
$("dots").textContent = "●".repeat(8);

function add(cls, text = "") { const d = document.createElement("div"); d.className = cls; d.textContent = text; log.append(d); log.parentElement.scrollTop = log.scrollHeight; return d; }
function say(text) { caption = text; $("status").textContent = text; }
function paint() {
  const s = approvals ? "waiting" : speaking ? "speaking" : busy ? "thinking" : listening ? "listening" : "idle";
  document.body.dataset.state = s; Core.setState(s);
  $("corestate").textContent = { waiting: "AWAITING APPROVAL", speaking: "SPEAKING", thinking: "THINKING", listening: "LISTENING", idle: "STANDBY" }[s];
  $("s-state").textContent = lost ? "DISCONNECTED" : "ONLINE";
  if (s !== "speaking" && !heard) say({ waiting: "Awaiting your approval, " + sir, thinking: "Working on it", listening: "Listening", idle: wakeOn && wakeOk ? "Say “Hey Jarvis”, or click the core" : "Click the core and talk, or type below" }[s]);
  $("t-speech").textContent = always ? "ALWAYS ON" : wakeOn ? wakeOk ? "HEY JARVIS READY" : "STARTING" : "WAKE WORD OFF";
  $("wake").setAttribute("aria-pressed", wakeOn); $("always").setAttribute("aria-pressed", always); $("mute").setAttribute("aria-pressed", muted);
  const now = s + document.hasFocus();
  if (now !== lastState && !closed) { if (!lastState.startsWith(s)) event(s); lastState = now; api("state", { state: s, focused: document.hasFocus() }).catch(() => { lastState = ""; }); }
}
onfocus = onblur = () => setTimeout(paint, 50);

/* ---- speaking ---- */
const synth = window.speechSynthesis; let said = []; // what Jarvis recently said aloud, to recognise its echo
function voices() {
  const vs = synth.getVoices().filter(v => v.lang.startsWith("en")), want = store.get("voice");
  $("voice").replaceChildren(...vs.map(v => new Option(v.name.replace("Microsoft ", "").split(" - ")[0] + " (" + v.lang + ")", v.name)));
  const pick = vs.find(v => v.name === want) || vs.find(v => /Ryan/.test(v.name)) || vs.find(v => v.lang === "en-GB") || vs[0]; if (pick) $("voice").value = pick.name;
}
synth.onvoiceschanged = voices; voices(); $("voice").onchange = e => store.set("voice", e.target.value);
function speak(text, then) {
  text = text.replace(/https?:\/\/\S+/g, "link").replace(/[*_`#>|]/g, "").trim();
  if (!text || muted) { then?.(); return; }
  const u = new SpeechSynthesisUtterance(text), gen = speechGen, v = synth.getVoices().find(v => v.name === $("voice").value), mine = { text, end: Infinity };
  if (v) { u.voice = v; u.lang = v.lang; } u.rate = ui.rate;
  said.push(mine); said = said.slice(-30); speaking++; let over = false;
  u.onstart = () => { if (gen === speechGen) say(text); };
  const end = () => { if (over || gen !== speechGen) return; over = true; speaking--; mine.end = Date.now(); touch(); then?.(); paint(); };
  u.onend = u.onerror = end; setTimeout(end, 8000 + text.length * 150); // never get stuck if the voice fails
  synth.speak(u); paint();
}
function hush() { speechGen++; speaking = 0; for (const s of said) if (s.end === Infinity) s.end = Date.now(); synth.cancel(); }
function speakReady(end) {
  if (!bubble) return; const rest = bubble.textContent.slice(spoken);
  if (end) { speak(rest); spoken += rest.length; return; }
  const m = rest.match(/^[\s\S]*[.!?](?=\s)/); if (m) { speak(m[0]); spoken += m[0].length; }
}
function greet(then) {
  const h = new Date().getHours(), line = (h < 5 ? "You're up late" : h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening") + ", " + sir + ". All systems are online. How may I assist you?";
  add("m jarvis", line); speak(line, then);
}

/* ---- listening ----
   The microphone stays open through the whole conversation, also while Jarvis talks.
   echo.js removes Jarvis's own voice; anything else interrupts. */
const SR = window.SpeechRecognition || window.webkitSpeechRecognition, TAIL = 1200; // ms an echo can arrive after speech ends
let rec = null, listening = false, heard = "", queued = "", sendTimer = 0, quietTimer = 0, failures = 0;
const wanted = () => !closed && (always || session);
const spokenSince = t => said.filter(s => s.end + TAIL > t).map(s => s.text).join(" ");
function touch() { // a conversation ends after a quiet spell
  clearTimeout(quietTimer);
  if (session) quietTimer = setTimeout(() => { if (busy || speaking || approvals || heard || queued) touch(); else { session = false; mind(); } }, ui.quiet * 1000);
}
function converse() { session = true; touch(); mind(); }
function mind() { if (wanted()) start(); else shut(); paint(); }
function shut() { if (rec) { const r = rec; rec = null; r.onend = r.onresult = r.onerror = null; r.abort(); } listening = false; heard = ""; clearTimeout(sendTimer); }
function start() {
  if (rec) return;
  if (!SR) { micFailed("not available in this browser"); return; }
  const r = rec = new SR(), began = new Map(); let failed = "";
  r.lang = "en-US"; r.interimResults = r.continuous = true;
  r.onresult = e => { failures = 0; for (let i = e.resultIndex; i < e.results.length; i++) { if (!began.has(i)) began.set(i, Date.now()); hear(e.results[i][0].transcript, e.results[i].isFinal, spokenSince(began.get(i))); } };
  r.onerror = e => { failed = e.error; };
  r.onend = () => {
    if (rec !== r) return; rec = null; listening = false;
    if (failed && failed !== "no-speech" && failed !== "aborted" && (failed === "not-allowed" || ++failures > 4)) { micFailed(failed); return; }
    setTimeout(mind, 200 + failures * 800); paint();
  };
  try { r.start(); listening = true; } catch (err) { rec = null; micFailed(err.message); }
}
function micFailed(why) {
  session = false; shut(); if (always) { always = false; api("always", { on: false }).catch(() => {}); }
  add("m error", why === "not-allowed" ? "Microphone access is blocked. Allow it for this window, then try again." : "Listening stopped (" + why + "). You can still type."); show("chat"); paint();
}
function hear(text, final, spokenText) {
  if (speaking && Echo.interrupts(text, spokenText)) { // talked over: be quiet at once
    hush(); silent = true; event("interrupted by you"); if (busy && !approvals) api("interrupt").catch(() => {}); paint();
  }
  const mine = Echo.clean(text, spokenText); if (!mine) return;
  touch(); clearTimeout(sendTimer);
  if (!speaking) say((heard + " " + mine).trim());
  if (final) {
    if ((busy || speaking || silent) && Echo.isStop(mine)) { heard = queued = ""; hush(); silent = true; if (busy) api("interrupt").catch(() => {}); paint(); return; }
    if (speaking) return; // a stray word that was not clear enough to interrupt
    heard = (heard + " " + mine).trim();
  }
  if (heard) sendTimer = setTimeout(flush, ui.pause * 1000);
}
function flush() {
  const t = heard.replace(/^\s*(hey|hi|ok|okay)?[\s,]*jarvis[\s,.!?]*/i, "").trim(); heard = "";
  if (!t) { paint(); return; }
  if (busy) { queued = (queued + " " + t).trim(); say("Next: " + queued); return; }
  send(t);
}
const acks = ["Yes, ", "At your service, ", "I'm here, "];
function called() {
  hush(); silent = true; converse();
  if (approvals) { speak("I still need your approval on screen, " + sir + "."); return; }
  if (busy) api("interrupt").catch(() => {});
  speak(acks[Math.floor(Math.random() * acks.length)] + sir + ".");
}

/* ---- actions ---- */
async function send(t) {
  t = t.trim(); if (!t) return;
  if (busy) { say("Still working on the last request. Press Stop to cancel it."); return; }
  hush(); silent = false; busy = true; asked = Date.now(); touch(); paint();
  try { const r = await api("say", { text: t }); if (!r.ok) throw Error("Jarvis could not take that message."); }
  catch (e) { busy = false; asked = 0; add("m error", e.message); show("chat"); paint(); }
}
function halt() { hush(); silent = true; heard = queued = ""; session = false; mind(); if (busy) api("interrupt").catch(() => {}); paint(); }
$("core").onclick = () => { if (approvals) { show("chat"); return; } if (busy || session || speaking) { halt(); return; } silent = false; converse(); };
$("stop").onclick = halt;
$("form").onsubmit = e => { e.preventDefault(); const t = $("text").value; if (!busy) $("text").value = ""; send(t); };
$("wake").onclick = () => api("wake", { on: !wakeOn });
$("always").onclick = () => { always = !always; api("always", { on: always }); mind(); };
$("mute").onclick = () => { muted = !muted; store.set("muted", muted ? "1" : "0"); if (muted) hush(); paint(); };
$("new").onclick = () => { halt(); api("new"); show("chat"); };
$("quit").onclick = async () => { closed = true; hush(); shut(); try { await api("quit"); } catch { /* already gone */ } window.close(); say("Jarvis is shut down. You can close this window."); };
$("model").onchange = e => { const m = e.target.value; e.target.value = model; api("model", { model: m }); };
$("keyform").onsubmit = e => { e.preventDefault(); const key = $("key").value; $("key").value = ""; $("keyerr").textContent = "Checking"; api("gemini_key", { key, model: keyFor }); };
$("keyno").onclick = () => $("keybox").close();
$("noteform").onsubmit = e => { e.preventDefault(); const t = $("note").value.trim(); if (t) { $("note").value = ""; api("note_add", { text: t, category: $("cat").value }); } };
$("wipe").onclick = async () => { if (confirm("Delete all saved chats with Jarvis from this PC? This cannot be undone.")) { const r = await api("clear_history"); alert(r.ok ? "Chat history deleted." : "Chat history could not be deleted."); } };

/* ---- panels filled from the app ---- */
function setModel(m) { model = m; $("model").value = m; $("s-model").textContent = $("t-model").textContent = ($("model").selectedOptions[0]?.text || m).toUpperCase(); if ($("keybox").open) $("keybox").close(); }
function row(title, text, label, go) { const d = document.createElement("div"), t = document.createElement("span"), c = document.createElement("small"), b = document.createElement("button"); d.className = "row"; c.textContent = title; t.append(c, text); b.className = "x"; b.textContent = "×"; b.title = b.ariaLabel = label; b.onclick = go; d.append(t, b); return d; }
function notes(items) { $("notes").replaceChildren(...items.map(n => row(n.category, n.text, "Delete note", () => api("note_remove", { id: n.id })))); if (!items.length) $("notes").textContent = "No notes yet. Tell Jarvis about your work and preferences."; $("n-notes").textContent = items.length; $("t-notes").textContent = items.length + (items.length === 1 ? " NOTE" : " NOTES"); }
function tasks(items) { $("tasks").replaceChildren(...items.map(k => row("Now: " + k.step, k.goal.slice(0, 300), "Stop task", () => api("task_stop", { id: k.id })))); if (!items.length) $("tasks").textContent = "Nothing is running."; }
function services(items) {
  if (!items.length) { $("t-svc").textContent = "CONNECTING"; return; }
  const on = items.filter(s => s.status === "connected"); $("t-svc").textContent = on.length + " CONNECTED";
  $("svc").replaceChildren(...[...on, ...items.filter(s => s.status !== "connected")].map(s => { const d = document.createElement("div"), ok = s.status === "connected"; d.textContent = s.name + (ok ? "" : s.status === "needs-auth" ? " (sign-in needed)" : " (" + s.status + ")"); if (!ok) d.className = "off"; return d; }));
}
function approval(e) {
  if ($("a" + e.id)) return;
  const c = add("card"), h = document.createElement("b"), dl = document.createElement("dl"); c.id = "a" + e.id; approvals++; h.textContent = "Allow “" + e.title + "” on " + e.service + "?";
  for (const [k, v] of Object.entries(e.input)) { const a = document.createElement("dt"), b = document.createElement("dd"); a.textContent = k; b.textContent = typeof v === "string" ? v : JSON.stringify(v, null, 2); dl.append(a, b); }
  c.append(h, dl);
  for (const [label, allow] of [["ALLOW ONCE", true], ["DON’T ALLOW", false]]) { const b = document.createElement("button"); b.textContent = label; if (allow) b.className = "primary"; b.onclick = () => { c.querySelectorAll("button").forEach(x => x.disabled = true); api("approve", { id: e.id, allow }); }; c.append(b); }
  show("chat"); speak("I need your approval on screen, " + sir + "."); paint();
}
function taskDone(e) {
  add("m jarvis", (e.ok ? "Task finished: " : "Task failed: ") + e.goal + "\n\n" + e.result);
  const first = (e.result.match(/^[\s\S]*?[.!?](?=\s|$)/) || [e.result])[0].slice(0, 300);
  const tell = () => { if (busy || speaking || heard) setTimeout(tell, 1500); else { converse(); speak("Excuse me, " + sir + ". Your background task has " + (e.ok ? "finished. " : "run into a problem. ") + first); } }; tell();
}

/* ---- events from the app ---- */
let lost = false;
const handlers = {
  hello(e) {
    sir = e.call_me; busy = e.busy; wakeOn = e.wake_on; wakeOk = e.wake_ok; always = e.always;
    $("model").replaceChildren(...Object.entries(e.models).map(([k, v]) => new Option(v, k))); setModel(e.model);
    $("cat").replaceChildren(...e.categories.map(c => new Option(c))); notes(e.profile); tasks(e.tasks); services(e.services); mind(); e.approvals.forEach(approval);
    if (!greeted) { greeted = true; if (!e.approvals.length && !busy) setTimeout(() => greet(e.called ? converse : null), synth.getVoices().length ? 100 : 900); }
  },
  wake: called,
  wake_status(e) { wakeOn = e.wake_on; wakeOk = e.wake_ok; },
  user(e) { bubble = null; busy = true; add("m user", e.text); $("n-msgs").textContent = ++messages; },
  text(e) { firstWords(); if (!bubble) { bubble = add("m jarvis"); spoken = 0; } bubble.textContent += e.text; log.parentElement.scrollTop = log.scrollHeight; if (!silent) speakReady(false); },
  block_end() { if (!silent) speakReady(true); bubble = null; },
  tool(e) { add("tool", "• " + e.name); event(e.name); },
  approval,
  approval_done(e) { const c = $("a" + e.id); if (c && !c.dataset.done) { c.dataset.done = 1; c.querySelectorAll("button").forEach(b => b.remove()); c.append(e.allowed ? "Allowed" : "Not allowed"); approvals = Math.max(0, approvals - 1); } },
  done(e) { busy = false; asked = 0; if (e.error) { add("m error", e.error); show("chat"); } touch(); if (queued) { const q = queued; queued = ""; send(q); } },
  cleared() { log.replaceChildren(); busy = false; approvals = 0; bubble = null; },
  error(e) { busy = false; approvals = 0; log.querySelectorAll(".card button").forEach(b => b.remove()); add("m error", e.text); show("chat"); },
  services(e) { services(e.items); }, profile(e) { notes(e.items); }, tasks(e) { tasks(e.items); }, stats: reading, task_done: taskDone,
  model(e) { setModel(e.model); busy = false; add("tool", "Now using " + $("model").selectedOptions[0].text); },
  need_key(e) { keyFor = e.model; $("keyerr").textContent = e.error || ""; if (!$("keybox").open) $("keybox").showModal(); },
};
look(); show("chat"); paint();
const es = new EventSource("/events?token=" + TOKEN);
es.onerror = () => { if (!lost && !closed) { lost = true; add("m error", "Connection to Jarvis lost. Close this window and open Jarvis again."); paint(); } };
es.onopen = () => { lost = false; lastState = ""; };
es.onmessage = ({ data }) => { const e = JSON.parse(data); handlers[e.type]?.(e); if (e.type !== "stats") paint(); };

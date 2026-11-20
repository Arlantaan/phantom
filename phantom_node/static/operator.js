// PHANTOM station console: takes queued questions from this node and answers them with Firebase AI Logic
// hybrid inference (ai.js). Local AI first (Gemini Nano in Chrome, on this machine), the cloud (Gemini) only
// as the fallback. Uplink cut -> local only. Neither available -> the question waits in the queue.

import { createAI } from "./ai.js";
import { esc, md } from "./md.js";
import { mapFacts } from "./mapfacts.js";

const $ = (s) => document.querySelector(s);

// A station uses an App Check debug token registered in the Firebase console, kept in appcheck-debug.local.js
// (git-ignored, served to the operator's machine only).
let debugToken = null;
try { debugToken = (await import("./appcheck-debug.local.js")).APP_CHECK_DEBUG_TOKEN || null; } catch {}
const ai = await createAI({ debugToken });
debugToken = ai.debugToken;
const { cloudModel, rcFrom } = ai;

const state = { uplink: true, auto: true, busy: false, device: "checking", photoLocal: false, events: [], failures: 0, retryAt: 0 };

// --- on-device model (Gemini Nano in Chrome) ---------------------------------------------------

async function checkDevice() {
  // Can this station's Nano read photos too? If not, offline photo questions wait instead of blocking the queue.
  Object.assign(state, await ai.deviceStatus());
  render();
}

// Chrome includes Gemini Nano but only downloads it after someone clicks on the page. No button: the first
// click or key press anywhere starts the download, if this machine doesn't have the model yet.
async function fetchLocalModel() {
  if (state.device !== "downloadable") return;
  state.device = "downloading"; state.dlPct = 0; render();
  note("Downloading local AI (Gemini Nano). The cloud answers meanwhile.", "warn");
  try { await ai.downloadLocal((p) => { state.dlPct = Math.round(p * 100); render(); }); }
  catch (e) { note(`Local AI download: ${e.message}`, "bad"); }
  await checkDevice();
}
for (const ev of ["pointerdown", "keydown"]) addEventListener(ev, () => { fetchLocalModel(); ai.fetchPending(); }, { capture: true });

// Wake Lock: a sleeping laptop is a dead station. Keep the screen (and the station) awake while this console
// is open; take the lock again whenever the tab comes back into view.
async function stayAwake() {
  if (!("wakeLock" in navigator) || document.visibilityState !== "visible") return;
  try { (await navigator.wakeLock.request("screen")).addEventListener("release", () => setTimeout(stayAwake, 1000)); }
  catch {}
}
stayAwake();

// --- Prepare for offline: download every local model and language pack, while online -----------------
// Chrome downloads these only after a click, and lets each click start only ONE translator download. So the
// first click fetches the models and the first language pack; every further click fetches the next missing
// pack, and the button counts down until everything is ready.
const OFFLINE_LANGS = { zh: "Chinese", ar: "Arabic", fr: "French", es: "Spanish", hi: "Hindi", ja: "Japanese",
  ko: "Korean", pt: "Portuguese", ru: "Russian", tr: "Turkish", de: "German", it: "Italian", th: "Thai", vi: "Vietnamese" };
const langName = (c) => (c === "en" ? "English" : OFFLINE_LANGS[c] || c);
let packsLeft = [];          // [from, to] translator directions not on this machine yet
let modelsDone = false;      // Nano's photo/voice parts, detector and summarizer are ready
let downloading = 0;

async function refreshPacks() {
  const ready = async (f) => { try { return (await f()) === "available"; } catch { return true; } };   // missing API: nothing to fetch
  modelsDone = (await Promise.all([
    ready(() => LanguageModel.availability({ expectedInputs: [{ type: "image" }] })),
    ready(() => LanguageModel.availability({ expectedInputs: [{ type: "audio" }] })),
    ready(() => LanguageDetector.availability()),
    ready(() => Summarizer.availability()),
  ])).every(Boolean);
  if (!("Translator" in self)) { packsLeft = []; return showPrepare(); }
  const dirs = Object.keys(OFFLINE_LANGS).flatMap((c) => [["en", c], [c, "en"]]);
  const states = await Promise.all(dirs.map(([s, t]) =>
    Translator.availability({ sourceLanguage: s, targetLanguage: t }).catch(() => "unavailable")));
  packsLeft = dirs.filter((_, i) => states[i] === "downloadable");
  showPrepare();
}
function showPrepare() {
  const btn = $("#prepare-offline"), left = packsLeft.length + (modelsDone ? 0 : 1);
  btn.disabled = false;
  btn.textContent = left === 0 && !downloading ? "Ready offline ✓" : downloading ? `Downloading… · ${left} left` : `Prepare for offline · ${left} left`;
}
const watch = (name) => ({ monitor(m) { let last = -1; m.addEventListener("downloadprogress", (e) => {
  const pct = Math.round(e.loaded * 100); if (pct >= last + 25) { last = pct; note(`${name}: downloading ${pct}%`); } }); } });
function track(name, promise) {
  downloading++; showPrepare();
  return promise.then((x) => { (Array.isArray(x) ? x : [x]).forEach((o) => { try { o?.destroy?.(); } catch {} });
                              note(`✓ ${name}: ready offline`, "good"); return true; },
                      (e) => { note(`✗ ${name}: ${String(e?.message || e).slice(0, 90)}`, "bad"); return false; })
    .finally(() => { downloading--; refreshPacks(); });
}

// The map of where this station stands: the laptop's location (Chrome asks once), then the station cuts the
// offline map around it (streets, buildings, nearby places). Phones get it over Wi-Fi Direct.
let mapAsked = false;
function prepareMapHere() {
  if (mapAsked || !navigator.geolocation) return;
  mapAsked = true;
  navigator.geolocation.getCurrentPosition(async (p) => {
    const { latitude: lat, longitude: lon, accuracy: acc } = p.coords;
    try {
      const s = await (await fetch("/node/map/prepare", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ lat, lon, acc: Math.min(acc, 100000) }) })).json();
      note(s.state === "preparing" ? "Map: preparing the offline map around this station (1-2 minutes)…" : "Map: this station's area is ready offline ✓",
           s.state === "preparing" ? "warn" : "good");
    } catch { note("Map: couldn't start preparing the map.", "bad"); }
  }, () => { mapAsked = false; note("Map: allow location for this page so the station can prepare the map of where it is.", "warn"); },
  { enableHighAccuracy: true, timeout: 20000 });
}

$("#prepare-offline").addEventListener("click", () => {
  if (!navigator.onLine) { note("Connect this laptop to the internet once, then press Prepare for offline.", "warn"); return; }
  prepareMapHere();
  if (!modelsDone) {   // the models: one click starts them all
    const jobs = [];
    if ("LanguageModel" in self) {
      jobs.push(track("Local AI: photos", LanguageModel.create({ expectedInputs: [{ type: "image" }], ...watch("Local AI: photos") })));
      jobs.push(track("Local AI: voice", LanguageModel.create({ expectedInputs: [{ type: "audio" }], ...watch("Local AI: voice") })));
    }
    if ("LanguageDetector" in self) jobs.push(track("Language detector", LanguageDetector.create(watch("Language detector"))));
    if ("Summarizer" in self) jobs.push(track("Summarizer", Summarizer.create({ type: "key-points", length: "short", format: "plain-text", ...watch("Summarizer") })));
    Promise.all(jobs).then((r) => { modelsDone = r.every(Boolean); showPrepare(); });
  }
  const next = packsLeft.shift();   // the language packs: one per click (Chrome's rule)
  if (next) {
    const [s, t] = next, name = `Translator ${langName(s)} → ${langName(t)}`;
    track(name, Translator.create({ sourceLanguage: s, targetLanguage: t, ...watch(name) }));
    note(`${packsLeft.length} language pack(s) left after this one: click again for the next.`, "warn");
  }
  showPrepare();
});
refreshPacks();
document.addEventListener("visibilitychange", stayAwake);

// --- App Check status -----------------------------------------------------------------------------

state.appcheck = "checking";
async function checkAppCheck() { state.appcheck = await ai.appCheckStatus(); render(); }
$("#appcheck-copy").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText(debugToken); note("Debug token copied. Add it in Firebase console → App Check → Apps → Manage debug tokens.", "good"); }
  catch { prompt("Debug token for Firebase console → App Check:", debugToken); }
});
addEventListener("online", checkAppCheck);

// --- uplink -------------------------------------------------------------------------------------

const uplinkUp = () => state.uplink && navigator.onLine;
$("#uplink").addEventListener("change", (e) => { state.uplink = e.target.checked;
  fetch("/node/uplink", { method: "POST", headers: { "Content-Type": "application/json" },
                          body: JSON.stringify({ on: state.uplink }) });   // one switch for every tab
  state.failures = 0; state.retryAt = 0; note(
  state.uplink ? "Uplink restored: queued questions can go to the cloud." : "Uplink cut: this node is now offline.",
  state.uplink ? "good" : "warn"); render(); });
$("#auto").addEventListener("change", (e) => { state.auto = e.target.checked; render();
  fetch("/node/auto", { method: "POST", headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ on: state.auto }) }); });   // one switch for every tab
addEventListener("online", render); addEventListener("offline", render);

// --- worker -------------------------------------------------------------------------------------

async function jobPhoto(job) {
  const r = await fetch(`/node/jobs/${job.id}/image`);
  if (!r.ok) throw new Error("the photo is no longer on this station");
  const blob = await r.blob();
  const mimeType = blob.type === "image/png" ? "image/png" : "image/jpeg";   // Nano takes JPEG and PNG only
  const data = await new Promise((res, rej) => {
    const fr = new FileReader();
    fr.onload = () => res(String(fr.result).split(",", 2)[1]);
    fr.onerror = rej; fr.readAsDataURL(blob);
  });
  return { mimeType, data };
}

// This station's own map, for "where is…" questions.
let stationMap = null;
fetch("/v1/map").then((r) => (r.ok ? r.json() : null)).then((m) => { stationMap = m; }).catch(() => {});

async function answer(job) {
  // Stream the words to phones as they are written: at most ~4 updates a second, the last one always sent.
  let sentAt = 0, pending = null, timer = null;
  const push = (text) => {
    pending = text;
    const send = () => { timer = null; sentAt = Date.now();
      fetch(`/node/jobs/${job.id}/partial`, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: pending }) }).catch(() => {}); };
    if (timer) return;
    const wait = Math.max(0, 250 - (Date.now() - sentAt));
    if (wait === 0) send(); else timer = setTimeout(send, wait);
  };
  try {
    // "Where is…?": the station looks it up in its own map and gives Nano the facts, so it never guesses a place.
    const question = job.question + (job.image ? "" : mapFacts(stationMap, job.question));
    const a = await ai.run({ question, image: job.image ? await jobPhoto(job) : null, online: uplinkUp(), onText: push });
    clearTimeout(timer);
    if (a.stub) { state.device = "fake"; render(); }
    return { text: a.text, route: a.route, model: a.model };
  } catch (e) {
    if (e.stub) { state.device = "fake"; render(); }
    throw e;
  }
}

async function tick() {
  if (!state.auto || state.busy || Date.now() < state.retryAt) return;
  if (!uplinkUp() && state.device !== "available") return;  // nothing can answer: leave it queued
  state.busy = true;
  let job;
  try {
    const r = await fetch("/node/claim", { method: "POST", headers: { "Content-Type": "application/json" },
                                           body: JSON.stringify({ worker: "operator-chrome", on_device: !uplinkUp(),
                                                                  with_images: uplinkUp() || state.photoLocal }) });
    if (r.status !== 200) return;
    job = await r.json();
    const t0 = performance.now();
    const a = await answer(job);
    await fetch(`/node/jobs/${job.id}/answer`, { method: "POST", headers: { "Content-Type": "application/json" },
                                                 body: JSON.stringify(a) });
    state.failures = 0;
    note(`Answered ${job.id.slice(0, 8)} ${a.route === "cloud" ? "in the cloud" : "on this device"} in ` +
         `${((performance.now() - t0) / 1000).toFixed(1)} s`, a.route === "cloud" ? "cloud" : "device");
  } catch (e) {
    if (job) await fetch(`/node/jobs/${job.id}/release`, { method: "POST", headers: { "Content-Type": "application/json" },
                                                           body: JSON.stringify({ reason: String(e.message || e) }) });
    // Back off 5 s, 10 s, 20 s… up to 2 min, so a broken model doesn't flood the ledger with retries.
    state.failures += 1;
    const wait = Math.min(120, 5 * 2 ** (state.failures - 1));
    state.retryAt = Date.now() + wait * 1000;
    note(`Could not answer (retrying in ${wait} s): ${e.message || e}`, "bad");
  } finally { state.busy = false; }
}

// --- ask as a test: the same guest path a phone's browser uses ----------------------------------------

let askPhoto = null;   // base64 photo for the next test question, or null
$("#ask-attach").addEventListener("click", () => $("#ask-photo").click());
$("#ask-photo").addEventListener("change", async (e) => {
  const f = e.target.files[0];
  e.target.value = "";
  askPhoto = null;
  if (f) {
    try {
      const url = URL.createObjectURL(f);
      const img = await new Promise((res, rej) => {
        const im = new Image();
        im.onload = () => res(im); im.onerror = rej; im.src = url;
      });
      const s = Math.min(1, 1024 / Math.max(img.naturalWidth, img.naturalHeight));
      const c = document.createElement("canvas");
      c.width = Math.round(img.naturalWidth * s); c.height = Math.round(img.naturalHeight * s);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(url);
      const blob = await new Promise((res) => c.toBlob(res, "image/jpeg", 0.8));
      askPhoto = await new Promise((res, rej) => {
        const fr = new FileReader();
        fr.onload = () => res(String(fr.result).split(",", 2)[1]);
        fr.onerror = rej; fr.readAsDataURL(blob);
      });
    } catch { askPhoto = null; }
  }
  $("#ask-attach").classList.toggle("photo-on", !!askPhoto);
  $("#ask-hint").textContent = askPhoto ? "Photo attached: it will be sent with the next question."
    : "Sent as a guest question from this station, like a phone would ask.";
});
$("#ask").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = $("#q").value.trim();
  if (!q && !askPhoto) return;
  const body = { client: "station-console", q: q || "What is in this photo, and what should I know or do?" };
  if (askPhoto) body.image = askPhoto;
  try {
    const r = await fetch("/v1/guest/ask", { method: "POST", headers: { "Content-Type": "application/json" },
                                             body: JSON.stringify(body) });
    note(r.ok ? `Test question sent${askPhoto ? " with a photo" : ""}.` : `Rejected: ${(await r.json()).code || r.status}`,
         r.ok ? "good" : "bad");
  } catch { note("Could not reach this station's server.", "bad"); }
  askPhoto = null;
  $("#ask-attach").classList.remove("photo-on");
  $("#q").value = "";
  refresh();
});

// --- view ---------------------------------------------------------------------------------------

function note(text, kind = "") {
  state.events.unshift({ text, kind, at: new Date().toLocaleTimeString() });
  state.events = state.events.slice(0, 40);
  renderNotes();
}

function renderNotes() {
  $("#notes").replaceChildren(...state.events.map((e) => {
    const li = document.createElement("li");
    li.className = e.kind; li.textContent = `${e.at}  ${e.text}`;
    return li;
  }));
}

const DEVICE_LABEL = { available: "ready", downloadable: "not downloaded · click anywhere to get it", downloading: "downloading…",
                       unavailable: "not available on this machine", fake: "stub only: use Google Chrome", unsupported: "not in this browser", checking: "checking…" };

function setChip(chip, text, color) {
  const el = $(chip);
  el.querySelector("span:last-child").textContent = text;
  const dot = el.querySelector(".dot");
  dot.className = "dot" + (color === "live" ? " live" : "");
  dot.style.background = color === "live" ? "" : color;
}

function render() {
  const up = uplinkUp();
  setChip("#uplink-chip", up ? "Uplink online" : navigator.onLine ? "Uplink cut (switch)" : "Uplink offline",
          up ? "live" : "var(--warn)");
  const dl = state.device === "downloading" && state.dlPct ? `downloading ${state.dlPct}%` : null;
  setChip("#device-chip", `Local AI ${dl || DEVICE_LABEL[state.device] || state.device}`,
          state.device === "available" ? "live" : state.device === "downloading" ? "var(--warn)" : "var(--muted)");
  const ac = { verified: ["verified", "live"], rejected: ["token not accepted", "var(--bad)"],
               offline: ["offline (not needed on-device)", "var(--muted)"],
               checking: ["checking…", "var(--muted)"] }[state.appcheck] || [state.appcheck, "var(--muted)"];
  setChip("#appcheck-chip", `App Check ${(debugToken && state.appcheck === "verified" ? "debug token " : "") + ac[0]}`, ac[1]);
  $("#appcheck-copy").hidden = !(debugToken && state.appcheck === "rejected");
  $("#mode-big").innerHTML = up ? (state.device === "available"
      ? `Answering with <span class="grad-text">local AI</span>`
      : `Answering with <span class="grad-text">cloud AI</span>`)
    : state.device === "available" ? `Offline · answering <span class="grad-text">on this device</span>`
    : `Waiting · questions are <span class="grad-text">queueing</span>`;
  $("#mode").textContent = up ? (state.device === "available"
      ? "Local AI first (Gemini Nano on this station). The cloud answers only if it can't."
      : "Local AI not ready on this station yet, so the cloud answers (Gemini) meanwhile.")
    : state.device === "available" ? "No uplink: answering on this device (Gemini Nano)."
    : "No uplink and no on-device model: questions wait in the queue.";
}

const ROUTE_BADGE = { "on-device": ["device", "chip", "on-device"], cloud: ["cloud", "cloud", "cloud"],
                      cache: ["shared", "share", "shared"] };
const expanded = new Set();
let lastFeed = "";
function feedCard(j) {
  const badge = j.state === "answered"
    ? (() => { const [c, i, t] = ROUTE_BADGE[j.route] || ["muted", "chip", j.route]; return `<span class="badge ${c}"><svg class="i"><use href="#i-${i}"/></svg>${esc(t)}</span>`; })()
    : `<span class="badge warn">${esc(j.state === "queued" ? "waiting" : j.state)}</span>`;
  const photo = j.image ? `<img class="thumb" loading="lazy" src="/node/jobs/${esc(j.id)}/image" alt="Question photo">` : "";
  const when = new Date(j.received_ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  let ans = "";
  if (j.answer) {
    const open = expanded.has(j.id);
    const long = j.answer.length > 260;
    ans = `<div class="prose${long && !open ? " clamp" : ""}">${md(j.answer)}</div>` +
      (long ? `<button class="more" data-expand="${esc(j.id)}">${open ? "Show less" : "Show more"}</button>` : "");
  }
  const by = j.answer ? `<span>${esc(answeredBy(j))}</span>` : `<span>${esc(j.state === "claimed" ? "being answered…" : "waiting for AI")}</span>`;
  return `<article class="qa"><div class="me">${photo}${esc(j.question)}</div>` +
    `<div><div class="src">${badge}${by}<span>${when}</span></div>${ans}</div></article>`;
}
$("#feed").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-expand]");
  if (!b) return;
  const id = b.dataset.expand;
  if (expanded.has(id)) expanded.delete(id); else expanded.add(id);
  lastFeed = openConv + "!";   // re-render once, keeping the scroll where it is
  renderConversations();
});

// --- conversations: one per phone, like chats in a sidebar ------------------------------------------

const TEST = "web:station-console";   // questions asked from this console
let jobsCache = [];
let openConv = null;   // the `who` of the conversation on screen, or null
const whoLabel = (w) => w === TEST ? "Test chat (this station)"
  : w.startsWith("web:") ? `Phone ${w.slice(4, 12)} · web page` : `PHANTOM app ${w.slice(0, 8)}`;
const hhmm = (ms) => new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

function conversations() {
  const by = new Map();
  for (const j of jobsCache) {   // newest first
    const w = j.who || j.device;
    if (!by.has(w)) by.set(w, { who: w, items: [], last: j.received_ms, waiting: 0 });
    const c = by.get(w);
    c.items.unshift(j);   // oldest first, like a chat
    if (j.state !== "answered") c.waiting++;
  }
  return [...by.values()].sort((x, y) => y.last - x.last);
}

function openConversation(w) {
  openConv = w; lastFeed = "";
  showPage("conv");
  renderConversations();
  if (w === TEST) $("#q").focus({ preventScroll: true });
}

function renderConversations() {
  const list = conversations();
  $("#convs").innerHTML = list.map((c) =>
    `<button class="row${c.who === openConv ? " on" : ""}" data-who="${esc(c.who)}" title="${esc(whoLabel(c.who))}">` +
    `<span class="t">${esc(c.items[0].question)}</span>${c.waiting ? `<span class="dot" title="waiting"></span>` : ""}</button>`).join("") ||
    `<div class="side-empty">Phones that ask will show up here.</div>`;
  $("#recent").innerHTML = jobsCache.slice(0, 8).map((j) => {
    const badge = j.state === "answered"
      ? (() => { const [c, , t] = ROUTE_BADGE[j.route] || ["muted", "", j.route]; return `<span class="badge ${c}">${esc(t)}</span>`; })()
      : `<span class="badge warn">waiting</span>`;
    return `<button data-who="${esc(j.who || j.device)}">${badge}<span class="t">${j.image ? "📷 " : ""}${esc(j.question)}</span>` +
      `<span class="who">${esc(whoLabel(j.who || j.device).split(" · ")[0])}</span><span class="when">${hhmm(j.received_ms)}</span></button>`;
  }).join("") || `<p class="empty">No questions yet. Phones linked to this station show up here.</p>`;

  if (openConv === null) return;
  const c = list.find((x) => x.who === openConv) || { who: openConv, items: [], waiting: 0 };
  $("#conv-title").textContent = c.items[0]?.question || (openConv === TEST ? "New test chat" : "Conversation");
  $("#conv-sub").textContent = `${whoLabel(openConv)} · ${c.items.length} question${c.items.length === 1 ? "" : "s"}` +
    (c.waiting ? ` · ${c.waiting} waiting` : "");
  $("#dock").hidden = openConv !== TEST;
  const sig = openConv + JSON.stringify(c.items.map((j) => [j.id, j.state, j.route, j.answer, expanded.has(j.id)]));
  if (sig !== lastFeed) {   // only re-render when the data changed: no flicker, no lost scroll
    const grew = lastFeed.startsWith(openConv) ? false : true;
    lastFeed = sig;
    $("#feed").innerHTML = c.items.map(feedCard).join("") ||
      `<p class="empty">${openConv === TEST ? "Ask something below, as a phone would." : "No questions."}</p>`;
    if (grew || openConv === TEST) $("#scroll").scrollTop = $("#scroll").scrollHeight;
  }
}

for (const el of [$("#convs"), $("#recent")]) el.addEventListener("click", (e) => {
  const b = e.target.closest("button[data-who]");
  if (b) openConversation(b.dataset.who);
});
$("#new-test").addEventListener("click", () => openConversation(TEST));
addEventListener("phantom-page", (e) => { if (e.detail !== "conv") { openConv = null; renderConversations(); } });

async function refresh() {
  let s;
  try { s = await (await fetch("/node/state")).json(); } catch { return; }
  $("#station-name").textContent = s.name;
  if (typeof s.auto === "boolean" && s.auto !== state.auto) { state.auto = s.auto; $("#auto").checked = s.auto; }
  if (typeof s.uplink === "boolean" && s.uplink !== state.uplink) {   // another tab flipped the switch
    state.uplink = s.uplink; $("#uplink").checked = s.uplink; render();
  }
  for (const [k, v] of Object.entries(s.stats)) { const el = $(`#s-${k}`); if (el) el.textContent = v; }
  const total = (s.stats.on_device || 0) + (s.stats.cloud || 0) + (s.stats.shared || 0);
  $("#nav-waiting").textContent = s.stats.queued || "";
  $("#s-local-pct").textContent = total ? `${Math.round(100 * (s.stats.on_device || 0) / total)}%` : "";
  jobsCache = s.jobs;
  renderConversations();
  $("#ledger-ok").textContent = s.ledger_ok ? "chain verified" : "CHAIN BROKEN";
  $("#ledger-ok").className = "badge " + (s.ledger_ok ? "device" : "bad");
  $("#ledger").innerHTML = s.ledger.slice(-14).reverse().map((e) => `<li>
      <span class="n">#${e.n}</span> <b class="ev ${esc(e.event)}">${esc(e.event)}</b>
      <span class="c-muted">${esc(summary(e))}</span> <code class="h">${esc(e.hash.slice(0, 10))}</code></li>`).join("");
}

// "gemini-3.5-flash-lite via 99nySWGi" means another PHANTOM device produced the answer.
function answeredBy(j) {
  const via = / via (phone )?(\S+)$/.exec(j.model || "");
  const where = j.route === "cache" ? "an earlier answer (no repeat work)"
    : j.route === "on-device" ? "on-device AI" : "cloud AI";
  return via ? `PHANTOM device ${via[2]} (${where})` : `this node (${where})`;
}

const short = (t) => { t = String(t ?? "").replace(/https?:\/\/\S+/g, "…"); return t.length > 80 ? t.slice(0, 79) + "…" : t; };

function summary(e) {
  const d = e.data;
  return { ACCEPTED: `from ${d.device?.slice(0, 8)} seq ${d.seq}${d.via ? ` via ${d.via}` : ""}`,
           DUPLICATE: `copy of ${d.id?.slice(0, 8)}${d.via ? ` via ${d.via}` : ""}`, REJECTED: short(d.reason),
           ANSWERED: `${d.id?.slice(0, 8)} ${d.route}`, CREDIT: `+${d.units} for ${d.for?.slice(0, 8)}`,
           CACHE_HIT: `${d.id?.slice(0, 8)} shares ${d.from?.slice(0, 8)}`, JOINED: `${d.id?.slice(0, 8)} waits on ${d.leader?.slice(0, 8)}`,
           SHARED: `answer shared with ${d.with?.length}`, CLAIMED: d.id?.slice(0, 8), RELEASED: short(d.reason) }[e.event] ?? "";
}

note(rcFrom.length ? `Remote Config: ${rcFrom.join(", ")} set from the Firebase console (model ${cloudModel}).`
                   : `Remote Config: built-in settings (model ${cloudModel}).`, rcFrom.length ? "good" : "");
render(); checkDevice(); checkAppCheck(); refresh();
setInterval(refresh, 1500);
// Local first, as a rule: tell the station every few seconds what its own AI can do, so phones with mobile
// data only step in (as the cloud fallback) when this station can't answer locally or with its own cloud.
const heartbeat = () => fetch("/node/heartbeat", { method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ local: state.device === "available", cloud: uplinkUp() && state.appcheck !== "rejected" }) }).catch(() => {});
// The station's clock runs in a Web Worker. Chrome slows timers in a tab that isn't in front down to once a
// minute: the console then claimed questions once a minute ("takes centuries") and its heartbeat went quiet,
// so the station thought its own AI was gone and handed questions to phones with data. A worker's timer is
// not slowed, so the station keeps answering at full speed in any tab, behind any window.
heartbeat();
let beats = 0;
const clock = new Worker(URL.createObjectURL(new Blob(["setInterval(() => postMessage(0), 1000)"], { type: "text/javascript" })));
clock.onmessage = () => { tick(); if (++beats % 3 === 0) heartbeat(); };

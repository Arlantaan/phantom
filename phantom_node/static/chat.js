// PHANTOM chat, after the familiar AI-chat layout. Shared by the station's phone page (answers come from
// a PHANTOM station on the Wi-Fi) and the hosted web app (answers come from AI in this browser).
import { esc, md } from "./md.js";

export const icon = (id) => `<svg class="i"><use href="#i-${id}"/></svg>`;
export { esc };

const MARKUP = `
<svg width="0" height="0" style="position:absolute" aria-hidden="true">
  <symbol id="i-panel" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16"/></symbol>
  <symbol id="i-menu" viewBox="0 0 24 24"><path d="M4 8h16M4 16h10"/></symbol>
  <symbol id="i-newchat" viewBox="0 0 24 24"><path d="M21 11.5a8.5 8.5 0 0 1-12.4 7.5L3 20l1.1-5.1A8.5 8.5 0 1 1 21 11.5z"/><path d="M12 8v7M8.5 11.5h7"/></symbol>
  <symbol id="i-edit" viewBox="0 0 24 24"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></symbol>
  <symbol id="i-plus" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></symbol>
  <symbol id="i-map" viewBox="0 0 24 24"><path d="M9 4L3 6v14l6-2 6 2 6-2V4l-6 2z"/><path d="M9 4v14M15 6v14"/></symbol>
  <symbol id="i-minus" viewBox="0 0 24 24"><path d="M5 12h14"/></symbol>
  <symbol id="i-target" viewBox="0 0 24 24"><circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/></symbol>
  <symbol id="i-x" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></symbol>
  <symbol id="i-send" viewBox="0 0 24 24"><path d="M12 19V5M5 12l7-7 7 7"/></symbol>
  <symbol id="i-copy" viewBox="0 0 24 24"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></symbol>
  <symbol id="i-check" viewBox="0 0 24 24"><path d="M5 12l5 5L20 7"/></symbol>
  <symbol id="i-star" viewBox="0 0 24 24"><path d="M12 2.5l2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 17.4l-5.9 3.1 1.2-6.5L2.5 9.4l6.6-.9z"/></symbol>
  <symbol id="i-camera" viewBox="0 0 24 24"><path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z"/><circle cx="12" cy="14" r="3.5"/></symbol>
  <symbol id="i-radio" viewBox="0 0 24 24"><circle cx="12" cy="12" r="2"/><path d="M16.2 7.8a6 6 0 0 1 0 8.4M7.8 16.2a6 6 0 0 1 0-8.4M19 5a10 10 0 0 1 0 14M5 19A10 10 0 0 1 5 5"/></symbol>
  <symbol id="i-chip" viewBox="0 0 24 24"><rect x="5" y="5" width="14" height="14" rx="2"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/></symbol>
  <symbol id="i-cloud" viewBox="0 0 24 24"><path d="M17.5 19H8a5 5 0 1 1 .9-9.9A6.5 6.5 0 0 1 21 12.5 4 4 0 0 1 17.5 19z"/></symbol>
  <symbol id="i-relay" viewBox="0 0 24 24"><circle cx="5" cy="12" r="2.2"/><circle cx="19" cy="6" r="2.2"/><circle cx="19" cy="18" r="2.2"/><path d="M7 11l10-4M7 13l10 4"/></symbol>
  <symbol id="i-share" viewBox="0 0 24 24"><path d="M4 12v7a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7"/><path d="M16 6l-4-4-4 4M12 2v13"/></symbol>
  <symbol id="i-flame" viewBox="0 0 24 24"><path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.4-.5-2-1-3-1.1-2.1-.2-4 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.2.4-2.3 1-3.2.3 1.6 1.4 2.7 2.5 2.7z"/></symbol>
  <symbol id="i-lang" viewBox="0 0 24 24"><path d="M4 5h9M8.5 3v2c0 3.5-2 6.5-4.5 8M6 9.5c1.5 2.5 4 4.7 6.5 5.5"/><path d="M13 21l4.5-10L22 21M14.8 17h6.4"/></symbol>
  <symbol id="i-doc" viewBox="0 0 24 24"><path d="M6 2h8l5 5v15H6z"/><path d="M14 2v6h6M9 13h7M9 17h7"/></symbol>
  <symbol id="i-heart" viewBox="0 0 24 24"><path d="M19 14c1.5-1.5 3-3.2 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.8 0-3 .5-4.5 2-1.5-1.5-2.7-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4 3 5.5l7 7z"/></symbol>
  <symbol id="i-lock" viewBox="0 0 24 24"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></symbol>
  <symbol id="i-nosignal" viewBox="0 0 24 24"><path d="M2 20h.01M7 20v-4M12 20v-8M17 20V8M22 4 14 12M14 4l8 8"/></symbol>
  <symbol id="i-retry" viewBox="0 0 24 24"><path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/></symbol>
  <symbol id="i-down" viewBox="0 0 24 24"><path d="M12 3v12M7 10l5 5 5-5M5 21h14"/></symbol>
  <symbol id="i-qr" viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM20 14v.01M14 20h.01M17 17h4v4h-4"/></symbol>
  <symbol id="i-pin" viewBox="0 0 24 24"><path d="M12 22s7-6.2 7-12a7 7 0 0 0-14 0c0 5.8 7 12 7 12z"/><circle cx="12" cy="10" r="2.5"/></symbol>
  <symbol id="i-list" viewBox="0 0 24 24"><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/></symbol>
  <symbol id="i-mic" viewBox="0 0 24 24"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v4M8 22h8"/></symbol>
  <symbol id="i-speak" viewBox="0 0 24 24"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/></symbol>
  <symbol id="i-stop" viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12" rx="2"/></symbol>
  <symbol id="i-swap" viewBox="0 0 24 24"><path d="M7 7h13l-4-4M17 17H4l4 4"/></symbol>
  <symbol id="i-image" viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/></symbol>
</svg>

<div class="cam" id="cam" hidden role="dialog" aria-label="Take a photo">
  <video id="cam-video" autoplay playsinline muted></video>
  <div class="cam-bar">
    <button type="button" class="cam-cancel" id="cam-cancel">Cancel</button>
    <button type="button" class="cam-shoot" id="cam-shoot" aria-label="Take the photo"></button>
    <span class="cam-gap"></span>
  </div>
</div>

<div class="app" id="app">
  <button class="scrim" id="scrim" aria-label="Close menu" tabindex="-1"></button>
  <aside class="side" id="side" aria-label="Chats">
    <div class="side-top">
      <div class="brand"><img class="brand-mark" src="${new URL("./brand/icon-192.png", import.meta.url).href}" alt=""><b>PHANTOM</b></div>
      <button class="iconbtn" id="side-toggle" aria-label="Close sidebar"><svg class="i"><use href="#i-panel"/></svg></button>
    </div>
    <nav class="nav">
      <button class="row" id="new-chat"><svg class="i"><use href="#i-edit"/></svg><span class="t">New chat</span></button>
      <button class="row" data-view="source" id="nav-source"><svg class="i"><use href="#i-radio"/></svg><span class="t">Stations</span><span class="dot" id="side-dot"></span></button>
      <button class="row" data-view="speak"><svg class="i"><use href="#i-lang"/></svg><span class="t">Translator</span></button>
      <button class="row" data-view="map"><svg class="i"><use href="#i-map"/></svg><span class="t">Map</span></button>
      <button class="row" data-view="saved"><svg class="i"><use href="#i-star"/></svg><span class="t">Saved</span><span class="count" id="saved-count"></span></button>
    </nav>
    <div class="side-scroll">
      <h3>Recents</h3>
      <div class="recents" id="recents"></div>
    </div>
    <div class="me-row">
      <span class="avatar" aria-hidden="true">G</span>
      <div><b>Guest</b><small id="me-sub">No SIM · no data needed</small></div>
    </div>
  </aside>

  <div class="main empty" id="main">
    <header class="top">
      <button class="iconbtn only-narrow" id="open-side" aria-label="Open sidebar"><svg class="i"><use href="#i-menu"/></svg></button>
      <button class="iconbtn only-collapsed" id="expand-side" aria-label="Open sidebar"><svg class="i"><use href="#i-panel"/></svg></button>
      <div class="title"><img class="top-logo only-narrow" src="${new URL("./brand/icon-192.png", import.meta.url).href}" alt=""><span>PHANTOM</span><span class="badge muted" id="where">…</span></div>
      <span class="spacer"></span>
      <button class="iconbtn only-narrow" id="new-chat-top" aria-label="New chat" title="New chat"><svg class="i"><use href="#i-newchat"/></svg></button>
    </header>

    <div class="scroll" id="scroll">
      <div id="view-chat">
        <div class="greet"><h1>Ask anything. <span class="grad-text">No signal needed.</span></h1></div>
        <div class="col"><div class="thread" id="thread" aria-live="polite"></div></div>
      </div>
      <div id="view-page" hidden><div class="col page" id="page"></div></div>
      <div class="dock" id="dock">
        <div class="col">
          <div class="pill">
            <div id="photochip-wrap"></div>
            <form id="ask">
              <button type="button" class="iconbtn" id="attach" aria-label="Add a photo" title="Add a photo"><svg class="i"><use href="#i-plus"/></svg></button>
              <textarea id="q" rows="1" placeholder="Ask anything" maxlength="2000" enterkeyhint="send" aria-label="Your question"></textarea>
              <button type="button" class="iconbtn mic" id="mic" aria-label="Speak your question" title="Speak" hidden><svg class="i"><use href="#i-mic"/></svg></button>
              <button class="send" id="send" aria-label="Send" disabled><svg class="i"><use href="#i-send"/></svg></button>
            </form>
            <div class="photo-menu" id="photo-menu" hidden role="menu">
              <button type="button" role="menuitem" data-pick="camera"><svg class="i"><use href="#i-camera"/></svg>Take a photo</button>
              <button type="button" role="menuitem" data-pick="file"><svg class="i"><use href="#i-image"/></svg>Upload a photo</button>
              <button type="button" role="menuitem" data-pick="qr"><svg class="i"><use href="#i-qr"/></svg>Scan a QR code</button>
              <button type="button" role="menuitem" data-pick="location"><svg class="i"><use href="#i-pin"/></svg>Add my location</button>
              <hr>
              <button type="button" role="menuitem" data-pick="summarize"><svg class="i"><use href="#i-list"/></svg>Summarize text</button>
              <button type="button" role="menuitem" data-pick="write"><svg class="i"><use href="#i-edit"/></svg>Write a message</button>
              <button type="button" role="menuitem" data-pick="simplify"><svg class="i"><use href="#i-doc"/></svg>Make text simpler</button>
              <button type="button" role="menuitem" data-pick="proofread"><svg class="i"><use href="#i-check"/></svg>Fix my text</button>
            </div>
            <input type="file" id="photo-cam" accept="image/*" capture="environment" hidden>
            <input type="file" id="photo-file" accept="image/*" hidden>
          </div>
          <p class="fine" id="fine"></p>
        </div>
        <div class="suggest" id="suggest"></div>
      </div>
    </div>
  </div>
</div>
`;

/** An answer as plain sentences for reading aloud: no Markdown marks, list numbers become pauses. */
export const plain = (t) => String(t || "")
  .replace(/[*`]/g, "").replace(/__/g, "").replace(/(^|\s)_(\S)/g, "$1$2").replace(/(\S)_(?=[\s.,;:!?]|$)/g, "$1")
  .replace(/^\s*#+\s*/gm, "").replace(/^\s*(?:[-*•]|\d+[.)])\s+/gm, "").replace(/\n+/g, ". ").replace(/\.\s*\./g, ".");

/**
 * The browser's own voice: speech recognition (on the device where Chrome can, otherwise the browser's
 * service) and speech synthesis (the device's installed voices, which work offline).
 */
/** The language a text is written in, from its script; otherwise this device's language. */
export function langOf(text) {
  const t = String(text || "");
  const has = (re) => (t.match(re) || []).length > 3;
  if (has(/[぀-ヿ]/g)) return "ja-JP";
  if (has(/[가-힯]/g)) return "ko-KR";
  if (has(/[一-鿿]/g)) return "zh-CN";
  if (has(/[؀-ۿ]/g)) return "ar";
  if (has(/[ऀ-ॿ]/g)) return "hi-IN";
  if (has(/[฀-๿]/g)) return "th-TH";
  if (has(/[Ѐ-ӿ]/g)) return "ru-RU";
  if (has(/[֐-׿]/g)) return "he-IL";
  if (has(/[Ͱ-Ͽ]/g)) return "el-GR";
  return navigator.language || "en-US";
}

/** Languages for "Speak for me": [tag, English name, own name]. */
export const LANGS = [
  ["zh-CN", "Chinese (Mandarin)", "中文"], ["ar", "Arabic", "العربية"], ["fr-FR", "French", "Français"],
  ["es-ES", "Spanish", "Español"], ["hi-IN", "Hindi", "हिन्दी"], ["ja-JP", "Japanese", "日本語"],
  ["ko-KR", "Korean", "한국어"], ["pt-BR", "Portuguese", "Português"], ["ru-RU", "Russian", "Русский"],
  ["tr-TR", "Turkish", "Türkçe"], ["de-DE", "German", "Deutsch"], ["it-IT", "Italian", "Italiano"],
  ["sw", "Swahili", "Kiswahili"], ["th-TH", "Thai", "ไทย"], ["vi-VN", "Vietnamese", "Tiếng Việt"],
  ["en-GB", "English", "English"],
];

function webVoice() {
  const SR = self.SpeechRecognition || self.webkitSpeechRecognition;
  let rec = null;
  const v = {
    onSpokenEnd: null,
    onSpeakError: null,
    canListen: () => !!SR && self.isSecureContext,   // browsers only allow the mic on secure pages
    listen(on, lang = "", local = "processLocally" in (SR?.prototype || {})) {
      rec = new SR();
      rec.lang = lang || navigator.language || "en-US";
      rec.interimResults = true;
      rec.continuous = false;
      if (local) rec.processLocally = true;   // speech stays on this device where Chrome supports it
      let finished = false;
      rec.onresult = (e) => {
        let text = "", final = false;
        for (const r of e.results) { text += r[0].transcript; final = r.isFinal; }
        on({ type: final ? "final" : "partial", text });
      };
      rec.onerror = (e) => {
        if (local && /language-not-supported|service-not-allowed/.test(e.error)) { finished = true; v.listen(on, lang, false); return; }
        finished = true;
        on({ type: "error", text: e.error === "not-allowed" ? "Allow the microphone to talk to PHANTOM."
          : e.error === "network" ? "This browser needs the internet to hear you. Type instead, or use your keyboard's mic."
          : e.error === "no-speech" ? "Didn't catch that. Tap the mic and try again." : `Voice didn't work (${e.error}). Try again, or type.` });
      };
      rec.onend = () => { if (!finished) on({ type: "end" }); };
      rec.start();
    },
    stop() { rec?.stop(); },
    canSpeak: () => "speechSynthesis" in self,
    speak(text, lang = "") {
      speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = lang || langOf(text);
      // Use an installed voice for that language; say so if this device has none.
      const want = u.lang.slice(0, 2).toLowerCase();
      const voices = speechSynthesis.getVoices();
      const match = voices.find((x) => x.lang.toLowerCase() === u.lang.toLowerCase()) || voices.find((x) => x.lang.toLowerCase().startsWith(want));
      if (match) u.voice = match;
      else if (voices.length) v.onSpeakError?.(`This device has no ${new Intl.DisplayNames(["en"], { type: "language" }).of(want) || want} voice installed, so it may not be read correctly.`);
      u.onend = u.onerror = () => v.onSpokenEnd?.();
      speechSynthesis.speak(u);
    },
    stopSpeaking() { speechSynthesis.cancel(); },
  };
  return v;
}

/**
 * Start the chat. `transport` decides where answers come from:
 *   kind:      "station" (a PHANTOM station on this Wi-Fi) or "device" (AI in this browser)
 *   navLabel:  sidebar label for the source page ("Stations", "This device")
 *   info():    Promise<{ name }>, rejects when the source can't be reached
 *   send({ client, q, image }): Promise<{ id }> (the answer comes later, via wait) or Promise<{ answer, route, model }>
 *   wait(id):  Promise<{ state, answer, route, model }>, a long poll (station only)
 *   page(info, el): fill the source page
 *   fine:      the small line under the composer
 *   photos:    false hides the photo button (the path can't carry photos yet); default true
 * An answer may carry its own `label` (e.g. "Local AI · via LAMIN-01"), shown instead of the default.
 */
export function startChat(transport) {
  document.body.insertAdjacentHTML("afterbegin", MARKUP);
  const $ = (s) => document.querySelector(s);
  $("#nav-source .t").textContent = transport.navLabel;
  $("#fine").textContent = transport.fine;
  const photos = transport.photos !== false;
  if (!photos) $("#attach").hidden = true;

  const SUGGEST = [
    { t: "What does this sign say?", i: "camera", photo: true },
    { t: "Translate something for me", i: "lang", view: "speak" },
    { t: "Explain this ticket or form", i: "doc", photo: true },
    { t: "First aid for a burn", i: "flame" },
    { t: "Write a message to my family that I'm safe", i: "heart" },
  ].filter((x) => photos || !x.photo);
  $("#suggest").innerHTML = SUGGEST.map((x, n) => `<button data-n="${n}">${icon(x.i)}<span>${esc(x.t)}</span></button>`).join("");

  const store = {
    get(k, d) { try { const v = JSON.parse(localStorage.getItem(k)); return v ?? d; } catch { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
    del(k) { try { localStorage.removeItem(k); } catch {} },
  };
  let client = store.get("phantom-client", null);
  if (!client) { client = "p" + Math.random().toString(36).slice(2, 12); store.set("phantom-client", client); }

  // Chats: [{id, title, created, items: [{q, thumb?, id?, answer?, route?, model?, at, answeredAt?, failed?, starred?}]}]
  const CHATS_KEY = "phantom-chats";
  let chats = store.get(CHATS_KEY, null);
  if (!Array.isArray(chats)) {
    chats = [];
    const old = store.get("phantom-asks", []);   // the single-thread page stored its history here
    if (Array.isArray(old) && old.length) {
      chats.push({ id: "c" + Date.now().toString(36), title: String(old[0].q || "Earlier questions").slice(0, 40),
                   created: old[0].at || Date.now(), items: old.slice(-30) });
      store.set(CHATS_KEY, chats);
      store.del("phantom-asks");
    }
  }
  for (const c of chats) for (const a of c.items || []) if (!a.answer && !a.id) a.failed = true;   // interrupted: try again
  let currentId = store.get("phantom-current", null);
  if (!chats.some((c) => c.id === currentId)) currentId = null;   // opening the page starts a new chat
  const current = () => chats.find((c) => c.id === currentId) || null;
  let view = "chat";   // chat | source | speak | saved
  function save() {
    chats = chats.filter((c) => c.items?.length || c.id === currentId);
    while (chats.length > 30) {   // keep at most 30 chats, never the one open now
      const i = chats.findLastIndex((c) => c.id !== currentId);
      if (i < 0) break;
      chats.splice(i, 1);
    }
    for (const c of chats) c.items = (c.items || []).slice(-100);
    store.set(CHATS_KEY, chats);
    store.set("phantom-current", currentId);
  }
  function go(v) {
    if (view === "speak" && v !== "speak") stopTranslator();   // leaving the Translator stops its mic and voice
    if (view === "map" && v !== "map") { stopGps(); if (ml) { ml.remove(); ml = null; mlFor = null; hereMarker = null; } }
    view = v; closeSide(); shown = null; render(); $("#scroll").scrollTop = 0;
  }
  function newChat() { currentId = null; photo = null; renderPhoto(); save(); go("chat"); $("#q").focus({ preventScroll: true }); }

  function source(a) {
    if (a.label) {   // the transport knows best where this answer came from
      const [cls, ic] = a.route === "on-device" ? ["device", "chip"] : a.route === "cache" ? ["shared", "share"]
        : /via PHANTOM|phone/.test(a.label) && a.route === "cloud" ? ["cloud", "relay"] : ["cloud", "cloud"];
      return `<span class="badge ${cls}">${icon(ic)}${esc(a.label)}</span>`;
    }
    if (a.route === "on-device") return `<span class="badge device">${icon("chip")}On-device AI · no internet</span>`;
    if (a.route === "cache") return `<span class="badge shared">${icon("share")}Shared answer · asked before</span>`;
    if (/ via /.test(a.model || "")) return `<span class="badge cloud">${icon("relay")}Cloud AI · via a nearby PHANTOM phone</span>`;
    return `<span class="badge cloud">${icon("cloud")}Cloud AI</span>`;
  }
  const time = (ms) => new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const thumbOk = (t) => typeof t === "string" && /^data:image\/(jpeg|png);base64,/.test(t);

  let info = null;   // { name } from transport.info(), or null while finding
  let shown = null;   // what the thread shows now; null forces a redraw
  function render() {
    const items = current()?.items || [];
    const chatView = view === "chat";
    $("#view-chat").hidden = !chatView;
    $("#view-page").hidden = chatView;
    $("#dock").hidden = !chatView;
    $("#main").classList.toggle("empty", chatView && items.length === 0);
    $("#fine").hidden = items.length === 0;
    for (const b of document.querySelectorAll(".nav .row[data-view]")) b.classList.toggle("on", b.dataset.view === view);
    if (chatView) {
      const html = items.map((a, n) => {
        if (a.interp) {   // a line of a live interpreted conversation
          const them = a.interp.who === "them", say = speakingN === n;
          const bubble = `<div class="me${them ? " them" : ""}"><span class="who">${them ? `They said · ${esc(ownName(a.interp.from))}` : "You said"}</span>${esc(a.q)}</div>`;
          if (a.failed) return bubble + `<div class="ans fail">${icon("retry")}Couldn't translate that. Say it again.</div>`;
          if (!a.answer) return bubble + `<div class="ans wait"><span class="dots"><i></i><i></i><i></i></span>Translating…</div>`;
          return bubble + `<div class="ans interp" id="a${n}"><div class="src"><span class="badge ${them ? "cloud" : "device"}">${icon("speak")}` +
            `${them ? "For you" : "Said aloud"} · ${esc(ownName(a.interp.to))}</span>${a.label ? `<span>${esc(a.label)}</span>` : ""}</div>` +
            `<div class="interp-out" lang="${esc(a.interp.to)}">${esc(a.answer)}</div><div class="acts">` +
            `<button data-act="speak" data-n="${n}" class="${say ? "on-speak" : ""}" aria-label="${say ? "Stop" : "Say it again"}" title="${say ? "Stop" : "Say it again"}">${icon(say ? "stop" : "speak")}</button></div></div>`;
        }
        let reply;
        if (a.answer) reply = `<div class="ans" id="a${n}"><div class="src">${source(a)}<span>${time(a.answeredAt || a.at)}</span></div>` +
          `<div class="prose">${md(a.answer)}</div><div class="acts">` +
          `<button data-act="copy" data-n="${n}" aria-label="Copy" title="Copy">${icon("copy")}</button>` +
          (voice.canSpeak() ? `<button data-act="speak" data-n="${n}" class="${speakingN === n ? "on-speak" : ""}" aria-label="${speakingN === n ? "Stop reading" : "Read aloud"}" title="${speakingN === n ? "Stop" : "Read aloud"}">${icon(speakingN === n ? "stop" : "speak")}</button>` : "") +
          `<button data-act="star" data-n="${n}" class="${a.starred ? "on" : ""}" aria-pressed="${a.starred ? "true" : "false"}" aria-label="Save" title="${a.starred ? "Saved" : "Save"}">${icon("star")}</button></div></div>`;
        else if (a.failed) reply = `<div class="ans fail">${icon("retry")}${esc(transport.kind === "device"
          ? "No AI could answer yet. Trying again…" : "Can't reach the station. Retrying…")}</div>`;
        else if (a.partial) reply = `<div class="ans streaming"><div class="src"><span class="badge muted">Writing…</span></div>` +
          `<div class="prose">${md(a.partial)}<span class="caret"></span></div></div>`;   // the answer, as it is written
        else reply = `<div class="ans wait"><span class="dots"><i></i><i></i><i></i></span>Thinking… keep this page open.</div>`;
        const pic = thumbOk(a.thumb) ? `<img class="thumb" src="${a.thumb}" alt="Your photo">` : "";
        const label = a.toolLabel ? `<span class="who">${esc(a.toolLabel)}</span>` : "";
        return `<div class="me">${pic}${label}${esc(a.q)}</div>${reply}`;
      }).join("");
      if (html !== shown) {
        const sc = $("#scroll");
        const atBottom = sc.scrollTop + sc.clientHeight >= sc.scrollHeight - 80;
        $("#thread").innerHTML = shown = html;
        if (atBottom || items.at(-1)?.fresh) {
          sc.scrollTo({ top: sc.scrollHeight, behavior: "smooth" });
          if (items.at(-1)) delete items.at(-1).fresh;
        }
      }
    } else if (view === "speak") {
      renderTranslator();
    } else if (view === "map") {
      renderMap();
    } else if (view === "source") {
      transport.page(info, $("#page"));
    } else {
      const saved = [];
      for (const c of chats) for (const [n, a] of (c.items || []).entries()) if (a.starred && a.answer) saved.push({ c: c.id, n, a });
      $("#page").innerHTML = `<h2>Saved</h2><p class="lead">Answers you saved stay on this device, even offline.</p>` +
        (saved.length ? `<div class="list">${saved.reverse().map((s) =>
          `<button class="row" data-saved="${s.c}:${s.n}">${icon("star")}<span class="t">${esc(s.a.q)}<span class="sub">${esc(s.a.answer)}</span></span></button>`).join("")}</div>`
          : `<p class="side-empty" style="padding:0">Tap ☆ under an answer to keep it here.</p>`);
    }
    renderSide();
  }

  function renderSide() {
    $("#recents").innerHTML = chats.filter((c) => c.items?.length).map((c) =>
      `<button class="row${c.id === currentId && view === "chat" ? " on" : ""}" data-chat="${c.id}"><span class="t">${esc(c.title || "New chat")}</span></button>`).join("") ||
      `<div class="side-empty">Your chats will show here.</div>`;
    let n = 0; for (const c of chats) for (const a of c.items || []) if (a.starred && a.answer) n++;
    $("#saved-count").textContent = n || "";
    $("#side-dot").className = "dot" + (info ? " live" : "");
    $("#where").className = "badge " + (info ? "device" : "muted");
    $("#where").textContent = info ? info.name : transport.kind === "device" ? "Starting…" : "Finding station…";
    $("#me-sub").textContent = transport.kind === "app" ? "PHANTOM app · no SIM needed" : info ? (transport.kind === "device" ? "AI in this browser · works offline" : `On ${info.name} · no SIM needed`)
                                    : "No SIM · no data needed";
  }

  // sidebar: a drawer on phones, a panel you can hide on wide screens
  const narrow = () => matchMedia("(max-width: 820px)").matches;
  function openSide() { if (narrow()) $("#app").classList.add("open"); else $("#app").classList.remove("collapsed"); }
  function closeSide() { $("#app").classList.remove("open"); }
  $("#open-side").addEventListener("click", openSide);
  $("#expand-side").addEventListener("click", openSide);
  $("#side-toggle").addEventListener("click", () => { if (narrow()) closeSide(); else $("#app").classList.add("collapsed"); });
  $("#scrim").addEventListener("click", closeSide);
  addEventListener("keydown", (e) => { if (e.key === "Escape") closeSide(); });
  $("#new-chat").addEventListener("click", newChat);
  $("#new-chat-top").addEventListener("click", newChat);
  for (const b of document.querySelectorAll(".nav .row[data-view]")) b.addEventListener("click", () => go(b.dataset.view));
  $("#recents").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-chat]");
    if (!b) return;
    currentId = b.dataset.chat; save(); go("chat");
    $("#scroll").scrollTop = $("#scroll").scrollHeight;
  });
  $("#page").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-saved]");
    if (!b) return;
    const [cid, n] = b.dataset.saved.split(":");
    currentId = cid; save(); go("chat");
    requestAnimationFrame(() => document.getElementById("a" + n)?.scrollIntoView({ block: "center" }));
  });
  $("#thread").addEventListener("click", async (e) => {
    const b = e.target.closest("button[data-act]");
    if (!b) return;
    const a = current()?.items[+b.dataset.n];
    if (!a?.answer) return;
    if (b.dataset.act === "copy") {
      try { await navigator.clipboard.writeText(a.answer); }
      catch {   // clipboard blocked: select the text so the user can copy it by hand
        const r = document.createRange();
        r.selectNodeContents(b.closest(".ans").querySelector(".prose"));
        getSelection().removeAllRanges(); getSelection().addRange(r);
        return;
      }
      b.innerHTML = icon("check");
      setTimeout(() => { shown = null; render(); }, 1200);
    } else if (b.dataset.act === "speak") {
      const n = +b.dataset.n;
      if (speakingN === n) { voice.stopSpeaking(); speakingN = null; }
      else { voice.speak(plain(a.answer), a.interp?.to || langOf(a.answer)); speakingN = n; }
      shown = null; render();
    } else {
      a.starred = !a.starred; save(); render();
    }
  });

  // --- photos: shrink first, so a photo question stays small on slow links ---
  const PHOTO_Q = "What is in this photo, and what should I know or do?";
  let photo = null;   // {send: base64 JPEG, thumb: small data URL for the chat}
  function shrink(img, maxSide, quality) {
    const s = Math.min(1, maxSide / Math.max(img.naturalWidth, img.naturalHeight));
    const c = document.createElement("canvas");
    c.width = Math.round(img.naturalWidth * s); c.height = Math.round(img.naturalHeight * s);
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    return new Promise((res) => c.toBlob(res, "image/jpeg", quality));
  }
  const blobB64 = (b) => new Promise((res, rej) => {
    const r = new FileReader();
    r.onload = () => res(String(r.result).split(",", 2)[1]);
    r.onerror = rej; r.readAsDataURL(b);
  });
  // + opens a small menu: take a photo, or upload one.
  //   Take a photo: a phone (browser or the app) opens its own camera. A laptop opens a live camera view
  //   here, because desktop browsers ignore the "use the camera" hint and would only show files.
  //   Upload a photo: the gallery or files.
  const menu = $("#photo-menu");
  const touch = matchMedia("(pointer: coarse)").matches;
  const closeMenu = () => { menu.hidden = true; };
  $("#attach").addEventListener("click", (e) => { e.stopPropagation(); menu.hidden = !menu.hidden; });
  addEventListener("click", (e) => { if (!menu.hidden && !menu.contains(e.target)) closeMenu(); });
  addEventListener("keydown", (e) => { if (e.key === "Escape") { closeMenu(); closeCamera(); } });
  menu.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-pick]");
    if (!b) return;
    closeMenu();
    const pick = b.dataset.pick;
    if (pick === "file") $("#photo-file").click();
    else if (pick === "camera") takePhoto();
    else if (pick === "qr") { scanning = true; takePhoto(); }
    else if (pick === "location") addLocation();
    else setTool(pick);
  });

  // --- tools: Chrome's built-in AI (Translator, Summarizer) and Gemini Nano, all offline ----------------
  // A tool is asked for with a marker the station (or this browser) understands: "[[summarize]] text".
  const TOOLS = {
    summarize: { label: "Summarize", hint: "Paste the text to summarize…" },
    write: { label: "Write a message", hint: "Say what the message should say…" },
    simplify: { label: "Make simpler", hint: "Paste the text to make simpler…" },
    proofread: { label: "Fix my text", hint: "Paste or type the text to fix…" },
  };
  let tool = null;
  function setTool(t) { tool = TOOLS[t] ? t : null; renderTool(); $("#q").focus({ preventScroll: true }); }
  function renderTool() {
    let chip = $("#toolchip");
    if (!chip) { chip = document.createElement("div"); chip.id = "toolchip"; $("#photochip-wrap").after(chip); }
    chip.innerHTML = tool ? `<span class="photochip toolchip">${esc(TOOLS[tool].label)}<button type="button" id="untool" aria-label="Cancel">${icon("x")}</button></span>` : "";
    $("#untool")?.addEventListener("click", () => setTool(null));
    $("#q").placeholder = tool ? TOOLS[tool].hint : "Ask anything";
  }

  // QR codes: read from a photo with a small offline reader bundled with PHANTOM (no internet, no Google).
  let scanning = false;
  async function readQR(file) {
    if (!self.jsQR) await new Promise((ok, no) => {
      const s = document.createElement("script");
      s.src = new URL("./vendor/jsQR.js", import.meta.url).href; s.onload = ok; s.onerror = no;
      document.head.appendChild(s);
    });
    const url = URL.createObjectURL(file);
    const img = await new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = url; });
    const sc = Math.min(1, 1200 / Math.max(img.naturalWidth, img.naturalHeight));
    const c = document.createElement("canvas");
    c.width = Math.round(img.naturalWidth * sc); c.height = Math.round(img.naturalHeight * sc);
    const g = c.getContext("2d"); g.drawImage(img, 0, 0, c.width, c.height);
    URL.revokeObjectURL(url);
    return self.jsQR(g.getImageData(0, 0, c.width, c.height).data, c.width, c.height)?.data || null;
  }
  async function scanQR(file) {
    try {
      const text = await readQR(file);
      if (!text) { voiceNote("No QR code found in that photo. Hold it closer and try again."); return; }
      q.value = `QR code says: ${text}\nWhat is this, and what should I do with it?`; grow(); q.focus({ preventScroll: true });
    } catch { voiceNote("Couldn't read that photo."); }
  }

  // Location: GPS works with no internet. The coordinates go into the message, e.g. for family or rescuers.
  function addLocation() {
    if (!navigator.geolocation) { voiceNote("This device can't share its location."); return; }
    voiceNote("Finding your location…");
    navigator.geolocation.getCurrentPosition((p) => {
      const { latitude: la, longitude: lo, accuracy } = p.coords;
      const line = `📍 My location: ${la.toFixed(5)}, ${lo.toFixed(5)} (±${Math.round(accuracy)} m) https://maps.google.com/?q=${la.toFixed(5)},${lo.toFixed(5)}`;
      q.value = q.value.trim() ? `${q.value.trim()}\n${line}` : line; grow(); voiceNote("");
    }, (e) => voiceNote(e.code === 1 ? "Allow location for PHANTOM to add where you are." : "Couldn't get a GPS fix. Try near a window."),
    { enableHighAccuracy: true, timeout: 20000, maximumAge: 60000 });
  }
  function takePhoto() {
    if (touch || !navigator.mediaDevices?.getUserMedia) $("#photo-cam").click();
    else openCamera();
  }

  let stream = null;
  async function openCamera() {
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: { ideal: 1280 } }, audio: false });
    } catch { $("#photo-cam").click(); return; }   // no camera, or not allowed: fall back to the picker
    $("#cam-video").srcObject = stream;
    $("#cam").hidden = false;
  }
  function closeCamera() {
    stream?.getTracks().forEach((t) => t.stop()); stream = null;
    $("#cam-video").srcObject = null;
    $("#cam").hidden = true;
  }
  $("#cam-cancel").addEventListener("click", closeCamera);
  $("#cam-shoot").addEventListener("click", () => {
    const v = $("#cam-video");
    if (!v.videoWidth) return;
    const c = document.createElement("canvas");
    c.width = v.videoWidth; c.height = v.videoHeight;
    c.getContext("2d").drawImage(v, 0, 0);
    closeCamera();
    c.toBlob((b) => b && usePhoto(b), "image/jpeg", 0.9);
  });

  for (const id of ["#photo-cam", "#photo-file"]) $(id).addEventListener("change", (e) => {
    const f = e.target.files[0];
    e.target.value = "";
    if (f) usePhoto(f);
  });
  async function usePhoto(f) {
    if (scanning) { scanning = false; return scanQR(f); }   // "Scan a QR code": read it, don't attach it
    try {
      const url = URL.createObjectURL(f);
      const img = await new Promise((res, rej) => {
        const im = new Image();
        im.onload = () => res(im); im.onerror = rej; im.src = url;
      });
      const [full, small] = await Promise.all([shrink(img, 1024, 0.8), shrink(img, 320, 0.6)]);
      URL.revokeObjectURL(url);
      photo = { send: await blobB64(full), thumb: `data:image/jpeg;base64,${await blobB64(small)}` };
    } catch { photo = null; }
    renderPhoto(); grow(); $("#q").focus({ preventScroll: true });
  }
  function renderPhoto() {
    $("#photochip-wrap").innerHTML = photo && thumbOk(photo.thumb)
      ? `<span class="photochip"><img src="${photo.thumb}" alt="">Photo added<button type="button" id="unphoto" aria-label="Remove photo">${icon("x")}</button></span>` : "";
    $("#unphoto")?.addEventListener("click", () => { photo = null; renderPhoto(); grow(); });
  }

  // --- voice: speak a question, hear an answer ------------------------------------------------------
  // Speech becomes text on the device that hears it, so only text travels. The transport may bring its own
  // voice (the Android app uses the phone's speech recognition and voice); otherwise the browser's is used.
  const voice = transport.voice || webVoice();
  let speakingN = null;      // which answer is being read aloud
  let listening = false;
  const mic = $("#mic");
  mic.hidden = !voice.canListen();
  function setListening(on) {
    listening = on;
    mic.classList.toggle("on", on);
    mic.setAttribute("aria-label", on ? "Stop listening" : "Speak your question");
    q.placeholder = on ? "Listening… speak now" : "Ask anything";
  }
  let before = "";   // what was typed before speaking started
  mic.addEventListener("click", () => {
    if (listening) { voice.stop(); return; }
    voiceNote("");
    before = q.value.trim() ? q.value.trim() + " " : "";
    setListening(true);
    voice.listen((ev) => {
      if (ev.type === "partial" || ev.type === "final") { q.value = before + ev.text; grow(); }
      if (ev.type === "error") voiceNote(ev.text);
      if (ev.type === "end" || ev.type === "error") setListening(false);
      if (ev.type === "final" && ev.text) q.focus({ preventScroll: true });
    });
  });
  function voiceNote(text) {
    const el = $("#fine");
    if (text) { el.hidden = false; el.textContent = text; el.classList.add("note-voice"); }
    else { el.textContent = transport.fine; el.classList.remove("note-voice"); render(); }
  }
  let spokenWaiter = null;   // resolves when the current speech ends (conversation mode waits for it)
  voice.onSpokenEnd = () => { speakingN = null; shown = null; render(); const w = spokenWaiter; spokenWaiter = null; w?.(); };
  const speakAndWait = (text, lang) => new Promise((done) => {
    spokenWaiter = done;
    voice.speak(text, lang);
    setTimeout(() => { if (spokenWaiter === done) { spokenWaiter = null; done(); } }, 25_000);   // never hang the conversation
  });
  voice.onSpeakError = (text) => voiceNote(text);

  // --- Translator: speak or type in one language, PHANTOM says it in the other, out loud -------------
  // The translating is done by the same AI as the chat (a station's local AI first, the cloud as the
  // fallback), so it works with no SIM and no data. Hands-free: after PHANTOM speaks, it listens for the
  // other person's reply, says that in your language, and so on, until you tap Stop or leave the page.
  const MY = navigator.language || "en-GB";
  const langName = (tag) => LANGS.find(([t]) => t === tag)?.[1]
    || (() => { try { return new Intl.DisplayNames(["en"], { type: "language" }).of(tag.slice(0, 2)); } catch { return tag; } })();
  const ownName = (tag) => LANGS.find(([t]) => t === tag)?.[2] || langName(tag);
  const interp = store.get("phantom-interp", null) || {};
  interp.mine ||= LANGS.find(([t]) => t.slice(0, 2) === MY.slice(0, 2).toLowerCase())?.[0] || "en-GB";
  interp.theirs ||= "zh-CN";
  interp.turns ||= [];
  if (interp.handsFree === undefined) interp.handsFree = true;
  const saveInterp = () => { interp.turns = interp.turns.slice(-30); store.set("phantom-interp", interp); };
  let trListening = null;   // "me" | "them" while the mic is open
  let trRun = 0;            // bumps on Stop, so a running hands-free loop ends at once

  async function ask1(question) {   // one question, one answer, outside the chats
    const r = await transport.send({ client, q: question, image: null });
    if (r.answer) return r;
    for (let i = 0; i < 12; i++) { const s = await transport.wait(r.id); if (s.state === "answered") return s; }
    throw new Error("no answer yet");
  }
  const translatePrompt = (text, from, to) => `Translate the text below from ${langName(from)} into ${langName(to)}` +
    `${to.startsWith("zh") ? " (Simplified Chinese characters)" : ""}. Reply with only the translation: no notes, no quotes, ` +
    `no explanations.\n\nText: ${text}`;
  const unquote = (t) => plain(t).replace(/^["“”'「」]+|["“”'「」]+$/g, "").trim();
  const sideLang = (who) => (who === "me" ? interp.mine : interp.theirs);
  const other = (who) => (who === "me" ? "them" : "me");
  function trStatus(text) { const el = $("#tr-status"); if (el) el.textContent = text || ""; }

  async function translateTurn(who, text, run) {
    const from = sideLang(who), to = sideLang(other(who));
    const turn = { who, orig: text, out: null, to, at: Date.now() };
    interp.turns.push(turn); saveInterp(); renderTranslator();
    trStatus(`Translating into ${ownName(to)}…`);
    // Chrome's own Translator model when the station has it (well under a second), Gemini Nano otherwise.
    try { turn.out = unquote((await ask1(`[[translate ${from}>${to}]] ${text}`)).answer); } catch { turn.failed = true; }
    saveInterp(); renderTranslator();
    if (run !== trRun) return;
    if (!turn.out) { trStatus("Couldn't translate that. Say it again, or type it."); return; }
    trStatus(`Speaking ${ownName(to)}…`);
    await speakAndWait(turn.out, to);
    trNext = other(who);   // the other person answers next
    if (run !== trRun) { renderTranslator(); return; }
    if (interp.handsFree && voice.canListen() && view === "speak") listenSide(other(who), run);
    else trStatus("");
  }

  // "Please speak now", in the other person's language: they can't read the English on the screen.
  const PLEASE_SPEAK = { zh: "请说话", fr: "Parlez maintenant, s'il vous plaît", es: "Hable ahora, por favor",
    ar: "تفضل بالكلام الآن", hi: "कृपया अब बोलिए", ja: "どうぞ話してください", ko: "지금 말씀하세요", pt: "Fale agora, por favor",
    ru: "Говорите, пожалуйста", tr: "Lütfen şimdi konuşun", de: "Bitte sprechen Sie jetzt", it: "Parli ora, per favore",
    th: "กรุณาพูดได้เลย", vi: "Xin mời nói", en: "Please speak now" };
  const pleaseSpeak = (tag) => PLEASE_SPEAK[tag.slice(0, 2)] || PLEASE_SPEAK.en;

  function listenSide(who, run = ++trRun) {
    if (!voice.canListen()) { trStatus("This device can't listen here. Type instead."); return; }
    trListening = who; trNext = who; renderTranslator();
    trStatus(who === "me" ? `Listening to you · ${ownName(interp.mine)}…`
                          : `🎙 ${pleaseSpeak(interp.theirs)} · ${ownName(interp.theirs)}`);
    // The other person needs time to understand and answer: keep listening up to 25 s (you: 12 s), restarting
    // the phone's recogniser whenever it stops on silence. It used to give up after one silence, about 5 s.
    const patience = who === "me" ? 12_000 : 25_000, since = Date.now();
    let said = "", misses = 0, finished = false, errored = false;
    const start = () => {
      errored = false;
      voice.listen((ev) => {
        if (run !== trRun || finished) return;
        if (ev.type === "hearing") { trStatus("Understanding… (the station is listening)"); return; }
        if (ev.type === "partial" || ev.type === "final") { said = ev.text; trStatus(`“${said}”`); }
        if (ev.type === "final" && said.trim()) {
          finished = true; trListening = null; renderTranslator(); translateTurn(who, said.trim(), run); return;
        }
        const failed = ev.type === "error" || (ev.type === "end" && !errored && !said.trim());
        if (ev.type === "error") errored = true;
        if (!failed) return;
        // Silence: listen again while there's patience left. A real error (no offline language, no mic) stops at once.
        const silence = !(ev.type === "error" && ev.text && !/catch that/i.test(ev.text));
        if (silence && ++misses < 8 && Date.now() - since < patience) {
          setTimeout(() => { if (run === trRun && !finished) start(); }, 400); return;
        }
        finished = true; trListening = null; renderTranslator();
        trStatus(ev.type === "error" && ev.text ? ev.text : "Tap a mic to talk.");
      }, sideLang(who));
    };
    start();
  }

  function stopTranslator() {
    trRun++; trListening = null;
    voice.stop(); voice.stopSpeaking();
    trStatus(""); renderTranslator();
  }

  // Voice first: one big button starts the conversation; PHANTOM then takes turns by itself
  // (you → them → you …) until it is tapped again. Typing is tucked away for when speaking isn't possible.
  let trNext = "me";        // who speaks when the big button is tapped
  let trTyping = false;     // the "type instead" box is open

  function trToggle() {
    if (trListening || trBusy()) { stopTranslator(); return; }
    if (!voice.canListen()) { trTyping = true; renderTranslator(); trStatus("Voice isn't available on this page. Use the PHANTOM app, or your keyboard's mic in the box below."); return; }
    voice.stopSpeaking(); listenSide(trNext);
  }
  const trBusy = () => interp.turns.some((t) => !t.out && !t.failed);

  function renderTranslator() {
    if (view !== "speak") return;
    const page = $("#page");
    if (!page.querySelector("#tr-ui")) {
      const opts = LANGS.map(([t, n, o]) => `<option value="${t}">${esc(n)}${o !== n ? ` · ${esc(o)}` : ""}</option>`).join("");
      page.innerHTML = `<div id="tr-ui" class="tr">` +
        `<div class="tr-langs"><label><small>You</small><select id="tr-mine">${opts}</select></label>` +
        `<button type="button" class="iconbtn tr-swap" id="tr-swap" aria-label="Swap languages" title="Swap">${icon("swap")}</button>` +
        `<label><small>Them</small><select id="tr-theirs">${opts}</select></label></div>` +
        `<div class="tr-stage">` +
        `<button type="button" class="tr-mic" id="tr-mic" aria-label="Start talking">${icon("mic")}</button>` +
        `<p class="tr-who" id="tr-who"></p><p class="tr-status" id="tr-status"></p>` +
        `<div class="tr-first" id="tr-first"><span>First to speak:</span>` +
        `<button type="button" data-first="me"></button><button type="button" data-first="them"></button></div>` +
        `</div>` +
        `<div class="turns" id="tr-turns"></div>` +
        `<div class="tr-foot"><label class="switch tr-hands"><input type="checkbox" id="tr-hands"> Keep taking turns</label>` +
        `<button type="button" class="tr-link" id="tr-typing">Type instead</button>` +
        `<button type="button" class="tr-link" id="tr-clear">Clear</button></div>` +
        `<form class="speak-type" id="tr-type" hidden><input id="tr-text" autocomplete="off"><button class="btn primary">Translate</button></form>` +
        `</div>`;
      const mine = page.querySelector("#tr-mine"), theirs = page.querySelector("#tr-theirs"), hands = page.querySelector("#tr-hands");
      mine.value = interp.mine; theirs.value = interp.theirs; hands.checked = interp.handsFree;
      mine.onchange = () => { interp.mine = mine.value; saveInterp(); stopTranslator(); };
      theirs.onchange = () => { interp.theirs = theirs.value; saveInterp(); stopTranslator(); };
      hands.onchange = () => { interp.handsFree = hands.checked; saveInterp(); };
      page.querySelector("#tr-swap").onclick = () => {
        [interp.mine, interp.theirs] = [interp.theirs, interp.mine];
        mine.value = interp.mine; theirs.value = interp.theirs; saveInterp(); stopTranslator();
      };
      page.querySelector("#tr-mic").onclick = trToggle;
      page.querySelector("#tr-first").onclick = (e) => {
        const b = e.target.closest("button[data-first]");
        if (!b) return;
        trNext = b.dataset.first;
        if (trListening) { voice.stop(); listenSide(trNext); } else renderTranslator();
      };
      page.querySelector("#tr-typing").onclick = () => { trTyping = !trTyping; renderTranslator(); if (trTyping) page.querySelector("#tr-text").focus(); };
      page.querySelector("#tr-type").onsubmit = (e) => {
        e.preventDefault();
        const box = page.querySelector("#tr-text"), t = box.value.trim();
        if (!t) return;
        box.value = ""; voice.stop(); translateTurn("me", t, ++trRun);
      };
      page.querySelector("#tr-turns").onclick = (e) => {
        const b = e.target.closest("button[data-say]");
        if (b) { const t = interp.turns[+b.dataset.say]; if (t?.out) { voice.stop(); voice.speak(t.out, t.to); } }
      };
      page.querySelector("#tr-clear").onclick = () => { stopTranslator(); interp.turns = []; saveInterp(); renderTranslator(); };
    }
    const live = !!trListening || trBusy();
    const mic = page.querySelector("#tr-mic");
    mic.classList.toggle("on", !!trListening);
    mic.classList.toggle("busy", !trListening && trBusy());
    mic.innerHTML = icon(live ? "stop" : "mic");
    mic.setAttribute("aria-label", live ? "Stop" : "Start talking");
    const who = trListening || trNext;
    page.querySelector("#tr-who").innerHTML = trListening
      ? `${who === "me" ? "You" : "They"} · <b>${esc(ownName(sideLang(who)))}</b>`
      : trBusy() ? "Translating…" : `Tap and speak <b>${esc(ownName(sideLang(trNext)))}</b>`;
    const first = page.querySelector("#tr-first");
    first.hidden = live;
    first.querySelectorAll("button[data-first]").forEach((b) => {
      b.classList.toggle("on", b.dataset.first === trNext);
      b.textContent = b.dataset.first === "me" ? `You (${ownName(interp.mine)})` : `Them (${ownName(interp.theirs)})`;
    });
    page.querySelector("#tr-type").hidden = !trTyping;
    page.querySelector("#tr-typing").textContent = trTyping ? "Hide typing" : "Type instead";
    page.querySelector("#tr-text").placeholder = `Type in ${langName(interp.mine)}…`;
    page.querySelector("#tr-turns").innerHTML = interp.turns.map((t, i) => `<div class="turn ${t.who}">` +
      `<div class="turn-who">${t.who === "me" ? "You said" : "They said"}</div>` +
      `<div class="turn-orig">${esc(t.orig)}</div>` +
      (t.out ? `<div class="turn-out" lang="${esc(t.to)}">${esc(t.out)}</div>` +
               `<button type="button" class="turn-say" data-say="${i}">${icon("speak")}Say it again</button>`
        : t.failed ? `<div class="turn-fail">Couldn't translate that. Say it again.</div>`
        : `<div class="ans wait"><span class="dots"><i></i><i></i><i></i></span>Translating…</div>`) + `</div>`).reverse().join("");
  }

  // --- Map: the station's own map, offline ----------------------------------------------------------
  // The station hands over its map (OpenStreetMap data): where everything is, and "You are here" = the
  // station (a phone linked over Wi-Fi Direct is within about 50 m of it). One tap shows the nearest exit,
  // toilet, prayer room or gate with distance and direction, so most people never need to ask. The words
  // are translated once into the phone's language by the station's Translator, and kept on the phone.
  const MAP_CATS = [
    ["gate", "Gates", "✈️"], ["toilets", "Toilets", "🚻"], ["pharmacy", "Pharmacy & medical", "💊"], ["police", "Police", "🚓"],
    ["prayer", "Prayer rooms", "🕌"], ["transport", "Exits & transport", "🚌"], ["money", "Money & ATM", "💱"], ["info", "Information", "ℹ️"],
    ["water", "Drinking water", "🚰"], ["market", "Markets & shops", "🛒"], ["food", "Food & drink", "🍽️"], ["fuel", "Fuel", "⛽"],
    ["lounge", "Lounges", "🛋️"], ["shop", "Shops", "🛍️"], ["hotel", "Hotels", "🏨"], ["smoking", "Smoking", "🚬"]];
  const MAP_WORDS = ["You are here", "Search: gate C15, pharmacy, toilets…", "Search: pharmacy, police, food…", "Nearest", "min walk", "level",
    "north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west", "Gate", "Loading the station's map…",
    "This station has no map.", "No match. Try a gate number like C15, or tap a button above.", "Live GPS", "At the station",
    "Preparing the map for where you are…", "World map", "Offline map", "World map from the station",
    "Full world map: link to a station over Wi-Fi Direct to get it", "Wave the phone in a figure 8", "Kept on this phone, works with no internet. Street detail where a PHANTOM station prepared it.",
    "Finding you by satellite… (no internet needed; quicker outdoors)"];
  // The station's own area first; a map is remembered only when the person picks it themselves.
  let mapId = null, mapList = null;   // the map follows your GPS; no picking areas by name
  store.set("phantom-map-choice", null);
  let mapData = null, mapCat = null, mapPick = null, mapQuery = "", mapView = null;
  let mapWords = null, mapLoading = false, gps = null, gpsWatch = null, mapErr = "";
  const mapLang = () => (interp.mine || MY).slice(0, 2).toLowerCase();
  const T = (w) => (mapWords && mapWords[w]) || w;

  async function loadMap() {
    if (mapLoading || !transport.map) return;
    mapLoading = true;
    try {
      if (transport.maps) mapList = await transport.maps();
      const cover = gps && covering(gps);
      if (cover) mapId = cover.id;
      // Never a demo map by default: the map of where you are, else the station's own area. A demo (the
      // airport example) only when the person picks it.
      // Your live GPS somewhere no station map covers (another town, the desert): the world map, centred on you.
      const elsewhere = gps && gps.acc < 300 && !covering(gps)
        && !mapList?.some((m) => m.online);   // the website's live map already follows you

      if (!mapId || elsewhere || (mapList?.length && !mapList.some((m) => m.id === mapId)))
        mapId = (gps && covering(gps)?.id) || (elsewhere ? null : mapList?.find((m) => !m.demo)?.id) || null;
      if (!mapId) { mapLoading = false; if (gps) mapData = worldMap(gps); if (view === "map") renderMap(true); return; }
      const m = await transport.map(mapId);
      if (m?.places) { mapData = m; mapCat = null; mapErr = ""; if (!m.online) store.set(`phantom-map-${mapId}`, m); }
    } catch (e) { mapErr = String(e?.message || ""); if (gps) { mapId = null; mapData = worldMap(gps); } }
    mapLoading = false;
    if (view === "map") renderMap(true);
  }
  // The world map: every country, coastline, city and main road, kept on the phone (no internet ever). Under
  // every map, and on its own wherever no station has prepared street-level detail.
  const worldMap = (g) => ({ id: "world", world: true, name: T("World map"), here: { lat: g.lat, lon: g.lon, label: "You" },
    outlines: [], places: [], attribution: "Map data © OpenStreetMap contributors · Protomaps",
    note: T("Kept on this phone, works with no internet. Street detail where a PHANTOM station prepared it.") });
  async function translateMapWords() {   // once per language, then kept on the phone
    const lang = mapLang();
    if (lang === "en") { mapWords = null; return; }
    const kept = store.get(`phantom-map-words-${lang}`, null);
    if (kept) { mapWords = kept; return; }
    const words = [...MAP_WORDS, ...MAP_CATS.map((c) => c[1])];
    try {
      const out = unquote((await ask1(`[[translate en>${lang}]] ${words.join("\n")}`)).answer).split("\n").map((s) => s.trim());
      if (out.length !== words.length) return;   // the translator merged lines: keep English rather than mix them up
      mapWords = Object.fromEntries(words.map((w, i) => [w, out[i] || w]));
      store.set(`phantom-map-words-${lang}`, mapWords);
      if (view === "map") renderMap(true);
    } catch {}
  }

  const RAD = Math.PI / 180;
  const metres = (a, b) => { const x = (b.lon - a.lon) * RAD * Math.cos((a.lat + b.lat) / 2 * RAD), y = (b.lat - a.lat) * RAD; return Math.hypot(x, y) * 6371000; };
  const heading = (a, b) => { const y = Math.sin((b.lon - a.lon) * RAD) * Math.cos(b.lat * RAD),
    x = Math.cos(a.lat * RAD) * Math.sin(b.lat * RAD) - Math.sin(a.lat * RAD) * Math.cos(b.lat * RAD) * Math.cos((b.lon - a.lon) * RAD);
    return (Math.atan2(y, x) / RAD + 360) % 360; };
  const DIRS = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"];
  function inside(p, pts) {   // point in polygon, [lat, lon]
    let inn = false;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const [yi, xi] = pts[i], [yj, xj] = pts[j];
      if ((yi > p.lat) !== (yj > p.lat) && p.lon < (xj - xi) * (p.lat - yi) / (yj - yi) + xi) inn = !inn;
    }
    return inn;
  }
  // You are here: the phone's own GPS (satellites, no internet) when it has a fix on this map; otherwise the
  // station, which a phone linked over Wi-Fi Direct is within about 50 m of (and indoors, GPS often fails).
  const onThisMap = (g) => g && g.acc < 150 && (mapData.world || metres(mapData.here, g) < 6000);
  const herePos = () => (onThisMap(gps) ? gps : mapData.here);
  function startGps() {
    startCompass();
    if (gpsWatch !== null || !navigator.geolocation) return;
    gpsWatch = navigator.geolocation.watchPosition((p) => {
      const was = onThisMap(gps);
      gps = { lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy };
      // walking (over ~1 m/s) with no compass: point the way you're going
      if (!nativeCompass && facing === null && p.coords.speed > 1 && p.coords.heading != null) setFacing(p.coords.heading);
      // the first satellite fix with no station map yet (or no station at all): the world map, around you
      if (view === "map" && !mapData && !mapLoading && (!mapId || mapErr)) { mapId = null; mapErr = ""; mapData = worldMap(gps); renderMap(true); return; }
      followGps();
      if (view === "map" && mapData) { if (was !== onThisMap(gps)) listMap(false); else updateHere(); }
    }, () => {}, { enableHighAccuracy: true, maximumAge: 5000, timeout: 30000 });
  }
  function stopGps() { if (gpsWatch !== null) navigator.geolocation.clearWatch(gpsWatch); gpsWatch = null; clearInterval(mapPoll); mapPoll = null;
    clearInterval(worldPoll); worldPoll = null; }

  // The full world map coming from a station: a progress bar on the map itself, checked every second. The
  // phone keeps asking the station until it has it all; once it does, the map redraws with towns and roads.
  let worldPoll = null;
  function watchWorld() {
    if (worldPoll || !transport.worldStatus) return;
    const tick = () => {
      const bar = $("#map-world"), s = transport.worldStatus();
      if (!bar) return;
      if (s.ready) {
        bar.hidden = true;
        if (s.key && worldKey !== s.key) { worldKey = null; clearInterval(worldPoll); worldPoll = null; renderMap(true); }
        return;
      }
      bar.hidden = false;
      bar.classList.toggle("off", !s.running);
      bar.querySelector("b").textContent = s.running ? `${T("World map from the station")} · ${s.pct || 0}%`
        : T("Full world map: link to a station over Wi-Fi Direct to get it");
      bar.querySelector("s").style.width = `${s.pct || 0}%`;
    };
    worldPoll = setInterval(tick, 1000); tick();
  }

  // Which way you are facing: an arrow on the dot, like a compass. All from the phone's own sensors, offline.
  // The PHANTOM app sends its compass (window.phantomHeading); a browser uses its own compass; when you walk,
  // the GPS direction of travel fills in.
  let facing = null, nativeCompass = false, browserCompass = false, turned = null, rough = false;
  function setFacing(deg, bad = false) {
    if (deg == null || isNaN(deg)) return;
    facing = (deg % 360 + 360) % 360; rough = bad;
    pointArrow();
  }
  function pointArrow() {   // only the arrow turns; the label stays upright. Minus the map's own turn.
    const el = hereMarker?.getElement();
    if (!el || facing === null) return;
    el.classList.add("facing");
    el.classList.toggle("rough", rough);   // the compass needs calibrating: say so, don't point wrongly with confidence
    el.querySelector("span").textContent = T(rough ? "Wave the phone in a figure 8" : "You are here");
    // Turn the short way round (350° to 10° is 20°, not a full spin back), gliding between readings.
    const want = facing - (ml?.getBearing() || 0);
    turned = turned === null ? want : turned + ((want - turned) % 360 + 540) % 360 - 180;
    const cone = el.querySelector(".cone");
    if (!cone.style.transform) {   // a fresh arrow (the map was redrawn): put it straight there, no spin from north
      cone.style.transition = "none"; cone.style.transform = `rotate(${turned}deg)`;
      requestAnimationFrame(() => { cone.style.transition = ""; });
    } else cone.style.transform = `rotate(${turned}deg)`;
  }
  window.phantomHeading = (deg, bad) => { nativeCompass = true; setFacing(deg, !!bad); };
  function startCompass() {
    if (browserCompass || nativeCompass || typeof DeviceOrientationEvent === "undefined") return;
    browserCompass = true;
    const turn = () => (screen.orientation?.angle || 0);
    const on = (e) => {
      if (nativeCompass) return;
      if (e.webkitCompassHeading != null) setFacing(e.webkitCompassHeading + turn());          // iPhone
      else if (e.absolute && e.alpha != null) setFacing(360 - e.alpha + turn());                 // Android Chrome
    };
    if ("ondeviceorientationabsolute" in window) addEventListener("deviceorientationabsolute", on);
    else if (typeof DeviceOrientationEvent.requestPermission === "function") {   // iPhone asks once, after a tap
      addEventListener("pointerdown", () => DeviceOrientationEvent.requestPermission()
        .then((s) => s === "granted" && addEventListener("deviceorientation", on)).catch(() => {}), { once: true });
    } else addEventListener("deviceorientation", on);
  }

  // The map follows where you are. If none of the station's maps covers your live GPS, the station is told
  // (over Wi-Fi Direct) and, if it is online, it prepares the map around you by itself (1-2 minutes). This
  // screen checks back and switches to that map as soon as it exists.
  let lastWhere = 0, preparingFor = null, mapPoll = null;
  const covering = (g) => mapList?.find((m) => m.tiles && m.lat != null && metres({ lat: m.lat, lon: m.lon }, g) < 2000);
  function followGps() {
    if (!gps || gps.acc > 300 || !mapList || mapData?.online) return;   // a live map already follows you
    const cover = covering(gps);
    if (cover) {
      preparingFor = null;
      if (cover.id !== mapId) switchMap(cover.id);
      return;
    }
    preparingFor = gps;
    if (transport.whereAmI && Date.now() - lastWhere > 60_000) { lastWhere = Date.now(); transport.whereAmI(gps); }
    mapPoll ||= setInterval(async () => {
      if (view !== "map") return;
      try { mapList = (await transport.maps()) || mapList; } catch {}
      if (covering(gps)) { clearInterval(mapPoll); mapPoll = null; followGps(); }
    }, 15_000);
    updateHere();
  }
  function switchMap(id) {
    mapId = id; mapData = null; mapPick = null; mapQuery = ""; mapCat = null; mapView = null;
    if (view === "map") renderMap(true);
  }

  const areaOf = (p) => mapData.outlines?.find((o) => o.kind === "terminal" && o.name && inside(p, o.pts))?.name || "";
  const catOf = (k) => MAP_CATS.find((c) => c[0] === k);
  const placeName = (p) => p.cat === "gate" ? `${T("Gate")} ${p.name.replace(/^Gate\s*/i, "")}` : p.name || T(catOf(p.cat)?.[1] || p.cat);
  function howFar(p) {
    const here = herePos(), d = metres(here, p);
    const m = d < 1000 ? `${Math.max(10, Math.round(d / 10) * 10)} m` : `${(d / 1000).toFixed(1)} km`;
    return `${m} ${T(DIRS[Math.round(heading(here, p) / 45) % 8])} · ~${Math.max(1, Math.round(d / 75))} ${T("min walk")}`;
  }
  const cats = () => MAP_CATS.filter((c) => mapData.places.some((p) => p.cat === c[0]));
  function matches() {
    const q = mapQuery.trim().toLowerCase();
    const all = mapData.places;
    if (!q) return all.filter((p) => p.cat === (mapCat || cats()[0]?.[0]));
    const gate = /^(gate\s*)?([a-e]\s*\d{1,2})$/i.exec(q);
    if (gate) return all.filter((p) => p.cat === "gate" && p.name.toLowerCase().replace(/\s/g, "").endsWith(gate[2].replace(/\s/g, "")));
    const cat = MAP_CATS.find((c) => c[0].startsWith(q) || c[1].toLowerCase().includes(q) || T(c[1]).toLowerCase().includes(q));
    return all.filter((p) => (cat && p.cat === cat[0]) || p.name.toLowerCase().includes(q));
  }

  // --- the slick map: MapLibre drawing the station's offline vector tiles (streets, buildings, names) ------
  // Everything it needs is on the phone or comes from the station: the engine and fonts ship with PHANTOM,
  // the tiles (a few MB) are fetched once from the station over Wi-Fi Direct and kept.
  const VENDOR = new URL("./vendor/", import.meta.url).href;
  let engine = null, ml = null, mlFor = null, hereMarker = null, tilesAdded = new Set(), pm = null;
  function loadEngine() {
    return engine ||= (async () => {
      const link = Object.assign(document.createElement("link"), { rel: "stylesheet", href: VENDOR + "maplibre-gl.css" });
      document.head.append(link);
      for (const f of ["maplibre-gl.js", "pmtiles.js", "basemaps.js"]) {
        await new Promise((ok, no) => document.head.append(Object.assign(document.createElement("script"), { src: VENDOR + f, onload: ok, onerror: no })));
      }
      return !!(window.maplibregl && window.pmtiles && window.basemaps);
    })().catch(() => false);
  }
  async function tilesFor(id) {
    if (tilesAdded.has(id)) return true;
    const buf = await transport.mapTiles?.(id).catch(() => null);
    if (!buf || buf.byteLength < 100) return false;
    if (!pm) { pm = new pmtiles.Protocol(); maplibregl.addProtocol("pmtiles", pm.tile); }
    pm.add(new pmtiles.PMTiles({ getKey: () => id, getBytes: async (offset, length) => ({ data: buf.slice(offset, offset + length) }) }));
    tilesAdded.add(id);
    return true;
  }
  // The world under every map: the station's (towns and main roads, zoom 7) once this phone has it, else the
  // one inside PHANTOM (countries and cities, zoom 5). Zoom in past its detail and the engine magnifies it,
  // so the map is never blank, anywhere on Earth, with no internet.
  let worldKey = null;
  async function worldFor() {
    let src = await transport.worldTiles?.().catch(() => null);
    if (!src && worldKey) return worldKey;
    if (!src) {
      const r = await fetch(new URL("./maps/world5.pmtiles", import.meta.url)).catch(() => null);
      if (!r?.ok) return null;
      const buf = await r.arrayBuffer();
      src = { key: "world5", getBytes: async (o, n) => ({ data: buf.slice(o, o + n) }) };
    }
    if (worldKey === src.key || tilesAdded.has(src.key)) return (worldKey = src.key);
    if (!pm) { pm = new pmtiles.Protocol(); maplibregl.addProtocol("pmtiles", pm.tile); }
    pm.add(new pmtiles.PMTiles({ getKey: () => src.key, getBytes: src.getBytes }));
    tilesAdded.add(src.key);
    return (worldKey = src.key);
  }
  async function startSlickMap() {
    const box = $("#map-box"), id = mapId;
    if (!box || !(await loadEngine()) || view !== "map" || id !== mapId) return;
    const online = !!mapData.online;   // the website with no station: live tiles over the internet (cloud fallback)
    const world = online ? null : await worldFor();
    if (!online) watchWorld();
    const local = !online && !mapData.world && transport.mapTiles && (await tilesFor(id));
    if (view !== "map" || id !== mapId || (!online && !world && !local)) return;
    if (ml) { ml.remove(); ml = null; }
    const lang = /^(en|fr|es|pt|de|it|tr|vi|ar|ru)$/.test(mapLang()) ? mapLang() : "en";
    const layersFor = (src, prefix) => basemaps.layers(src, basemaps.namedFlavor("dark"), { lang })
      // No icon sprites offline (our own markers instead): a layer that is only an icon goes, a label keeps its text.
      .filter((l) => !(l.layout?.["icon-image"] && !l.layout["text-field"]))
      .map((l) => ({ ...l, id: prefix + l.id, ...(l.layout?.["icon-image"] ? { layout: Object.fromEntries(
        Object.entries(l.layout).filter(([k]) => !k.startsWith("icon-") && k !== "text-variable-anchor-offset")) } : {}) }));
    // The world first, street detail on top (its land and water cover the coarser world where it exists).
    const base = [...(world ? layersFor("world", "w-") : []),
                  ...(local ? layersFor("protomaps", "").filter((l) => !(world && l.type === "background")) : [])];
    box.querySelector("svg")?.remove();
    box.classList.add("slick");
    const h = herePos();
    ml = new maplibregl.Map({ container: box, attributionControl: { compact: true },
      style: online ? { version: 8, glyphs: VENDOR + "fonts/{fontstack}/{range}.pbf",
        sources: { osm: { type: "raster", tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"], tileSize: 256, maxzoom: 19,
          attribution: "© OpenStreetMap contributors" } },
        // OpenStreetMap's light map, turned dark to match PHANTOM (brightness flipped, colour toned down)
        layers: [{ id: "osm", type: "raster", source: "osm", paint: { "raster-brightness-min": 0.92, "raster-brightness-max": 0.08,
          "raster-saturation": -0.55, "raster-contrast": 0.15, "raster-hue-rotate": 180 } }] }
      : { version: 8, glyphs: VENDOR + "fonts/{fontstack}/{range}.pbf",
        sources: { ...(world ? { world: { type: "vector", url: `pmtiles://${world}`, attribution: "© OpenStreetMap contributors · Protomaps" } } : {}),
                   ...(local ? { protomaps: { type: "vector", url: `pmtiles://${id}`, attribution: "© OpenStreetMap contributors · Protomaps" } } : {}) },
        layers: base },
      center: [h.lon, h.lat], zoom: local || online ? 15.5 : 9.5, maxZoom: 19.5, dragRotate: true,
      // Font folders have no spaces ("Noto-Sans-Regular"): Android's in-app file server and plain hosts read them reliably.
      transformRequest: (url, type) => (type === "Glyphs" ? { url: url.replace(/%20|\s/g, "-") } : undefined) });
    mlFor = id; window.phantomMapView = ml;   // for tests
    ml.on("load", () => {
      ml.addSource("ph-route", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      ml.addSource("ph-places", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      ml.addLayer({ id: "ph-route", type: "line", source: "ph-route", paint: { "line-color": "#fbbf24", "line-width": 4, "line-dasharray": [1.5, 1.2] } });
      ml.addLayer({ id: "ph-dots", type: "circle", source: "ph-places", paint: {
        "circle-radius": ["case", ["get", "pick"], 10, 7], "circle-color": ["case", ["get", "pick"], "#fbbf24", "#34d399"],
        "circle-stroke-color": "#04130c", "circle-stroke-width": 2 } });
      ml.addLayer({ id: "ph-labels", type: "symbol", source: "ph-places", layout: { "text-field": ["get", "name"], "text-font": ["Noto Sans Medium"],
        "text-size": 13, "text-offset": [0, 1.3], "text-anchor": "top", "text-optional": true },
        paint: { "text-color": ["case", ["get", "pick"], "#fbbf24", "#e9f2ec"], "text-halo-color": "#04130c", "text-halo-width": 1.6 } });
      ml.on("click", "ph-dots", (e) => { const i = e.features?.[0]?.properties?.i; if (i !== undefined) pickPlace(matches()[i]); });
      const el = document.createElement("div"); el.className = "ml-here";
      el.innerHTML = `<b class="cone"></b><i></i><span>${esc(T("You are here"))}</span>`;
      hereMarker = new maplibregl.Marker({ element: el, anchor: "center" }).setLngLat([h.lon, h.lat]).addTo(ml);
      ml.on("rotate", pointArrow);   // turn the map with two fingers: the arrow still points the real way
      pointArrow();
      listMap(true);
    });
  }
  function updateHere() {
    if (!mapData) return;   // the GPS can answer before the map has arrived
    const h = herePos();
    if (hereMarker) hereMarker.setLngLat([h.lon, h.lat]);
    const live = $("#map-live");
    if (live) live.textContent = onThisMap(gps) ? `📍 ${T("Live GPS")} · ±${Math.round(gps.acc)} m`
      : preparingFor ? `⏳ ${T("Preparing the map for where you are…")}` : `📍 ${T("At the station")}`;
    if (ml?.getSource("ph-route") && mapPick) ml.getSource("ph-route").setData(routeOf(mapPick));
  }
  const routeOf = (p) => { const h = herePos();
    return { type: "Feature", geometry: { type: "LineString", coordinates: [[h.lon, h.lat], [p.lon, p.lat]] } }; };
  function slickOverlay(refit, near) {
    if (!ml?.getSource("ph-places")) return false;
    const list = matches();
    ml.getSource("ph-places").setData({ type: "FeatureCollection", features: list.map((p, i) => ({ type: "Feature",
      geometry: { type: "Point", coordinates: [p.lon, p.lat] }, properties: { i, name: placeName(p), pick: p === mapPick } })) });
    ml.getSource("ph-route").setData(mapPick ? routeOf(mapPick) : { type: "FeatureCollection", features: [] });
    if (refit) {
      const pts = [herePos(), ...(mapPick ? [mapPick] : near.map((n) => n.p))];
      const lons = pts.map((p) => p.lon), lats = pts.map((p) => p.lat);
      ml.fitBounds([[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]], { padding: { top: 70, bottom: 60, left: 60, right: 96 }, maxZoom: 18, duration: 700 });
    }
    updateHere();
    return true;
  }
  function pickPlace(p) {
    if (!p) return;
    mapPick = p;
    if (ml) listMap(true); else { fitView([mapData.here, p]); listMap(false); }
  }

  // --- the simple map (fallback when the slick one can't start): our own drawing, metres from the station ---
  const toXY = (p) => [(p.lon - mapData.here.lon) * 111320 * Math.cos(mapData.here.lat * RAD), (mapData.here.lat - p.lat) * 110540];
  function fitView(points) {
    const xy = points.map(toXY), xs = xy.map((v) => v[0]), ys = xy.map((v) => v[1]);
    const w = Math.max(160, (Math.max(...xs) - Math.min(...xs)) * 1.35, (Math.max(...ys) - Math.min(...ys)) * 1.35 * 1.2);
    mapView = { cx: (Math.max(...xs) + Math.min(...xs)) / 2, cy: (Math.max(...ys) + Math.min(...ys)) / 2, w };
  }
  function drawMap() {
    const svg = $("#map-svg");
    if (!svg || !mapData || !mapView) return;
    const box = svg.getBoundingClientRect(), h = mapView.w * (box.height / Math.max(1, box.width));
    svg.setAttribute("viewBox", `${mapView.cx - mapView.w / 2} ${mapView.cy - h / 2} ${mapView.w} ${h}`);
    const r = mapView.w / 90, list = matches(), pick = mapPick, [hx, hy] = toXY(herePos());
    const poly = (o) => `<polygon class="${o.kind}" points="${o.pts.map((p) => toXY({ lat: p[0], lon: p[1] }).map((v) => v.toFixed(1)).join(",")).join(" ")}"/>`;
    const near = [...list].sort((a, b) => metres(herePos(), a) - metres(herePos(), b)).slice(0, 5);
    const label = (p, cls) => { const [x, y] = toXY(p);
      return `<text class="${cls}" x="${x.toFixed(1)}" y="${(y - r * 1.7).toFixed(1)}" font-size="${(r * 2.1).toFixed(1)}">${esc(placeName(p))}</text>`; };
    const dot = (p) => { const [x, y] = toXY(p), on = list.includes(p);
      return `<circle class="pt ${p.cat}${on ? " on" : ""}${p === pick ? " pick" : ""}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${(on ? r : r * 0.45).toFixed(1)}"/>`; };
    const line = pick ? (() => { const [x, y] = toXY(pick); return `<line class="route" x1="${hx}" y1="${hy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke-width="${(r * 0.5).toFixed(1)}" stroke-dasharray="${r * 1.5} ${r}"/>`; })() : "";
    // Labels never pile up: one is left out when it would overlap "You are here", the picked place, or another.
    const taken = [[hx, hy + r * 3, 9e9]];
    const fits = (p) => { const [x, y] = toXY(p), w = placeName(p).length * r * 1.2;
      if (taken.some(([tx, ty, tw]) => Math.abs(tx - x) < (Math.min(tw, 9e3) + w) / 2 + r && Math.abs(ty - y) < r * 3)) return false;
      taken.push([x, y, w]); return true; };
    if (pick) fits(pick);
    const shownLabels = near.filter((p) => p !== pick && fits(p));
    svg.innerHTML = (mapData.outlines || []).map(poly).join("") + line +
      mapData.places.filter((p) => !list.includes(p)).map(dot).join("") + list.map(dot).join("") +
      shownLabels.map((p) => label(p, "lbl")).join("") + (pick ? label(pick, "lbl pick") : "") +
      `<circle class="here-halo" cx="${hx}" cy="${hy}" r="${(r * 2.6).toFixed(1)}"/><circle class="here" cx="${hx}" cy="${hy}" r="${(r * 1.1).toFixed(1)}"/>` +
      `<text class="lbl here-lbl" x="${hx}" y="${(hy + r * 4.2).toFixed(1)}" font-size="${(r * 2.3).toFixed(1)}">${esc(T("You are here"))}</text>`;
  }

  function renderMap(redraw) {
    if (view !== "map") { stopGps(); return; }
    const page = $("#page");
    if (!mapData) {
      const waiting = mapList && !mapId;   // the list came, but no map of where you are yet
      page.innerHTML = `<div class="map-empty">${icon("map")}<p>${esc(!transport.map ? T("This station has no map.")
        : mapErr ? mapErr : waiting ? T("Finding you by satellite… (no internet needed; quicker outdoors)") : T("Loading the station's map…"))}</p>` + `</div>`;
      startGps();
      // Load once. After a failure (location not allowed, no station) wait for the person: retrying at once
      // would loop forever and freeze the page.
      if (!waiting && !mapErr) loadMap();
      else if (mapErr) page.querySelector(".map-empty").insertAdjacentHTML("beforeend",
        `<button type="button" class="btn" id="map-retry">${icon("retry")}${esc(T("Try again"))}</button>`);
      page.querySelector("#map-retry")?.addEventListener("click", () => { mapErr = ""; renderMap(true); });
      return;
    }
    startGps();
    if (!mapWords && mapLang() !== "en") translateMapWords();
    if (!page.querySelector("#map-ui") || redraw || mlFor !== mapId && ml) {
      if (ml) { ml.remove(); ml = null; mlFor = null; hereMarker = null; }
      // One map, no area names: the world everywhere, street detail drawn on top wherever a station prepared it.
      const switcher = `<b>${esc(T("Offline map"))}</b>`;
      page.innerHTML = `<div id="map-ui" class="map">` +
        `<div class="map-head">${switcher}<span id="map-live">📍 ${esc(T("At the station"))}</span></div>` +
        `<input id="map-q" class="map-q" type="search" autocomplete="off" placeholder="${esc(T(mapData.places.some((p) => p.cat === "gate") ? "Search: gate C15, pharmacy, toilets…" : "Search: pharmacy, police, food…"))}">` +
        `<div class="map-cats" id="map-cats">${cats().map((c) => `<button type="button" data-cat="${c[0]}">${c[2]} ${esc(T(c[1]))}</button>`).join("")}</div>` +
        `<div class="map-box" id="map-box"><svg id="map-svg" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet"></svg>` +
        `<div class="map-zoom"><button type="button" data-z="in" aria-label="Zoom in">${icon("plus")}</button>` +
        `<button type="button" data-z="out" aria-label="Zoom out">${icon("minus")}</button>` +
        `<button type="button" data-z="home" aria-label="You are here">${icon("target")}</button></div>` +
        `<div class="map-world" id="map-world" hidden><b></b><i><s></s></i></div></div>` +
        `<div class="map-list" id="map-list"></div>` +
        `<p class="map-credit">${esc(mapData.attribution)} · ${esc(mapData.note)}</p></div>`;
      const q = page.querySelector("#map-q");
      q.value = mapQuery;
      q.oninput = () => { mapQuery = q.value; mapPick = null; listMap(true); };
      page.querySelector("#map-cats").onclick = (e) => {
        const b = e.target.closest("button[data-cat]"); if (!b) return;
        mapCat = b.dataset.cat; mapQuery = ""; q.value = ""; mapPick = null; listMap(true);
      };
      page.querySelector(".map-zoom").onclick = (e) => {
        const b = e.target.closest("button[data-z]"); if (!b) return;
        const h = herePos();
        if (ml) {
          if (b.dataset.z === "home") { mapPick = null; ml.easeTo({ center: [h.lon, h.lat], zoom: mapData.world ? 9.5 : 17, bearing: 0 }); listMap(false); }
          else ml.zoomTo(ml.getZoom() + (b.dataset.z === "in" ? 1 : -1));
          return;
        }
        if (b.dataset.z === "home") { const [x, y] = toXY(h); mapView = { cx: x, cy: y, w: 400 }; mapPick = null; }
        else mapView.w *= b.dataset.z === "in" ? 0.6 : 1.6;
        drawMap();
      };
      page.querySelector("#map-list").onclick = (e) => {
        const b = e.target.closest("button[data-i]"); if (b) pickPlace(matches()[+b.dataset.i]);
      };
      panAndZoom(page.querySelector("#map-svg"));
      if (!mapView) fitView([mapData.here, ...(mapData.places.filter((p) => p.cat === "gate").length ? mapData.places.filter((p) => p.cat === "gate") : mapData.places)]);
      startSlickMap();   // the slick map replaces the simple one when the engine and the station's tiles are ready
    }
    listMap(false);
    requestAnimationFrame(drawMap);
  }

  function listMap(refit) {
    const list = matches(), here = herePos(), cur = mapCat || cats()[0]?.[0];
    for (const b of document.querySelectorAll("#map-cats button")) b.classList.toggle("on", !mapQuery && b.dataset.cat === cur);
    const near = list.map((p, i) => ({ p, i, d: metres(here, p) })).sort((a, b) => a.d - b.d).slice(0, 6);
    const el = $("#map-list");
    if (!el) return;
    el.innerHTML = near.length ? `<small>${esc(T("Nearest"))}</small>` + near.map(({ p, i }) =>
      `<button type="button" class="map-row${p === mapPick ? " on" : ""}" data-i="${i}"><span class="map-ic">${catOf(p.cat)?.[2] || "📍"}</span>` +
      `<span class="t"><b>${esc(placeName(p))}</b><span class="sub">${esc(howFar(p))}${p.level ? ` · ${esc(T("level"))} ${esc(p.level)}` : ""}` +
      `${areaOf(p) ? ` · ${esc(areaOf(p))}` : ""}${p.hours ? ` · ${esc(p.hours)}` : ""}</span></span></button>`).join("")
      : mapData.world ? "" : `<p class="side-empty">${esc(T("No match. Try a gate number like C15, or tap a button above."))}</p>`;
    if (refit && near.length && near.length === 1 && !mapPick) mapPick = near[0].p;
    if (slickOverlay(refit, near)) return;
    if (refit && near.length) fitView([here, ...(mapPick ? [mapPick] : near.map((n) => n.p))]);
    updateHere();
    drawMap();
  }

  function panAndZoom(svg) {   // drag to move, pinch or wheel to zoom (the simple map)
    if (!svg) return;
    const pts = new Map();
    let start = null;
    const scale = () => mapView.w / Math.max(1, svg.getBoundingClientRect().width);
    svg.addEventListener("pointerdown", (e) => { svg.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY]); start = null; });
    svg.addEventListener("pointermove", (e) => {
      if (!pts.has(e.pointerId)) return;
      const prev = pts.get(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY]);
      if (pts.size === 1) { mapView.cx -= (e.clientX - prev[0]) * scale(); mapView.cy -= (e.clientY - prev[1]) * scale(); }
      else if (pts.size === 2) {
        const [a, b] = [...pts.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
        if (start) mapView.w = Math.min(6000, Math.max(60, mapView.w * start / d));
        start = d;
      }
      drawMap();
    });
    const up = (e) => { pts.delete(e.pointerId); start = null; };
    svg.addEventListener("pointerup", up); svg.addEventListener("pointercancel", up);
    svg.addEventListener("wheel", (e) => { e.preventDefault(); mapView.w = Math.min(6000, Math.max(60, mapView.w * (e.deltaY > 0 ? 1.2 : 0.83))); drawMap(); }, { passive: false });
  }
  addEventListener("resize", () => { if (view === "map") { drawMap(); ml?.resize(); } });

  // --- asking -------------------------------------------------------------------------------------
  const photoSends = new Map();   // item -> full photo base64, memory only: the full photo never touches localStorage
  const busy = new Set();         // items being sent or answered right now
  const nextTry = new Map();      // item -> {n, at}: retries back off, so a dead path isn't hammered

  async function deliver(item) {
    if (busy.has(item)) return;
    busy.add(item);
    try {
      const r = await transport.send({ client, q: item.tool ? `[[${item.tool}]] ${item.q}` : item.q, image: photoSends.get(item) || null,
        onText: (t) => { item.partial = t; render(); } });   // AI in this browser streams straight in
      if (r.answer) { Object.assign(item, { answer: r.answer, route: r.route, model: r.model, label: r.label, answeredAt: Date.now() }); }
      else item.id = r.id;
      item.failed = false; photoSends.delete(item); nextTry.delete(item);
    } catch {
      item.failed = true;
      const n = (nextTry.get(item)?.n || 0) + 1;
      nextTry.set(item, { n, at: Date.now() + Math.min(60, 3 * 2 ** (n - 1)) * 1000 });
    } finally { busy.delete(item); }
    save(); render();
  }

  async function ask(text) {
    const q = text.trim() || (photo ? PHOTO_Q : "");
    if (!q) return;
    let chat = current();
    if (!chat) {
      currentId = "c" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
      chat = { id: currentId, title: q.slice(0, 40), created: Date.now(), items: [] };
      chats.unshift(chat);
    }
    view = "chat";
    const item = { q, at: Date.now(), fresh: true };
    if (tool && !photo) { item.tool = tool; item.toolLabel = TOOLS[tool].label; setTool(null); }
    if (photo) { item.thumb = photo.thumb; photoSends.set(item, photo.send); }
    chat.items.push(item); save(); render();
    photo = null; renderPhoto(); grow();
    await deliver(item);
  }

  async function poll() {
    for (const c of chats) for (const a of (c.items || []).filter((x) => x.id && !x.answer)) {
      try {
        const r = await transport.wait(a.id, (a.partial || "").length);
        if (r.state !== "answered" && r.partial && r.partial !== a.partial) { a.partial = r.partial; render(); }
        if (r.state === "answered") { Object.assign(a, { answer: r.answer, route: r.route, model: r.model, label: r.label, answeredAt: Date.now() }); save(); render(); }
      } catch {}
    }
    for (const c of chats) for (const a of (c.items || []).filter((x) => x.failed && !x.id && !x.answer))
      if (Date.now() >= (nextTry.get(a)?.at || 0)) deliver(a);
    setTimeout(poll, 1500);
  }

  async function connect() {
    try { info = await transport.info(); } catch { info = null; }
    if (view === "source") render(); else renderSide();
    setTimeout(connect, 10000);
  }

  const q = $("#q");
  const grow = () => { q.style.height = "42px"; q.style.height = Math.min(q.scrollHeight, 200) + "px";
    $("#send").disabled = !q.value.trim() && !photo; };
  q.addEventListener("input", grow);
  $("#ask").addEventListener("submit", (e) => { e.preventDefault(); const v = q.value; q.value = ""; grow(); ask(v); });
  q.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !narrow()) { e.preventDefault(); $("#ask").requestSubmit(); } });
  $("#suggest").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-n]");
    if (!b) return;
    const s = SUGGEST[+b.dataset.n];
    if (s.view) { go(s.view); return; }
    if (s.photo) { q.value = s.t; grow(); takePhoto(); }
    else ask(s.t);
  });
  save(); render(); connect(); poll();
  return { refresh() { if (view === "source") render(); } };
}

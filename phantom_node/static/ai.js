// PHANTOM's hybrid AI, shared by the station console and the hosted web app.
// Firebase AI Logic hybrid inference: local AI first (Gemini Nano in Chrome, on this machine), the cloud
// (Gemini) only as the fallback. App Check protects every cloud call; Remote Config holds the settings.
//
// Speed, engineered: the SDK starts a brand-new Nano session for every question and re-reads the whole
// instruction text each time, then waits for the whole answer. Here Nano keeps ONE warm session with the
// instructions already read; each question gets a cheap clone of it, and the answer streams out word by
// word, so the first words reach the phone in a second or two.

import { initializeApp } from "./vendor/firebase-app.js";
import { getAI, getGenerativeModel, GoogleAIBackend, InferenceMode } from "./vendor/firebase-ai.js";
import { initializeAppCheck, getLimitedUseToken, ReCaptchaEnterpriseProvider, CustomProvider }
  from "./vendor/firebase-app-check.js";
import { getRemoteConfig, ensureInitialized, fetchAndActivate, getValue } from "./vendor/firebase-remote-config.js";
import { firebaseConfig, CLOUD_MODEL, APP_CHECK_SITE_KEY } from "./firebase-config.js";

const RULES = `You answer questions for people who reach you through PHANTOM, a network that
works when mobile networks are down, overloaded or unaffordable. Answer in the language of the question. Be practical and short:
at most 3 short sentences or a short list, unless more is truly needed. Use plain words. For health questions, give
safe first steps and say clearly when to go to a health centre now. Never invent phone numbers, prices or official rules.
PHANTOM reads your answers aloud and interprets between languages, so never say you cannot speak, hear or
translate. If asked to say something to someone in another language, reply with exactly what to say, in that language.`;
const PHOTO_RULES = `You answer questions for people who reach you through PHANTOM, a network that
works when mobile networks are down, overloaded or unaffordable. A photo is attached to this question.
First say in one sentence what matters in the photo for the question: signs, labels, tickets, injuries, hazards.
Then answer the question itself. Answer in the language of the question. Be practical and short: at most
3 short sentences or a short list. Use plain words. For health questions, give safe first steps and say clearly
when to go to a health centre now. Never invent phone numbers, prices or official rules.`;

// The text models ask Chrome for text input only, so a machine whose Nano can't read images still answers
// text locally. Photo questions use separate models that also accept an image.
const TEXT_INPUTS = [{ type: "text", languages: ["en"] }];
const PHOTO_INPUTS = [{ type: "text", languages: ["en"] }, { type: "image" }];

// Local AI can hang mid-answer (a slow CPU, a model still loading). Never wait forever: after LOCAL_LIMIT_MS
// the answer is given up, so the cloud fallback steps in (or, offline, the question goes back to the queue).
const LOCAL_LIMIT_MS = 60_000;     // online: the cloud can step in after this
const LOCAL_SILENCE_MS = 25_000;   // any time: give up only on 25 s with no new words (includes the first word)
const inTime = (p) => Promise.race([p, new Promise((_, no) =>
  setTimeout(() => no(new Error(`local AI took longer than ${LOCAL_LIMIT_MS / 1000} s`)), LOCAL_LIMIT_MS))]);

// Chromium builds without Gemini Nano ship a stub that says "available" and echoes the prompt back.
const isEcho = (text) => /just echoing back the input/i.test(text);
const NANO = "gemini-nano (chrome)";

/**
 * Give a model's Nano adapter one warm session with `rules` already read, and hand each question a clone.
 * Creating a session and reading the instructions is the slow part on a CPU; a clone costs almost nothing.
 */
function keepWarm(model, rules) {
  const ad = model.chromeAdapter;
  if (!ad || typeof ad.createSession !== "function" || !("LanguageModel" in self)) return { used: () => 0, warm: () => {} };
  let base = null, last = null, usedAt = 0, broken = false;
  const original = ad.createSession.bind(ad);   // the SDK's own way: always there to fall back on
  const make = () => (base ??= LanguageModel.create({
    ...(ad.onDeviceParams?.createOptions || {}),
    initialPrompts: [{ role: "system", content: rules }],
  }).catch((e) => { base = null; throw e; }));
  ad.createSession = async () => {
    usedAt = Date.now();   // Nano is answering this one (warm or not)
    if (!broken) {
      try {
        const s = await (await make()).clone();
        try { last?.destroy(); } catch {}
        last = s;
        return s;
      } catch (e) {   // this Chrome won't take the warm session: never let that stop local AI
        broken = true;
        console.warn("PHANTOM: warm Nano session refused, using the normal session instead:", e);
      }
    }
    return original();
  };
  return { used: () => usedAt, warm: () => { if (!broken) make().catch((e) => { broken = true; console.warn("PHANTOM: warm Nano session refused:", e); }); } };
}

/**
 * Run one model, streaming: `onText(textSoFar)` as words arrive. Returns the whole text.
 * `idleMs`: give up only if the model goes SILENT that long. A slow model that is still writing always
 * finishes; a hung one is dropped. (A total time limit cut long offline answers off and restarted them.)
 */
async function stream(model, parts, onText, idleMs = 0) {
  let timer = null, fail = null;
  const silence = new Promise((_, no) => { fail = no; });
  const kick = () => { if (!idleMs) return; clearTimeout(timer);
    timer = setTimeout(() => fail(new Error(`local AI went silent for ${idleMs / 1000} s`)), idleMs); };
  try { return await (idleMs ? Promise.race([run(), silence]) : run()); } finally { clearTimeout(timer); }
  async function run() {
  kick();
  const r = await model.generateContentStream(parts);
  kick();
  let text = "";
  for await (const chunk of r.stream) {
    kick();
    let t = "";
    try { t = chunk.text(); } catch {}
    if (!t) continue;
    text = t.startsWith(text) && text ? t : text + t;   // some Chrome versions send the whole text so far
    onText?.(text);
  }
  if (!text) { try { text = (await r.response).text(); } catch {} }
  return text;
  }
}

/**
 * Set up Firebase, App Check, Remote Config and the models.
 * `debugToken`: an App Check debug token registered in the Firebase console (a station uses one). Without
 * it, the reCAPTCHA Enterprise site key is used (the hosted site). With neither, this browser makes a
 * debug token to register.
 */
export async function createAI({ debugToken = null } = {}) {
  const app = initializeApp(firebaseConfig);

  // --- App Check -----------------------------------------------------------------------------------
  if (debugToken || !APP_CHECK_SITE_KEY) {
    try { debugToken ||= localStorage.getItem("phantom-appcheck-debug"); } catch {}
    if (!debugToken) { debugToken = crypto.randomUUID(); try { localStorage.setItem("phantom-appcheck-debug", debugToken); } catch {} }
    self.FIREBASE_APPCHECK_DEBUG_TOKEN = debugToken;
  }
  const appCheck = initializeAppCheck(app, {
    provider: APP_CHECK_SITE_KEY && !debugToken ? new ReCaptchaEnterpriseProvider(APP_CHECK_SITE_KEY)
      : new CustomProvider({ getToken: () => Promise.reject(new Error("debug mode")) }),   // never called in debug mode
    isTokenAutoRefreshEnabled: true,
  });

  // --- Remote Config: settings changed in the Firebase console, with no redeploy ------------------
  // This browser keeps the last settings it fetched, so with no internet it uses those, or these defaults.
  const DEFAULTS = { cloud_model: CLOUD_MODEL, answer_rules: RULES, photo_rules: PHOTO_RULES };
  const rc = getRemoteConfig(app);
  rc.settings.minimumFetchIntervalMillis = 10 * 60 * 1000;   // look for changes at most every 10 minutes
  rc.settings.fetchTimeoutMillis = 4000;
  rc.defaultConfig = DEFAULTS;
  try { await ensureInitialized(rc); if (navigator.onLine) await fetchAndActivate(rc); } catch {}
  const setting = (k) => getValue(rc, k).asString() || DEFAULTS[k];
  const cloudModel = setting("cloud_model");
  const rules = { text: setting("answer_rules"), photo: setting("photo_rules") };
  const rcFrom = Object.keys(DEFAULTS).filter((k) => getValue(rc, k).getSource() === "remote");

  // --- models --------------------------------------------------------------------------------------
  // Replay protection is on in the Firebase console: every cloud call needs a fresh single-use App Check
  // token, so a token copied off the network can't be used again. The rules reach the cloud as the system
  // instruction and Nano through its warm session, so a question is sent on its own: less to read, faster.
  const ai = getAI(app, { backend: new GoogleAIBackend(), useLimitedUseAppCheckTokens: true });
  const hybrid = (inputs, sys) => getGenerativeModel(ai, { mode: InferenceMode.PREFER_ON_DEVICE,
    inCloudParams: { model: cloudModel, systemInstruction: sys }, onDeviceParams: { createOptions: { expectedInputs: inputs } } });
  const device = (inputs) => getGenerativeModel(ai, { mode: InferenceMode.ONLY_ON_DEVICE,
    onDeviceParams: { createOptions: { expectedInputs: inputs } } });
  const cloud = (sys) => getGenerativeModel(ai, { mode: InferenceMode.ONLY_IN_CLOUD, inCloudParams: { model: cloudModel, systemInstruction: sys } });
  const models = {
    text: { hybrid: hybrid(TEXT_INPUTS, rules.text), device: device(TEXT_INPUTS), cloud: cloud(rules.text) },
    photo: { hybrid: hybrid(PHOTO_INPUTS, rules.photo), device: device(PHOTO_INPUTS), cloud: cloud(rules.photo) },
  };
  const warmth = {
    text: { hybrid: keepWarm(models.text.hybrid, rules.text), device: keepWarm(models.text.device, rules.text) },
    photo: { hybrid: keepWarm(models.photo.hybrid, rules.photo), device: keepWarm(models.photo.device, rules.photo) },
  };
  const stub = () => Object.assign(new Error("this browser's on-device model is a test stub: use Google Chrome"), { stub: true });

  // --- Chrome's other built-in AI: small, dedicated, offline, much faster than Nano for their one job ----
  // Their language packs download once; Chrome only allows that after a click, so a station that meets a
  // new language answers with Nano meanwhile and fetches the pack on the next click (fetchPending()).
  const short = (tag) => (/^zh-(hk|tw|hant)/i.test(tag) ? "zh-Hant" : String(tag || "en").split("-")[0].toLowerCase());
  const translators = new Map(), pending = new Set();
  let summarizer = null;
  async function chromeTranslator(from, to) {
    if (!("Translator" in self)) return null;
    const key = `${from}>${to}`;
    if (translators.has(key)) return translators.get(key);
    const a = await Translator.availability({ sourceLanguage: from, targetLanguage: to }).catch(() => "unavailable");
    if (a !== "available") { if (a !== "unavailable") pending.add(key); return null; }
    const t = await Translator.create({ sourceLanguage: from, targetLanguage: to });
    translators.set(key, t);
    return t;
  }
  async function detect(text) {
    if (!("LanguageDetector" in self)) return null;
    try {
      if ((await LanguageDetector.availability()) !== "available") { pending.add("detector"); return null; }
      const best = (await (await LanguageDetector.create()).detect(text))[0];
      return best && best.confidence > 0.5 ? best.detectedLanguage : null;
    } catch { return null; }
  }
  async function chromeSummarizer() {
    if (summarizer) return summarizer;
    if (!("Summarizer" in self)) return null;
    const a = await Summarizer.availability().catch(() => "unavailable");
    if (a !== "available") { if (a !== "unavailable") pending.add("summarizer"); return null; }
    return (summarizer = await Summarizer.create({ type: "key-points", length: "short", format: "plain-text" }));
  }
  const NANO_TOOLS = {
    write: "Write what is asked below, ready to send as it is: short, warm and clear, in the language of the request. Only the text itself.",
    simplify: "Rewrite the text below in very plain, short sentences that anyone can understand, in the same language. Keep every fact. Only the rewritten text.",
    proofread: "Correct the spelling and grammar of the text below, in the same language, keeping its meaning and tone. Only the corrected text.",
    summarize: "Summarize the text below in at most 3 short bullet points, in the same language. Only the points.",
  };
  const LANG_NAMES = { en: "English", zh: "Chinese (Simplified)", "zh-Hant": "Chinese (Traditional)", ar: "Arabic", fr: "French",
    es: "Spanish", hi: "Hindi", ja: "Japanese", ko: "Korean", pt: "Portuguese", ru: "Russian", tr: "Turkish", de: "German",
    it: "Italian", sw: "Swahili", th: "Thai", vi: "Vietnamese" };

  const api = {
    cloudModel, rcFrom, debugToken,

    /**
     * Run a question, or a PHANTOM tool asked for with a marker at the start of the question:
     *   [[translate en-GB>zh-CN]] text   [[summarize]] text   [[write]] request   [[simplify]] text   [[proofread]] text
     * Chrome's dedicated models first (Translator, Summarizer), Gemini Nano otherwise, the cloud last.
     */
    async run({ question, image = null, online = true, onText = null }) {
      // GPS coordinates mean nothing without a map, and Gemini Nano has none: given "13.44, -16.71" it guessed
      // a city on the other side of the world. So say so, every time coordinates are in a question.
      if (/-?\d{1,3}\.\d{3,},\s*-?\d{1,3}\.\d{3,}/.test(question || "")) {
        question += "\n\n(For the assistant: the numbers above are GPS coordinates. You have no map, so you cannot " +
          "know which city, country or place they are. Never name or guess a place from them. Say you received " +
          "the location, and help with what the person needs; if they need to find something, ask what is around them.)";
      }
      const m = /^\[\[(translate|summarize|write|simplify|proofread)\s*([^\]]*)\]\]\s*([\s\S]*)$/i.exec(question || "");
      if (!m || image) return api.answer({ question, image, online, onText });
      const [, toolRaw, arg, text] = m;
      const tool = toolRaw.toLowerCase();
      if (tool === "translate") {
        const [fromTag, toTag] = arg.split(/>|→/).map((s) => s.trim());
        const from = fromTag && fromTag !== "auto" ? short(fromTag) : (await detect(text)) || "en";
        const to = short(toTag || "en");
        if (from === to) return { text, route: "on-device", model: "no translation needed" };
        try {
          const t = await chromeTranslator(from, to);
          if (t) { const out = await t.translate(text); onText?.(out); return { text: out, route: "on-device", model: "chrome translator" }; }
        } catch {}
        return api.answer({ question: `Translate the text below from ${LANG_NAMES[from] || from} into ${LANG_NAMES[to] || to}. ` +
          `Reply with only the translation.\n\nText: ${text}`, online, onText });
      }
      if (tool === "summarize") {
        try {
          const s = await chromeSummarizer();
          if (s) { const out = await s.summarize(text); onText?.(out); return { text: out, route: "on-device", model: "chrome summarizer" }; }
        } catch {}
      }
      return api.answer({ question: `${NANO_TOOLS[tool]}\n\nText: ${text}`, online, onText });
    },

    /** Download the language packs and models that were needed but missing. Call from a click. */
    fetchPending() {
      for (const key of [...pending]) {
        pending.delete(key);
        if (key === "detector") LanguageDetector.create().catch(() => {});
        else if (key === "summarizer") Summarizer.create({ type: "key-points", length: "short", format: "plain-text" }).catch(() => {});
        else { const [from, to] = key.split(">"); Translator.create({ sourceLanguage: from, targetLanguage: to }).catch(() => {}); }
      }
    },

    /** Local AI on this machine: { device: available|downloadable|downloading|unavailable|unsupported|fake, photoLocal } */
    async deviceStatus() {
      if (!("LanguageModel" in self)) return { device: "unsupported", photoLocal: false };
      let d;
      try { d = await LanguageModel.availability({ expectedInputs: TEXT_INPUTS }); } catch { d = "unavailable"; }
      if (d === "available") {
        try {   // prove it is a real model, not the stub (this also warms the session up)
          const r = await models.text.device.generateContent("Reply with the single word: ready");
          if (isEcho(r.response.text())) d = "fake";
        } catch { d = "unavailable"; }
      }
      let photoLocal = false;
      try { photoLocal = d === "available" && await LanguageModel.availability({ expectedInputs: PHOTO_INPUTS }) === "available"; } catch {}
      if (d === "available") {   // ready before the first question, online (hybrid) and offline (device)
        warmth.text.hybrid.warm(); warmth.text.device.warm();
        if (photoLocal) { warmth.photo.hybrid.warm(); warmth.photo.device.warm(); }
      }
      return { device: d, photoLocal };
    },

    /** Download Gemini Nano. Chrome only allows this from a click. `onProgress(0..1)`. */
    downloadLocal(onProgress) { return models.text.device.initializeDeviceModel(onProgress); },

    /** Can this browser get an App Check token for cloud calls? verified | rejected | offline */
    async appCheckStatus() {
      if (!navigator.onLine) return "offline";
      try { const r = await getLimitedUseToken(appCheck); return r.token && !r.internalError ? "verified" : "rejected"; }
      catch { return "rejected"; }
    },

    /**
     * Answer one question. `image`: { mimeType, data (base64) } or null. `online`: false means local only.
     * `onText(textSoFar)` streams the answer as it is written. Returns { text, route: "on-device" | "cloud", model }.
     */
    async answer({ question, image = null, online = true, onText = null }) {
      const parts = image ? [question, { inlineData: image }] : question;
      const kind = image ? "photo" : "text";
      if (online) {
        // Local first, cloud as the fallback. Whether the warm Nano session was used tells us, honestly,
        // which one answered.
        const t0 = Date.now();
        try {
          const text = await inTime(stream(models[kind].hybrid, parts, onText, LOCAL_SILENCE_MS));
          if (warmth[kind].hybrid.used() >= t0) {
            if (isEcho(text)) throw stub();
            return { text, route: "on-device", model: NANO };
          }
          return { text, route: "cloud", model: cloudModel };
        } catch (e) {
          const text = await stream(models[kind].cloud, parts, onText);   // local failed mid-answer: the cloud steps in
          return { text, route: "cloud", model: cloudModel, stub: !!e.stub };
        }
      }
      const text = await stream(models[kind].device, parts, onText, LOCAL_SILENCE_MS);   // offline: only silence stops it
      if (isEcho(text)) throw stub();
      return { text, route: "on-device", model: NANO };
    },
  };
  return api;
}

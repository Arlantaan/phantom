<p align="center"><img src="docs/logo.png" alt="PHANTOM" width="360"></p>

# PHANTOM

**Share AI like you share Wi-Fi. Everyone deserves to know.**

A traveller lands at an airport. They have no local SIM and no data, they don't speak English, and the airport
Wi-Fi is down. Their phone has no AI of its own. PHANTOM still gives them an answer in their own language,
spoken out loud.

One device with local AI becomes a **PHANTOM station** and shares that AI with every phone nearby. Phones link to
it by themselves over **Wi-Fi Direct** (or Bluetooth), with no internet, no password and no sign-up. The station
answers with **Gemini Nano on its own machine** through **Firebase AI Logic hybrid inference**: local AI first,
Gemini in the cloud only as the fallback.

Built for the **#BuildHybridAI** hackathon.

- **Try it in your browser:** https://phantom-251cd.web.app (your own Chrome is the station: Nano first, then the cloud)
- **See the whole system:** [interactive architecture diagram](docs/architecture.html)

## How it works

<p align="center"><img src="docs/architecture.png" alt="PHANTOM architecture: phones reach the station over Wi-Fi Direct or Bluetooth; the station answers with Gemini Nano first and Firebase AI Logic in the cloud only as a fallback" width="900"></p>

1. **The phone asks.** The PHANTOM Android app takes a question by voice, text or photo.
2. **The phone links to the station by itself.** It tries the fastest path that works: the station's
   Wi-Fi Direct link first, then an ordinary Wi-Fi network, then Bluetooth. No network to pick and no password
   to type. Mobile data never lets a phone skip the station: local first, always.
3. **The station queues the question.** A small Python server holds the queue, signs everything into a
   tamper-evident ledger, and answers repeated questions once.
4. **Chrome answers it.** The station's console runs the Firebase AI Logic Web SDK in `PREFER_ON_DEVICE` mode:
   Gemini Nano on the laptop answers, offline. Only when Nano can't answer does Gemini in the cloud step in.
5. **The answer streams back** word by word, and the phone reads it aloud in the traveller's language.

A laptop is the demo station. In a real airport, the station at the information desk would be a proper server
with a GPU.

## Features

- **Local first, cloud as the fallback**, everywhere. Every answer says honestly whether it came from on-device AI or the cloud.
- **Phones with no SIM and no data** get the same AI over Wi-Fi Direct (linked automatically) or Bluetooth.
- **The station's ears**: a phone with no data can't download a speech pack for French or Chinese, so it records instead and the station turns the speech into text, offline (Whisper on the station, about 100 languages, ~1 s).
- **Voice in and out**, and a **hands-free Translator**: the traveller speaks their language, PHANTOM says it in the staff's language, and back.
- **Photos**: point the camera at a sign, a ticket or a label and ask about it. Gemini Nano reads it on the station.
- **Chrome's built-in AI, offline**: Translator, Language Detector and Summarizer, plus write / simplify / proofread through Gemini Nano. **Prepare for offline** downloads every model and 14 languages (to and from English) in advance.
- **Streaming answers** and **shared answers**: a question many people ask is answered once.
- **Stations help each other**: two stations sync questions and answers, and a phone with mobile data can answer for others when no station can.
- **A map that never needs internet**: a world map is built into the app (countries and cities), and a station hands every phone the full one (towns, main roads, rivers) over Wi-Fi Direct, with your live GPS dot and a compass arrow showing which way you face. A station adds street-level detail (every street, building, pharmacy, police station) for where it stands, prepared by itself and handed to phones over Wi-Fi Direct. The places on the map are also given to Gemini Nano as facts, so it never invents a location.

## Firebase

| Product | How PHANTOM uses it |
|---|---|
| **Firebase AI Logic (hybrid inference)** | The station and the hosted app use `PREFER_ON_DEVICE`: Gemini Nano first, Gemini in the cloud as the fallback ([`ai.js`](phantom_node/static/ai.js)). `ONLY_ON_DEVICE` keeps the station offline when its uplink is switched off. |
| **App Check** | Guards every cloud call, with replay protection and single-use tokens. reCAPTCHA Enterprise on the hosted site, a registered debug token on stations and in the app. |
| **Remote Config** | The cloud model and the answer rules for text and photos ([`remoteconfig.template.json`](remoteconfig.template.json)). |
| **Hosting** | The hosted version for anyone to try. |

## Parts

| Folder | What it is |
|---|---|
| [`phantom_node/`](phantom_node) | The station: a Python (FastAPI) server, the station console and shared chat (`static/`), and the Wi-Fi Direct and Bluetooth bridges |
| [`android/`](android) | The PHANTOM Android app (Kotlin): the shared chat, Wi-Fi Direct and Bluetooth links, voice, camera |
| [`tests/`](tests) | Automated tests (`pytest`) |
| [`docs/`](docs) | Logo and architecture diagram |

## Run your own station

You need Windows 10 or 11, Python 3.12+, and Google Chrome on a machine that can run Gemini Nano
(see [Chrome's built-in AI requirements](https://developer.chrome.com/docs/ai/get-started)).

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m phantom_node.listen download
start-phantom.bat
```

`start-phantom.bat` opens the station server, a second station it syncs with, the Bluetooth bridge and the
Wi-Fi Direct link, each in its own window, then opens the console at http://localhost:8080.

1. While online, click **Prepare for offline** in the console until it shows **Ready offline ✓** (Chrome allows one language pack per click).
2. Cloud answers need an App Check debug token: register one in the Firebase console and put it in
   `phantom_node/static/appcheck-debug.local.js` as `export const APP_CHECK_DEBUG_TOKEN = "…";` (git-ignored).
   Without it, the station still answers with local AI. The token must belong to a Firebase project you
   control: see [Run PHANTOM on your own Firebase project](docs/YOUR-OWN-FIREBASE.md).
3. `start-phantom.bat demo` starts a clean station with empty data, which is useful for a demo. Your earlier data is left untouched.

**Phones:** build the app from `android/` (Android Studio, or `gradlew assembleDebug`). It carries a small world
map (countries and cities). The station gives phones the full world map (towns, main roads, rivers; about 190 MB)
over Wi-Fi Direct, in resumable pieces: make it once on the station with
`.venv\Scripts\python tools/extract_world.py 7 maps/world.pmtiles`. For the app's own cloud
fallback, add `phantom.appcheckDebugToken=…` to `android/local.properties`. Open the app near the station and
it links by itself.

**Tests:** `.venv\Scripts\python -m pytest`

## Honest limits

- **Gemini Nano needs a capable machine.** Most phones can't run it, which is exactly why phones borrow a station's AI.
- **The station's AI runs in a Chrome tab**, so the console tab has to stay open.
- **The Android app calls the Firebase AI endpoint directly over HTTPS**, with an App Check token, instead of using the Firebase Android SDK, which timed out on our test phones.
- **No accounts, by design**: a traveller in trouble shouldn't have to sign up. Each phone makes its own signing key, and every message is signed, so it can't be forged or replayed. That proves the same device, not a person's identity.
- **Before a real deployment**, still to do: encryption between phone and station (today the Wi-Fi Direct link is encrypted by WPA2, but the HTTP on top of it is not), rate limits per device, automatic deletion of questions and photos, and a privacy notice.

## License

Apache License 2.0. See [LICENSE](LICENSE).

## Credits

PHANTOM builds on open data and open source:

- **Map data** © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under the Open Database License (ODbL).
- **Map tiles and style**: [Protomaps](https://protomaps.com) (`@protomaps/basemaps`, BSD-3-Clause; PMTiles, BSD-3-Clause).
- **Map engine**: [MapLibre GL JS](https://maplibre.org) (BSD-3-Clause). **Fonts**: Noto Sans (SIL Open Font License).
- **Speech recognition on the station**: [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT) with OpenAI Whisper models (MIT).
- **QR reading**: jsQR (Apache-2.0).
- **AI**: Gemini Nano and Gemini through [Firebase AI Logic](https://firebase.google.com/docs/ai-logic).

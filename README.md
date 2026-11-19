<p align="center"><img src="docs/logo.png" alt="PHANTOM" width="360"></p>

# PHANTOM

**Share AI like you share Wi-Fi. Everyone deserves to know.**

PHANTOM lets one device with local AI share it with everyone nearby: phones with no SIM, no mobile data and
no AI of their own. A PHANTOM station runs Gemini Nano locally through **Firebase AI Logic hybrid inference**
(local AI first, Gemini in the cloud only as the fallback). Phones link to it by themselves over Wi-Fi Direct or
Bluetooth, with no internet needed, and ask by text, voice or photo, in their own language.

Built for the #BuildHybridAI hackathon.

## What it does

- **Local AI first, cloud as the fallback**, everywhere: answers say honestly whether they came from on-device AI or the cloud.
- **Phones with no SIM or data** reach a station over **Wi-Fi Direct** (linked automatically) or **Bluetooth**; the fastest path is chosen.
- **Photos, voice and a hands-free Translator** (speak English, PHANTOM says it in Chinese, and back).
- **Chrome's built-in AI**: Translator, Language Detector, Summarizer, plus write / simplify / proofread through Gemini Nano.
- **Answers stream** word by word; repeated questions are answered once and shared.
- **Trust**: answers are signed by the station, Firebase **App Check** (with replay protection) guards every cloud call,
  settings come from **Remote Config**.

## Parts

| Folder | What it is |
|---|---|
| `phantom_node/` | The station: a Python (FastAPI) server, its console and the shared chat (`static/`), Wi-Fi Direct and Bluetooth bridges |
| `android/` | The PHANTOM Android app (Kotlin): the shared chat, Wi-Fi Direct / Bluetooth links, voice, photos |
| `tests/` | Automated tests (`pytest`) |

## Run a station (Windows, Chrome)

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
start-phantom.bat
```

Then open http://localhost:8080 in Google Chrome and click **Prepare for offline** once while online.

More documentation is on the way.

## License

Apache License 2.0. See [LICENSE](LICENSE).

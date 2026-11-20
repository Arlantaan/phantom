# Firebase in the phone app

The phone asks a PHANTOM station first, always. Only when no station can be reached (or a station hasn't
answered a photo in 2 minutes), and only when the phone has its own internet, does it call Gemini through
Firebase AI Logic itself (`Ai.kt`).

- It calls the Firebase AI Logic endpoint directly over HTTPS. The Firebase Android SDK timed out on our test phones.
- Every call carries a **limited-use App Check token** (`AppCheck.kt`), exchanged from a debug token registered in
  the Firebase console. Put that token in `android/local.properties` as `phantom.appcheckDebugToken=…`
  (git-ignored, never committed).
- Project ID: phantom-251cd. The web API key is in `phantom_node/static/firebase-config.js`.

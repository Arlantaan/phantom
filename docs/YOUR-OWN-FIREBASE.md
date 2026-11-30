# Run PHANTOM on your own Firebase project

PHANTOM's local AI (Gemini Nano in Chrome) needs no Firebase account at all: clone, run `start-phantom.bat`,
and the station answers on its own machine. This guide is for the **cloud fallback**, the hosted web app
and the Android app's own cloud calls. Those need a Firebase project you control, because App Check only
lets in apps registered to that project.

About 20 minutes. The free Spark plan is enough to start (Firebase AI Logic with the Gemini Developer API has a free tier).

## 1. Create the project and turn on AI

1. Go to the [Firebase console](https://console.firebase.google.com) and click **Create a project**.
2. In the left menu open **AI Logic** → **Get started** → choose the **Gemini Developer API**.

## 2. Register the web app

1. Project settings (gear icon) → **Your apps** → **Add app** → Web (`</>`). Any nickname.
2. Copy the `firebaseConfig` values it shows into [`phantom_node/static/firebase-config.js`](../phantom_node/static/firebase-config.js),
   replacing ours. These values identify your project; they are not secrets.
3. Check `CLOUD_MODEL` in the same file is a model your project can use (AI Logic → the model list).

## 3. App Check for the station (debug token)

A station on your own computer proves itself with a **debug token**.

1. Open **App Check** → **Apps** → your web app → **reCAPTCHA Enterprise** (register it; see step 4 for the key,
   or register it later if you only run stations).
2. Click the web app's ⋮ menu → **Manage debug tokens** → **Add debug token** → **Generate token** → Save.
3. Create `phantom_node/static/appcheck-debug.local.js` containing:
   ```js
   export const APP_CHECK_DEBUG_TOKEN = "paste-the-token-here";
   ```
   This file is git-ignored. **Never commit it and never share it**: anyone with it can use your AI quota.
4. Open **App Check** → **APIs** → **Firebase AI Logic** → **Enforce**. Now only your registered apps get answers.

## 4. App Check for a hosted site (reCAPTCHA Enterprise)

Only needed if you publish the web app on the internet.

1. In the [Google Cloud console](https://console.cloud.google.com/security/recaptcha) for the same project,
   create a **reCAPTCHA** key, type **Website**, and add your domains (for example `your-project.web.app`).
2. Paste the key into `APP_CHECK_SITE_KEY` in `firebase-config.js`, and select the same key in
   App Check → your web app → reCAPTCHA Enterprise.
3. To run without a site key (stations only), set `APP_CHECK_SITE_KEY = ""`. The station then uses the debug token.

Tip: if visitors get "App attestation failed", reCAPTCHA scored them as a bot. App Check → your web app →
reCAPTCHA Enterprise lets you set the minimum score (0.5 is normal; lower lets more through, and more abuse).

## 5. Remote Config and Hosting (optional)

Install the [Firebase CLI](https://firebase.google.com/docs/cli), then from the repo folder:

```
firebase login
firebase use --add                       (pick your project; this updates .firebaserc)
firebase deploy --only remoteconfig      (the cloud model and answer rules, from remoteconfig.template.json)
firebase deploy --only hosting           (the web app, at https://YOUR-PROJECT.web.app)
```

## 6. The Android app (optional)

1. Project settings → **Add app** → Android, package name `org.phantom.app`.
2. In [`android/app/src/main/java/org/phantom/app/Ai.kt`](../android/app/src/main/java/org/phantom/app/Ai.kt), replace
   `setProjectId`, `setApplicationId` (the Android app ID) and `setApiKey` with yours.
3. App Check → your Android app → ⋮ → **Manage debug tokens** → add one, and put it in `android/local.properties`:
   ```
   phantom.appcheckDebugToken=paste-the-token-here
   ```
   git-ignored as well. **An APK built with this token carries it inside: don't publish that APK.**
4. Build with Android Studio or `gradlew assembleDebug`.

## 7. The mesh test peer (optional)

[`phantom_node/mesh_peer.py`](../phantom_node/mesh_peer.py) has the project ID in `FIREBASE` and the key in `API_KEY`.
Change both if you use it.

## Check it works

Start the station (`start-phantom.bat`), open the console, switch **Uplink** on, and ask something Nano
can't answer in time, or open the web app in a browser without Gemini Nano. The answer should be labelled **Cloud AI**.
If it says App Check failed, the debug token is missing, mistyped, or not registered to the web app you put in `firebase-config.js`.

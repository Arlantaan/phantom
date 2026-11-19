package org.phantom.app

import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.webkit.JavascriptInterface
import android.webkit.WebView
import org.json.JSONObject
import java.util.Locale

/**
 * Voice for the chat screen. Listening turns speech into text ON THE PHONE (offline where the phone has
 * on-device recognition), so only a few bytes of text travel over Bluetooth, never audio. Speaking reads
 * answers aloud with the phone's own text-to-speech voice, which works offline too.
 * Events go back to the page as window.phantomVoice({ type: "partial" | "final" | "end" | "error", text }).
 */
class Voice(private val activity: Activity, private val web: WebView) {
    companion object { const val MIC_PERMISSION = 8; const val VOICE_SCREEN = 9 }

    private var recognizer: SpeechRecognizer? = null
    private var onDevice = false
    private var wantListen = false   // the user asked to listen while the mic permission prompt was open
    private var listenLang = ""      // language to listen in ("" = the phone's own)
    private var tts: TextToSpeech? = null
    @Volatile private var ttsReady = false

    init {
        tts = TextToSpeech(activity) { status ->
            ttsReady = status == TextToSpeech.SUCCESS
            tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(id: String?) {}
                override fun onDone(id: String?) { emit("spoken") }
                @Deprecated("API < 21") override fun onError(id: String?) { emit("spoken") }
                override fun onStop(id: String?, interrupted: Boolean) { emit("spoken") }
            })
        }
    }

    private fun emit(type: String, text: String = "") {
        val js = JSONObject().put("type", type).put("text", text).toString()
        activity.runOnUiThread { web.evaluateJavascript("window.phantomVoice && window.phantomVoice($js)", null) }
    }

    /** What this phone can do: { listen, offline, speak } */
    @JavascriptInterface
    fun info(): String = JSONObject()
        .put("listen", true)   // always: if the speech service can't be reached directly, Google's voice screen is used
        .put("offline", Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(activity))
        .put("speak", true)
        .toString()

    /** Listen in `lang` (a tag such as "zh-CN"), or "" for the phone's own language. */
    @JavascriptInterface
    fun listen(lang: String) = activity.runOnUiThread {
        listenLang = lang; useOnDevice = true; retries = 0
        if (activity.checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            wantListen = true
            activity.requestPermissions(arrayOf(android.Manifest.permission.RECORD_AUDIO), MIC_PERMISSION)
            return@runOnUiThread
        }
        restart(120)   // a clean start: whatever the last round left behind is cancelled first
    }

    @JavascriptInterface
    fun stopListening() = activity.runOnUiThread { recognizer?.stopListening() }

    /** Called by the activity when the mic permission prompt closes. */
    fun permissionResult(granted: Boolean) {
        if (!wantListen) return
        wantListen = false
        if (granted) restart(150) else emit("error", "PHANTOM needs the microphone to hear you.")
    }

    // One recogniser, reused. Android's recogniser stays "busy" (error 8) for a moment after each round, and
    // creating a new one while the old is still closing makes it worse. So: cancel, wait a beat, start; a
    // busy answer is retried quietly; our own cancel's echo (error 5) is ignored.
    private val handler = android.os.Handler(android.os.Looper.getMainLooper())
    private var useOnDevice = true   // false for this round if the on-device recogniser lacks the language
    private var retries = 0
    private var quietUntil = 0L      // errors from our own cancel arrive until then: ignore them

    private val listener = object : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) { emit("ready") }
        override fun onPartialResults(b: Bundle?) { best(b)?.let { emit("partial", it) } }
        override fun onResults(b: Bundle?) { retries = 0; emit("final", best(b) ?: ""); emit("end") }
        override fun onError(error: Int) {
            val now = System.currentTimeMillis()
            if (error == SpeechRecognizer.ERROR_CLIENT && now < quietUntil) return
            if ((error == SpeechRecognizer.ERROR_RECOGNIZER_BUSY || error == SpeechRecognizer.ERROR_CLIENT) && retries < 4) {
                retries++
                restart(350L * retries); return
            }
            if (error == SpeechRecognizer.ERROR_RECOGNIZER_BUSY || error == SpeechRecognizer.ERROR_CLIENT || error == 11) {
                retries = 0; listenWithVoiceScreen(); return   // still stuck: the phone's own voice screen listens instead
            }
            if (onDevice && (error == 12 || error == 13) && useOnDevice) {   // language not on the phone offline
                useOnDevice = false; retries = 0; restart(200); return
            }
            retries = 0
            emit("error", when (error) {
                SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> "Didn't catch that. Tap the mic and try again."
                SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "PHANTOM needs the microphone to hear you."
                SpeechRecognizer.ERROR_AUDIO -> "The microphone is in use by another app."
                SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT, 12, 13 ->
                    "This phone can't hear ${langName()} offline yet: Settings → search \"offline speech\" → download ${langName()}."
                else -> "Voice hiccup. Tap the mic again."
            })
            emit("end")
        }
        override fun onBeginningOfSpeech() {}
        override fun onRmsChanged(rms: Float) {}
        override fun onBufferReceived(buffer: ByteArray?) {}
        override fun onEndOfSpeech() {}
        override fun onEvent(eventType: Int, params: Bundle?) {}
    }

    private fun langName() = (if (listenLang.isBlank()) Locale.getDefault() else Locale.forLanguageTag(listenLang))
        .getDisplayLanguage(Locale.ENGLISH)

    private fun restart(delayMs: Long) {
        quietUntil = System.currentTimeMillis() + delayMs + 600
        recognizer?.cancel()
        handler.removeCallbacksAndMessages(null)
        handler.postDelayed({ startListening() }, delayMs)
    }

    /**
     * Some phones (often Samsung) don't let apps reach the speech service directly. Then the phone's own
     * voice-input screen listens instead: same result, one extra screen.
     */
    private fun listenWithVoiceScreen() {
        val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, listenLang.ifBlank { Locale.getDefault().toLanguageTag() })
            .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
            .putExtra(RecognizerIntent.EXTRA_PROMPT, "Speak ${langName()}")
        try { @Suppress("DEPRECATION") activity.startActivityForResult(i, VOICE_SCREEN) }
        catch (e: Exception) { emit("error", "This phone has no voice input. Install Google's speech services, or type."); emit("end") }
    }

    /** The voice-input screen closed. */
    fun voiceScreenResult(ok: Boolean, data: Intent?) {
        val text = data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()
        if (ok && !text.isNullOrBlank()) emit("final", text) else emit("error", "Didn't catch that. Tap the mic and try again.")
        emit("end")
    }

    private fun startListening() {
        if (!SpeechRecognizer.isRecognitionAvailable(activity)) { listenWithVoiceScreen(); return }
        // On-device first: no internet needed, and nothing you say leaves the phone.
        val wantOnDevice = useOnDevice && Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(activity)
        if (recognizer == null || onDevice != wantOnDevice) {
            recognizer?.destroy()
            onDevice = wantOnDevice
            recognizer = (if (onDevice) SpeechRecognizer.createOnDeviceSpeechRecognizer(activity)
                          else SpeechRecognizer.createSpeechRecognizer(activity)).also { it.setRecognitionListener(listener) }
        }
        recognizer?.startListening(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, listenLang.ifBlank { Locale.getDefault().toLanguageTag() })
            .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true))
    }

    private fun best(b: Bundle?) = b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()

    /** Read text aloud. `lang`: a language tag such as "en-GB", or "" for the phone's own language. */
    @JavascriptInterface
    fun speak(text: String, lang: String) {
        val t = tts ?: return
        if (!ttsReady) { emit("error", "The phone's voice is still starting. Try again in a moment."); return }
        val locale = if (lang.isBlank()) Locale.getDefault() else Locale.forLanguageTag(lang)
        if (t.setLanguage(locale) < TextToSpeech.LANG_AVAILABLE) {
            emit("speak-error", "This phone has no ${locale.getDisplayLanguage(Locale.ENGLISH)} voice yet: Settings → " +
                "search \"Text-to-speech\" → install the voice data for that language.")
        }
        t.speak(text.take(3900), TextToSpeech.QUEUE_FLUSH, null, "phantom")
    }

    @JavascriptInterface
    fun stopSpeaking() { tts?.stop() }

    fun close() { handler.removeCallbacksAndMessages(null); recognizer?.destroy(); recognizer = null; tts?.shutdown(); tts = null }
}

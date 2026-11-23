package org.phantom.app

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Build
import com.google.firebase.ai.FirebaseAI
import com.google.firebase.ai.InferenceMode
import com.google.firebase.ai.InferenceSource
import com.google.firebase.ai.OnDeviceConfig
import com.google.firebase.ai.ondevice.DownloadStatus
import com.google.firebase.ai.ondevice.FirebaseAIOnDevice
import com.google.firebase.ai.ondevice.OnDeviceModelStatus
import com.google.firebase.ai.type.PublicPreviewAPI
import com.google.firebase.ai.type.content
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout

/**
 * Gemini Nano on this phone, through Firebase AI Logic hybrid inference (experimental). On phones that have
 * it (recent flagships with Android AICore), PHANTOM answers right here: no station, no SIM, no data. On
 * every other phone it says "not on this phone" and PHANTOM uses a station's local AI, then the cloud.
 *
 * An earlier on-device library took whole apps down on phones without the model, so every call is
 * guarded, and a crash canary switches Nano off for good if a call ever kills the app.
 */
@OptIn(PublicPreviewAPI::class)
class Nano(private val ctx: Context, private val firebaseAi: () -> FirebaseAI) {
    /** checking | ready | downloadable | downloading | unavailable | unsupported | off */
    @Volatile var status = "checking"; private set
    @Volatile var progress: Int? = null; private set
    @Volatile var lastError: String? = null; private set
    /** What the phone itself answered (AVAILABLE, UNAVAILABLE, …), or why the check failed: shown on screen. */
    @Volatile var detail: String = ""; private set
    @Volatile private var checking = false
    @Volatile private var checkedAt = 0L
    val ready get() = status == "ready"

    private val prefs = ctx.getSharedPreferences("nano", Context.MODE_PRIVATE)

    /** Find out (once, in the background) whether this phone has Gemini Nano; fetch it if it can. */
    fun start() {
        if (checking) return
        checking = true; checkedAt = System.currentTimeMillis()
        Thread { try { check() } finally { checking = false } }.apply { isDaemon = true }.start()
    }

    /** Look again (opening the Stations page): a phone's AI service can be slow to wake the first time. */
    fun recheck() {
        if (status in setOf("ready", "downloading", "off", "unsupported")) return
        if (System.currentTimeMillis() - checkedAt < 15_000) return
        start()
    }

    private fun check() {
        if (Build.VERSION.SDK_INT < 26) { status = "unsupported"; detail = "Android ${Build.VERSION.SDK_INT}"; return }
        // The canary: still set means the app died inside a Nano call last time.
        if (prefs.getBoolean("busy", false)) prefs.edit().putBoolean("busy", false).putInt("crashes", prefs.getInt("crashes", 0) + 1).commit()
        if (prefs.getInt("crashes", 0) >= 2) { status = "off"; detail = "stopped after crashes"; return }
        status = "checking"
        val s = guarded { runBlocking { withTimeout(60_000) { FirebaseAIOnDevice.checkStatus() } } }
        detail = s?.toString() ?: (lastError ?: "no answer")
        status = when (s) {
            OnDeviceModelStatus.AVAILABLE -> "ready"
            OnDeviceModelStatus.DOWNLOADABLE -> "downloadable"
            OnDeviceModelStatus.DOWNLOADING -> "downloading"
            null -> "unavailable"
            else -> "unavailable"
        }
        if (status == "downloadable" || status == "downloading") download()
    }

    private fun download() {
        status = "downloading"
        runCatching {   // not under the canary: closing the app mid-download is not a crash
            runBlocking {
                FirebaseAIOnDevice.download().collect { d ->
                    when (d) {
                        is DownloadStatus.DownloadStarted -> progress = 0
                        is DownloadStatus.DownloadInProgress -> progress = progress?.coerceAtLeast(0)   // bytes only; shown as "downloading"
                        is DownloadStatus.DownloadCompleted -> { progress = null; status = "ready" }
                        is DownloadStatus.DownloadFailed -> { progress = null; status = "unavailable"; detail = "download failed: $d" }
                        else -> {}
                    }
                }
            }
        }
        if (status == "downloading") status = runCatching {
            if (runBlocking { FirebaseAIOnDevice.checkStatus() } == OnDeviceModelStatus.AVAILABLE) "ready" else "unavailable"
        }.getOrDefault("unavailable")
    }

    data class Answer(val text: String, val onDevice: Boolean)

    /**
     * Answer with Gemini Nano. `online`: when this phone has its own internet, the call is the hybrid
     * PREFER_ON_DEVICE (Nano first, Gemini in the cloud only if Nano can't); offline it is ONLY_ON_DEVICE.
     * Returns null when Nano isn't on this phone or can't answer, so PHANTOM moves on to a station.
     */
    fun answer(prompt: String, jpegB64: String? = null, online: Boolean = false): Answer? {
        if (!ready) return null
        // A build without App Check (the lab build for remote test phones) never reaches for the cloud.
        val hybrid = online && BuildConfig.APP_CHECK_DEBUG_TOKEN.isNotEmpty()
        val image: Bitmap? = jpegB64?.let { b -> runCatching {
            val bytes = android.util.Base64.decode(b, 0); BitmapFactory.decodeByteArray(bytes, 0, bytes.size) }.getOrNull() }
        if (jpegB64 != null && image == null) return null
        return guarded {
            val model = firebaseAi().generativeModel(modelName = Ai.CLOUD_MODEL,
                onDeviceConfig = OnDeviceConfig(mode = if (hybrid) InferenceMode.PREFER_ON_DEVICE else InferenceMode.ONLY_ON_DEVICE,
                                                maxOutputTokens = 256))
            val r = runBlocking { withTimeout(90_000) {
                model.generateContent(content { image?.let { image(it) }; text(prompt) }) } }
            r.text?.trim()?.takeIf { it.isNotEmpty() }?.let { Answer(it, r.inferenceSource == InferenceSource.ON_DEVICE) }
        }
    }

    /** Run a Nano call with the crash canary set, and never let it throw. */
    private fun <T> guarded(block: () -> T?): T? {
        prefs.edit().putBoolean("busy", true).commit()
        return try { block().also { lastError = null } }
        catch (e: Throwable) { lastError = "${e.javaClass.simpleName}: ${e.message}".take(200); null }
        finally { prefs.edit().putBoolean("busy", false).commit() }
    }
}

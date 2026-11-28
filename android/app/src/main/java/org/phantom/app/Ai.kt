package org.phantom.app

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import com.google.firebase.FirebaseApp
import com.google.firebase.FirebaseOptions
import com.google.firebase.ai.FirebaseAI
import com.google.firebase.ai.GenerativeModel
import com.google.firebase.ai.type.GenerativeBackend
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout

/**
 * Firebase AI Logic on the phone itself: Gemini in the cloud, over the phone's own connection. Formerly hybrid; see below.
 * Used when the phone has a connection of its own (mobile data,
 * any Wi-Fi) and the PHANTOM path can't get an answer: for its own questions, or to answer questions
 * waiting at its gateway.
 */
class Ai(private val ctx: Context) {
    companion object {
        const val CLOUD_MODEL = "gemini-3.5-flash-lite"
        // Project identifiers, not secrets. App Check is the access control (AppCheck.kt).
        private val OPTIONS = FirebaseOptions.Builder()
            .setProjectId("phantom-251cd")
            .setApplicationId("1:418469259473:android:18f1e41b9766258d15fdf0")
            .setApiKey("AIzaSyCsK71HWaReXMKIAO319kVxHyMSYxoITy8")
            .build()

        const val INSTRUCTION = "You answer questions for people who reach you through PHANTOM, " +
            "a network that works without a SIM or mobile data. Answer in the language of the question. Be practical " +
            "and short: at most 6 sentences or a short list. Use plain words. For health questions, give safe first " +
            "steps and say clearly when to go to a health centre now. Never invent phone numbers, prices or official rules. " +
            "PHANTOM reads your answers aloud and interprets between languages, so never say you cannot speak, hear or " +
            "translate.\n\nQuestion: "
        private val TOOL = Regex("""^\[\[(translate|summarize|write|simplify|proofread)\s*([^\]]*)\]\]\s*([\s\S]*)$""", RegexOption.IGNORE_CASE)
        const val PHOTO_NOTE = "A photo is attached. First say what matters in it for the question (signs, labels, " +
            "tickets, injuries, hazards), then answer the question.\n\n"
    }

    private val app: FirebaseApp by lazy {
        FirebaseApp.getApps(ctx).firstOrNull() ?: FirebaseApp.initializeApp(ctx, OPTIONS).also { AppCheck.install(it) }
    }

    private val firebaseAi by lazy { FirebaseAI.getInstance(app, GenerativeBackend.googleAI(), useLimitedUseAppCheckTokens = true) }

    /** Cloud only: works on every phone with internet. */
    private val cloud: GenerativeModel by lazy { firebaseAi.generativeModel(CLOUD_MODEL) }

    /** Gemini Nano on this phone, where it has it (hybrid inference, guarded: see Nano.kt). */
    val nano = Nano(ctx) { firebaseAi }.also { it.start() }

    /** The last reason an answer failed, for the diagnostics panel. */
    @Volatile var lastError: String? = null; private set

    /** Does this phone have a working internet connection of its own right now (any kind)? */
    fun online(): Boolean {
        val cm = ctx.getSystemService(ConnectivityManager::class.java) ?: return false
        val caps = cm.getNetworkCapabilities(cm.activeNetwork ?: return false) ?: return false
        return caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
    }

    data class Result(val text: String, val route: String, val model: String)

    /** Blocking; call from a background thread. Throws if no model can answer. */
    /** Answers are kept short enough to cross any Bluetooth link (and to read on a small screen). */
    private fun trim(t: String): String {
        if (t.length <= 1500) return t
        val cut = t.take(1500)
        val end = maxOf(cut.lastIndexOf(". "), cut.lastIndexOf('\n'))
        return (if (end > 600) cut.take(end + 1) else cut).trim() + " …"
    }

    /** `jpegB64`: an optional photo (base64 JPEG) that Gemini reads together with the question. */
    fun answer(question: String, jpegB64: String? = null): Result =
        answerFull(question, jpegB64).let { it.copy(text = trim(it.text)) }

    @Volatile private var sdkWorks = true   // once the SDK fails on this phone, go straight to the direct call

    private fun answerFull(question: String, jpegB64: String? = null): Result {
        val t0 = System.currentTimeMillis()
        val errors = mutableListOf<String>()
        // 0. Gemini Nano on this phone (hybrid: on-device first; with internet, the SDK's cloud is its fallback).
        nano.answer(prompt(question, jpegB64), jpegB64, online())?.let { n ->
            lastError = null
            return if (n.onDevice) Result(n.text, "on-device", "gemini-nano") else Result(n.text, "cloud", CLOUD_MODEL)
        }
        // 1. The Firebase AI Logic endpoint called directly: the path proven on real phones. Slow mobile data
        //    gets a long wait and a second try before giving up.
        repeat(2) { attempt ->
            try { return Result(rest(question, jpegB64), "cloud", CLOUD_MODEL).also { lastError = null } }
            catch (e: Throwable) { errors += "direct #${attempt + 1}: ${e.javaClass.simpleName}: ${e.message}" }
        }
        // 2. The Firebase AI Logic Android SDK, unless it already failed on this phone.
        if (sdkWorks && jpegB64 == null) try {
            val text = runBlocking { withTimeout(30_000) { cloud.generateContent(prompt(question)) } }.text?.trim().orEmpty()
            if (text.isNotEmpty()) { lastError = null; return Result(text, "cloud", CLOUD_MODEL) }
            errors += "SDK: empty answer"
        } catch (e: Throwable) { sdkWorks = false; errors += "SDK: ${e.javaClass.simpleName}: ${e.message}" }
        lastError = errors.joinToString("; ") + "; after ${(System.currentTimeMillis() - t0) / 1000}s; " + networkReport()
        throw IllegalStateException(lastError)
    }

    fun prompt(question: String, jpegB64: String? = null) = if (jpegB64 == null) tool(question) ?: (INSTRUCTION + question)
        else INSTRUCTION.removeSuffix("Question: ") + PHOTO_NOTE + "Question: " + question

    /**
     * PHANTOM's tool requests ("[[translate en>fr]] text", "[[summarize]] text"...) as a plain prompt, the same
     * wording the station uses. Without this, a phone answering its own translation sent the raw markers.
     */
    private fun tool(question: String): String? {
        val m = TOOL.find(question) ?: return null
        val (name, arg, text) = m.destructured
        return when (name.lowercase()) {
            "translate" -> {
                val parts = arg.split('>', '→').map { it.trim() }
                val from = parts.getOrNull(0).orEmpty().takeIf { it.isNotEmpty() && it != "auto" }
                val to = parts.getOrNull(1).orEmpty().ifEmpty { "en" }
                "Translate the text below ${if (from != null) "from ${language(from)} " else ""}into ${language(to)}. " +
                    "Reply with only the translation: no notes, no quotes, no explanations.\n\nText: $text"
            }
            "summarize" -> "Summarize the text below in at most 3 short bullet points, in the same language. Only the points.\n\nText: $text"
            "write" -> "Write what is asked below, ready to send as it is: short, warm and clear, in the language of the request. Only the text itself.\n\nText: $text"
            "simplify" -> "Rewrite the text below in very plain, short sentences that anyone can understand, in the same language. Keep every fact. Only the rewritten text.\n\nText: $text"
            else -> "Correct the spelling and grammar of the text below, in the same language, keeping its meaning and tone. Only the corrected text.\n\nText: $text"
        }
    }

    private fun language(tag: String): String {
        val l = java.util.Locale.forLanguageTag(tag)
        val name = l.getDisplayLanguage(java.util.Locale.ENGLISH).ifEmpty { tag }
        return when {
            l.language != "zh" -> name
            Regex("(?i)hant|tw|hk|mo").containsMatchIn(tag) -> "Chinese (Traditional Chinese characters)"
            else -> "Chinese (Simplified Chinese characters)"
        }
    }

    private fun rest(question: String, jpegB64: String? = null): String {
        val url = java.net.URL("https://firebasevertexai.googleapis.com/v1beta/projects/phantom-251cd/models/$CLOUD_MODEL:generateContent")
        val c = url.openConnection() as java.net.HttpURLConnection
        c.requestMethod = "POST"; c.connectTimeout = 15_000; c.readTimeout = 60_000; c.doOutput = true
        c.setRequestProperty("Content-Type", "application/json")
        c.setRequestProperty("x-goog-api-key", OPTIONS.apiKey)
        c.setRequestProperty("X-Android-Package", ctx.packageName)
        c.setRequestProperty("X-Firebase-AppCheck", AppCheck.token(app))
        val prompt = prompt(question, jpegB64)
        val parts = org.json.JSONArray().put(org.json.JSONObject().put("text", prompt))
        if (jpegB64 != null) parts.put(org.json.JSONObject().put("inlineData",
            org.json.JSONObject().put("mimeType", "image/jpeg").put("data", jpegB64)))
        val body = org.json.JSONObject().put("contents", org.json.JSONArray().put(org.json.JSONObject()
            .put("role", "user").put("parts", parts)))
        c.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
        val code = c.responseCode
        val text = (if (code < 400) c.inputStream else c.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
        if (code != 200) error("HTTP $code ${text.take(150)}")
        return org.json.JSONObject(text).getJSONArray("candidates").getJSONObject(0).getJSONObject("content")
            .getJSONArray("parts").getJSONObject(0).getString("text").trim()
    }

    /** What the phone's network looks like right now, for the report the gateway receives. */
    private fun networkReport(): String {
        val cm = ctx.getSystemService(ConnectivityManager::class.java)
        val caps = cm?.activeNetwork?.let { cm.getNetworkCapabilities(it) }
        val transport = when {
            caps == null -> "none"
            caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "mobile data"
            caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "wifi"
            else -> "other"
        }
        val saver = when (cm?.restrictBackgroundStatus) {
            ConnectivityManager.RESTRICT_BACKGROUND_STATUS_ENABLED -> "DATA SAVER BLOCKS THIS APP IN BACKGROUND"
            ConnectivityManager.RESTRICT_BACKGROUND_STATUS_WHITELISTED -> "data saver on, app allowed"
            else -> "data saver off"
        }
        val dns = try { java.net.InetAddress.getByName("firebasevertexai.googleapis.com").hostAddress } catch (e: Exception) { "DNS FAILED" }
        return "network=$transport validated=${caps?.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)} $saver dns=$dns"
    }
}

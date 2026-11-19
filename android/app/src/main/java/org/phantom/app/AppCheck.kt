package org.phantom.app

import com.google.android.gms.tasks.Task
import com.google.android.gms.tasks.Tasks
import com.google.firebase.FirebaseApp
import com.google.firebase.appcheck.AppCheckProvider
import com.google.firebase.appcheck.AppCheckProviderFactory
import com.google.firebase.appcheck.AppCheckToken
import com.google.firebase.appcheck.FirebaseAppCheck
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/**
 * App Check for Firebase AI Logic. PHANTOM's APK is side-loaded (not from the Play Store), so it uses
 * an App Check debug token, which the hackathon rules allow: the token is registered once in the Firebase
 * console and traded here for a short-lived App Check token. Same exchange as the web SDK's debug mode.
 *
 * Replay protection is on in the Firebase console, so every token is single-use (limited-use): a token
 * copied off the network can't be used again.
 */
object AppCheck {
    private val io = Executors.newSingleThreadExecutor()

    private class Token(private val token: String, private val expires: Long) : AppCheckToken() {
        override fun getToken() = token
        override fun getExpireTimeMillis() = expires
    }

    private class DebugExchange(private val app: FirebaseApp) : AppCheckProvider {
        override fun getToken(): Task<AppCheckToken> = Tasks.call(io) {
            val secret = BuildConfig.APP_CHECK_DEBUG_TOKEN
            require(secret.isNotEmpty()) { "no App Check debug token in this build (local.properties)" }
            val o = app.options
            val url = java.net.URL("https://firebaseappcheck.googleapis.com/v1/projects/${o.projectId}/apps/" +
                "${o.applicationId}:exchangeDebugToken?key=${o.apiKey}")
            val c = url.openConnection() as java.net.HttpURLConnection
            c.requestMethod = "POST"; c.connectTimeout = 15_000; c.readTimeout = 30_000; c.doOutput = true
            c.setRequestProperty("Content-Type", "application/json")
            c.outputStream.use { it.write(org.json.JSONObject().put("debug_token", secret).put("limited_use", true).toString().toByteArray()) }
            val code = c.responseCode
            val body = (if (code < 400) c.inputStream else c.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
            if (code != 200) error("App Check: HTTP $code ${body.take(120)}")
            val json = org.json.JSONObject(body)
            val ttl = json.optString("ttl", "3600s").removeSuffix("s").toDoubleOrNull() ?: 3600.0
            Token(json.getString("token"), System.currentTimeMillis() + (ttl * 1000).toLong()) as AppCheckToken
        }
    }

    /** Call once, right after FirebaseApp is initialised and before any Firebase AI call. */
    fun install(app: FirebaseApp) {
        FirebaseAppCheck.getInstance(app).installAppCheckProviderFactory(AppCheckProviderFactory { DebugExchange(it) })
    }

    /** A fresh single-use App Check token for one direct REST call. Blocking. */
    fun token(app: FirebaseApp): String =
        Tasks.await(FirebaseAppCheck.getInstance(app).limitedUseAppCheckToken, 30, TimeUnit.SECONDS).token
}

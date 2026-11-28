package org.phantom.app

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.KeyFactory
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.MessageDigest
import java.security.PrivateKey
import java.security.PublicKey
import java.security.Signature
import java.security.spec.ECGenParameterSpec
import java.security.spec.X509EncodedKeySpec
import java.util.UUID

/**
 * PHANTOM protocol v1 on Android. Must produce byte-for-byte the same canonical JSON as
 * phantom_node/protocol.py (keys sorted, no spaces, non-ASCII kept as UTF-8).
 */
object Canonical {
    fun str(s: String): String {
        val b = StringBuilder("\"")
        for (c in s) when (c) {
            '"' -> b.append("\\\""); '\\' -> b.append("\\\\")
            '\n' -> b.append("\\n"); '\r' -> b.append("\\r"); '\t' -> b.append("\\t")
            '\b' -> b.append("\\b"); '\u000C' -> b.append("\\f")
            else -> if (c < ' ') b.append(String.format("\\u%04x", c.code)) else b.append(c)
        }
        return b.append('"').toString()
    }

    /** Values: String, Long/Int, or Map<String, Any?> (sorted on output). */
    fun of(v: Any?): String = when (v) {
        null -> "null"
        is String -> str(v)
        is Int, is Long -> v.toString()
        is Map<*, *> -> v.keys.map { it as String }.sorted()
            .joinToString(",", "{", "}") { k -> str(k) + ":" + of(v[k]) }
        else -> error("unsupported type ${v::class}")
    }
}

/** This phone's identity: a P-256 key made on the phone, kept in the Android Keystore. No SIM, no account. */
class Identity(ctx: Context) {
    private val alias = "phantom-device"
    private val prefs = ctx.getSharedPreferences("phantom", Context.MODE_PRIVATE)
    private val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }

    init {
        if (!ks.containsAlias(alias)) {
            KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, "AndroidKeyStore").apply {
                initialize(KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_SIGN)
                    .setAlgorithmParameterSpec(ECGenParameterSpec("secp256r1"))
                    .setDigests(KeyProperties.DIGEST_SHA256).build())
            }.generateKeyPair()
        }
    }

    private val privateKey get() = ks.getKey(alias, null) as PrivateKey
    val spki: ByteArray get() = ks.getCertificate(alias).publicKey.encoded
    val id: String by lazy { fingerprint(spki) }

    @Synchronized fun nextSeq(): Long {
        val n = prefs.getLong("seq", 0) + 1
        prefs.edit().putLong("seq", n).commit()   // commit, not apply: a seq must never be reused after a crash
        return n
    }

    fun ask(question: String, lang: String = "en") = sign("ask", mapOf("q" to question, "lang" to lang))

    /** A message to another person, addressed by their PHANTOM number. */
    fun msg(to: String, text: String) = sign("msg", mapOf("to" to to, "text" to text))

    /** An answer this phone produced for someone's question, signed so anyone can check who answered. */
    fun ans(forId: String, text: String, route: String, model: String) =
        sign("ans", mapOf("for" to forId, "text" to text, "route" to route, "model" to model))

    /** Sign arbitrary canonical bytes with this phone's key (used for answers it produces for others). */
    fun signBytes(data: ByteArray): String = b64(Signature.getInstance("SHA256withECDSA").run {
        initSign(privateKey); update(data); sign()
    })

    private fun sign(kind: String, body: Map<String, String>): JSONObject {
        val fields = linkedMapOf<String, Any?>(
            "v" to 1L, "id" to UUID.randomUUID().toString(), "kind" to kind, "device" to id,
            "pub" to b64(spki), "seq" to nextSeq(), "ts" to System.currentTimeMillis(), "body" to body)
        val sig = Signature.getInstance("SHA256withECDSA").run {
            initSign(privateKey); update(Canonical.of(fields).toByteArray(Charsets.UTF_8)); sign()
        }
        return JSONObject().apply {
            fields.forEach { (k, v) -> put(k, if (v is Map<*, *>) JSONObject(v) else v) }
            put("sig", b64(sig))
        }
    }

    companion object {
        fun b64(b: ByteArray): String = Base64.encodeToString(b, Base64.NO_WRAP)
        fun fingerprint(spki: ByteArray): String = Base64.encodeToString(
            MessageDigest.getInstance("SHA-256").digest(spki).copyOf(16),
            Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)
    }
}

/**
 * One item in this phone's PHANTOM history, persisted so nothing is lost offline.
 * kind: "ask" (a question to the AI), "msg" (a message this phone sent), "in" (a message it received).
 * state: outbox (waiting for a path) | sent | answered | received | refused: <reason>
 */
data class Ask(
    val id: String, val question: String, val envelope: String, var state: String,
    var answer: String? = null, var route: String? = null, var verified: Boolean = false, val at: Long,
    val kind: String = "ask", val peer: String? = null,
) {
    fun toJson() = JSONObject().put("id", id).put("question", question).put("envelope", envelope).put("state", state)
        .put("answer", answer).put("route", route).put("verified", verified).put("at", at).put("kind", kind).put("peer", peer)

    companion object {
        fun from(o: JSONObject) = Ask(o.getString("id"), o.getString("question"), o.getString("envelope"),
            o.getString("state"), o.optString("answer").ifEmpty { null }, o.optString("route").ifEmpty { null },
            o.optBoolean("verified"), o.getLong("at"), o.optString("kind", "ask"), o.optString("peer").ifEmpty { null })
    }
}

class Outbox(ctx: Context) {
    private val prefs = ctx.getSharedPreferences("phantom", Context.MODE_PRIVATE)
    val items: MutableList<Ask> = JSONArray(prefs.getString("asks", "[]")).let { a ->
        MutableList(a.length()) { Ask.from(a.getJSONObject(it)) }
    }

    fun snapshot(): List<Ask> = synchronized(this) { items.toList() }
    fun add(a: Ask) { synchronized(this) { items.add(0, a) }; save() }
    fun has(id: String) = synchronized(this) { items.any { it.id == id } }

    var inboxCursor: Int
        get() = prefs.getInt("inbox_cursor_" + gateway, 0)
        set(v) { prefs.edit().putInt("inbox_cursor_" + gateway, v).apply() }

    @Synchronized fun save() {
        prefs.edit().putString("asks", JSONArray(items.map { it.toJson() }).toString()).commit()
    }

    var gateway: String
        get() = prefs.getString("gateway", "http://127.0.0.1:8080")!!
        set(v) { prefs.edit().putString("gateway", v.trimEnd('/')).apply() }

    /** The gateway operator's key, pinned the first time we meet it (trust on first use). */
    var operatorPub: String?
        get() = prefs.getString("operator_pub", null)
        set(v) { prefs.edit().putString("operator_pub", v).apply() }
}

/** The hop to a PHANTOM gateway. Today: HTTP over the local link. Later: the same envelopes over Nearby. */
class Link(private val outbox: Outbox, private val radio: Radio? = null,
           /** The phone's Wi-Fi network, even one with no internet. Station traffic is pinned to it. */
           private val wifi: () -> android.net.Network? = { null },
           /** The station's address on its own Wi-Fi Direct link, while the phone is linked to it. */
           private val direct: () -> String? = { null },
           /** The local-only network to that link, when it was joined that way (traffic is pinned to it). */
           private val directNet: () -> android.net.Network? = { null }) {

    /** Open a connection on the Wi-Fi network itself. A Wi-Fi with no internet is still the fastest way to a
     *  station, but Android would otherwise send the request over mobile data, where the station isn't. */
    private fun open(url: String, pin: Boolean = true): HttpURLConnection {
        val u = URL(url)
        return ((if (pin) wifi()?.openConnection(u) else null) ?: u.openConnection()) as HttpURLConnection
    }

    class Unreachable(msg: String) : Exception(msg)

    @Volatile private var wifiOkAt = 0L        // when Wi-Fi last reached the station
    @Volatile var wifiMs = 0L; private set     // how long that took (round trip)
    @Volatile var bluetoothMs = 0L; private set
    @Volatile private var lastWifiProbe = 0L

    /** How the phone reached the gateway last time: "Wi-Fi" or "Bluetooth". */
    @Volatile var via = "Wi-Fi"; private set

    /**
     * The fastest path that works, every time. Wi-Fi is 10-50x faster than Bluetooth, so it goes first
     * whenever it reached the station recently; big messages (photos) insist on it even longer. Bluetooth
     * is the fallback: it needs no Wi-Fi network at all. A path that fails is dropped at once for the other.
     */
    private fun call(method: String, path: String, body: String? = null, timeoutMs: Int = 4000): Pair<Int, String> {
        // Fastest first: the station's own Wi-Fi Direct link, then the Wi-Fi network, then Bluetooth.
        direct()?.let { ip ->
            try { return http(method, path, body, timeoutMs, connectMs = 1_500, base = "http://$ip:8080") }
            catch (_: Unreachable) { }
        }
        val big = (body?.length ?: 0) > 4_000
        val wifiFresh = System.currentTimeMillis() - wifiOkAt < (if (big) 300_000 else 30_000)
        val bluetooth = radio?.ready == true
        if (wifiFresh || !bluetooth) {
            try { return http(method, path, body, timeoutMs, connectMs = if (bluetooth) 1_500 else 3_000) }
            catch (e: Unreachable) { wifiOkAt = 0; if (!bluetooth) throw e }   // Wi-Fi gone: Bluetooth now
        }
        var last: Unreachable? = null
        repeat(3) { attempt ->
            val t0 = System.currentTimeMillis()
            try { return radio!!.call(method, path, body, timeoutMs).also { via = "Bluetooth"; bluetoothMs = System.currentTimeMillis() - t0 } }
            catch (e: Unreachable) { last = e; if (attempt < 2) Thread.sleep(300) }
        }
        if (!wifiFresh) runCatching { return http(method, path, body, timeoutMs, connectMs = 1_500) }   // one last try
        throw Unreachable("Bluetooth: ${last?.message}")
    }

    private fun http(method: String, path: String, body: String?, timeoutMs: Int, connectMs: Int,
                     base: String? = null): Pair<Int, String> {
        val t0 = System.currentTimeMillis()
        try {
            // A Wi-Fi Direct link is not one of Android's networks: talk to it directly, unpinned.
            val c = if (base != null) ((directNet()?.openConnection(URL(base + path))) ?: open(base + path, pin = false)) as HttpURLConnection
                    else open(outbox.gateway + path)
            c.requestMethod = method; c.connectTimeout = connectMs; c.readTimeout = timeoutMs
            if (body != null) {
                c.doOutput = true; c.setRequestProperty("Content-Type", "application/json")
                c.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            }
            val code = c.responseCode
            val text = (if (code < 400) c.inputStream else c.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
            via = if (base != null) "Wi-Fi Direct" else "Wi-Fi"
            if (base == null) wifiOkAt = System.currentTimeMillis()
            wifiMs = System.currentTimeMillis() - t0
            return code to text
        } catch (e: java.io.IOException) {
            throw Unreachable(e.message ?: "no path to a gateway")
        }
    }

    /** A quick look for the station over Wi-Fi (the last known address, then the usual local hops). */
    private fun probeWifi(): JSONObject? {
        lastWifiProbe = System.currentTimeMillis()
        for (g in linkedSetOf(outbox.gateway) + CANDIDATES) {
            val keep = outbox.gateway
            outbox.gateway = g
            try { return JSONObject(http("GET", "/v1/info", null, 1_500, connectMs = 700).second) }
            catch (_: Exception) { outbox.gateway = keep }
        }
        return null
    }

    fun info(): JSONObject = JSONObject(call("GET", "/v1/info").second)

    /**
     * Find a gateway: the last one that worked first, then the known local hops
     * (a USB-forwarded gateway, an emulator's host). Returns its info, or throws Unreachable.
     */
    fun discover(): JSONObject {
        // Wi-Fi first, the fastest path. While Bluetooth already works, Wi-Fi is still re-checked every 10 s,
        // so the phone moves to Wi-Fi within seconds of walking into range.
        direct()?.let { ip -> runCatching { return JSONObject(http("GET", "/v1/info", null, 1_500, 1_000, base = "http://$ip:8080").second) } }
        val bluetooth = radio?.ready == true
        if (!bluetooth || System.currentTimeMillis() - lastWifiProbe > 10_000) probeWifi()?.let { return it }
        if (bluetooth) try { return info() } catch (_: Exception) { }
        var last: Exception = Unreachable("no path to a gateway")
        // Nothing known answered: look for a PHANTOM cell on the local network the phone has joined.
        val now = System.currentTimeMillis()
        if (now - lastScan > 15_000) {
            lastScan = now
            scanLocalNetwork()?.let { outbox.gateway = it; return info() }
        }
        throw last
    }

    private var lastScan = 0L

    /** Ask every address on this phone's local networks whether it is a PHANTOM gateway. ~2-4 s. */
    private fun scanLocalNetwork(): String? {
        val prefixes = java.net.NetworkInterface.getNetworkInterfaces().toList()
            // Wi-Fi interfaces only. A mobile network also has private addresses (10.x), and scanning 254 of them
            // over mobile data every 15 s found nothing and wasted the phone's data and threads.
            .filter { it.isUp && !it.isLoopback && WIFI_IF.any { p -> it.name.startsWith(p) } }
            .flatMap { it.inetAddresses.toList() }
            .filterIsInstance<java.net.Inet4Address>().filter { it.isSiteLocalAddress }
            .map { it.hostAddress!!.substringBeforeLast('.') }.distinct()
        if (prefixes.isEmpty()) return null
        val pool = scanPool
        run {
            val jobs = prefixes.flatMap { p -> (1..254).map { "http://$p.$it:8080" } }.map { url ->
                pool.submit<String?> {
                    try {
                        val c = open("$url/v1/info")
                        c.connectTimeout = 400; c.readTimeout = 800
                        if (c.responseCode == 200 && JSONObject(c.inputStream.bufferedReader().readText()).has("node")) url else null
                    } catch (_: Exception) { null }
                }
            }
            val found = jobs.firstNotNullOfOrNull { runCatching { it.get() }.getOrNull() }
            jobs.forEach { it.cancel(true) }   // found it: the rest of the addresses are skipped
            return found
        }
    }

    // One pool for every scan, made once. Each scan used to make 48 new threads (every 15 s while no station
    // answered), the biggest thread spike in the app, while it was crashing with "pthread_create failed".
    // 24 threads try all 254 addresses in about 4 s at worst; idle, they go away.
    private val scanPool = java.util.concurrent.ThreadPoolExecutor(24, 24, 10, java.util.concurrent.TimeUnit.SECONDS,
        java.util.concurrent.LinkedBlockingQueue()).apply { allowCoreThreadTimeOut(true) }

    companion object {
        private val WIFI_IF = listOf("wlan", "swlan", "p2p", "ap", "eth")   // Wi-Fi, Wi-Fi Direct, hotspot, emulators
        // USB-forwarded gateway, Android Studio emulator host, Nox emulator host
        val CANDIDATES = listOf("http://192.168.137.1:8080",   // a Windows station on its own Wi-Fi Direct link
            "http://127.0.0.1:8080", "http://10.0.2.2:8080", "http://172.16.102.2:8080")
    }

    /** Returns null on success, or the gateway's refusal reason. Throws Unreachable when there is no path. */
    fun send(envelope: String): String? {
        val (code, text) = call("POST", "/v1/messages", envelope)
        return if (code in 200..299) null else runCatching {
            JSONObject(text).getJSONObject("detail").getString("code") }.getOrDefault("http $code")
    }

    /** Offer this phone's own connection to answer a question waiting at the gateway. Null if none waiting. */
    fun uplinkClaim(me: String): JSONObject? {
        val (code, text) = call("POST", "/v1/uplink/claim", JSONObject().put("device", me).toString())
        return if (code == 200) JSONObject(text) else null
    }

    fun uplinkAnswer(body: JSONObject): Boolean = call("POST", "/v1/uplink/answer", body.toString(), 8000).first == 200

    /** Tell the gateway what went wrong on this phone, so the operator can see it without the phone. */
    fun report(me: String, text: String) {
        runCatching { call("POST", "/v1/report", JSONObject().put("device", me).put("text", text.take(500)).toString()) }
    }

    /** Mesh swap with the gateway, started by the phone (the direction proven to work over every link). */
    fun meshSync(ids: List<String>, hops: Int): JSONObject? {
        val (code, text) = call("POST", "/v1/mesh/sync",
            JSONObject().put("ids", org.json.JSONArray(ids)).put("hops", hops).toString(), 10_000)
        return if (code == 200) JSONObject(text) else null
    }

    fun meshPush(items: List<JSONObject>, me: String): Boolean =
        call("POST", "/v1/mesh/push", JSONObject().put("items", org.json.JSONArray(items)).put("peer", me).toString(), 10_000).first == 200

    /** Messages for this phone that reached its gateway. Long-polls up to waitS seconds. */
    fun inbox(me: String, since: Int, waitS: Int): JSONObject? {
        val (code, text) = call("GET", "/v1/inbox/$me?since=$since&wait=$waitS", timeoutMs = (waitS + 5) * 1000)
        return if (code == 200) JSONObject(text) else null
    }

    /** Check a received envelope: the sender's id matches their key, and their signature is valid. */
    fun verifyEnvelope(e: JSONObject): Boolean = runCatching {
        val pubBytes = Base64.decode(e.getString("pub"), 0)
        if (Identity.fingerprint(pubBytes) != e.getString("device")) return false
        val b = e.getJSONObject("body")
        val fields = mapOf("v" to e.getLong("v"), "id" to e.getString("id"), "kind" to e.getString("kind"),
            "device" to e.getString("device"), "pub" to e.getString("pub"), "seq" to e.getLong("seq"),
            "ts" to e.getLong("ts"), "body" to b.keys().asSequence().associateWith { b.getString(it) })
        val pub = KeyFactory.getInstance("EC").generatePublic(X509EncodedKeySpec(pubBytes))
        Signature.getInstance("SHA256withECDSA").run {
            initVerify(pub); update(Canonical.of(fields).toByteArray(Charsets.UTF_8)); verify(Base64.decode(e.getString("sig"), 0))
        }
    }.getOrDefault(false)

    /**
     * A photo question for the station's own AI. The photo travels to the station (over Bluetooth it is split
     * into packets and rebuilt there) and stays on that station. Returns the station's question id.
     */
    fun guestAsk(client: String, question: String, jpegB64: String): String {
        val body = JSONObject().put("client", client).put("q", question).put("image", jpegB64).toString()
        val (code, text) = call("POST", "/v1/guest/ask", body, 20_000)
        if (code != 201) throw Unreachable("station refused the photo: http $code ${text.take(80)}")
        return JSONObject(text).getString("id")
    }

    /**
     * The station's ears: this phone can't understand `lang` offline (no speech pack, no data to fetch one),
     * so it sends the recording (base64 of 16 kHz mono 16-bit audio) and the station turns it into text.
     */
    fun hear(lang: String, pcmB64: String): String {
        val body = JSONObject().put("lang", lang).put("pcm", pcmB64).toString()
        val (code, text) = call("POST", "/v1/listen", body, 60_000)
        if (code == 503) throw Unreachable("the station has no speech model yet")
        if (code != 200) throw Unreachable("the station couldn't hear it (http $code)")
        return JSONObject(text).optString("text")
    }

    /** The station's map (JSON), or null if this station has none. */
    fun stationMap(id: String): String? {
        val (code, text) = call("GET", "/v1/map?id=$id", timeoutMs = 30_000)
        return if (code == 200 && text.startsWith("{")) text else null
    }

    /** This phone's live GPS, so the station can prepare the map of where it is. */
    fun where(lat: Double, lon: Double, acc: Double) {
        call("POST", "/v1/where", JSONObject().put("lat", lat).put("lon", lon).put("acc", acc).toString(), 8_000)
    }

    /** The station's maps: [{id, name, tiles}]. */
    fun stationMaps(): String? {
        val (code, text) = call("GET", "/v1/maps", timeoutMs = 15_000)
        return if (code == 200 && text.startsWith("[")) text else null
    }

    /**
     * Download a file from the station (the offline map, a few MB) over Wi-Fi Direct or Wi-Fi. Never over
     * Bluetooth: far too slow for megabytes. Written to `dest` only when complete.
     */
    fun download(path: String, dest: java.io.File, progress: (Int) -> Unit = {}): Boolean {
        // In pieces of 2 MB: a dropped link loses one piece, not the whole file, and the next try carries on
        // from where it stopped (the piece so far is kept in dest.part).
        val part = java.io.File(dest.path + ".part")
        var total = -1L
        var fails = 0
        while (total < 0 || part.length() < total) {
            val from = part.length()
            try {
                val ip = direct()
                val base = if (ip != null) "http://$ip:8080" else outbox.gateway
                val c = (if (ip != null) (directNet()?.openConnection(URL(base + path)) ?: open(base + path, pin = false))
                         else open(base + path)) as HttpURLConnection
                c.connectTimeout = 5_000; c.readTimeout = 30_000
                c.setRequestProperty("Range", "bytes=$from-${from + PIECE - 1}")
                when (c.responseCode) {
                    206 -> total = c.getHeaderField("Content-Range")?.substringAfter('/')?.toLongOrNull() ?: return false
                    200 -> { part.delete(); total = c.contentLengthLong.takeIf { it > 0 } ?: Long.MAX_VALUE }   // no pieces: whole file
                    416 -> if (from > 0) total = from else return false                                        // already complete
                    else -> return false
                }
                if (part.length() < total) {
                    c.inputStream.use { input -> java.io.FileOutputStream(part, true).use { input.copyTo(it) } }
                    if (total == Long.MAX_VALUE) total = part.length()
                }
                fails = 0
                if (total > 0) progress((part.length() * 100 / total).toInt())
            } catch (e: java.io.IOException) {
                if (++fails >= 5) return false   // the link went away: keep what we have, carry on next time
                Thread.sleep(2_000L * fails)
            }
        }
        dest.delete()
        return part.renameTo(dest)
    }
    private val PIECE = 2L * 1024 * 1024

    /** `have`: how much of a streaming answer this phone already has; returns early when there is more. */
    fun poll(id: String, waitS: Int, have: Int = -1): JSONObject? {
        val (code, text) = call("GET", "/v1/answers/$id?wait=$waitS&have=$have", timeoutMs = (waitS + 5) * 1000)
        return if (code == 200) JSONObject(text) else null
    }

    /** Check the answer really came from the pinned operator (same canonical form as store.py). */
    fun verify(a: JSONObject): Boolean = runCatching {
        val pubB64 = outbox.operatorPub ?: return false
        val pub: PublicKey = KeyFactory.getInstance("EC").generatePublic(X509EncodedKeySpec(Base64.decode(pubB64, 0)))
        val payload = Canonical.of(mapOf("id" to a.getString("id"), "answer" to a.getString("answer"),
            "route" to a.getString("route"), "model" to (if (a.isNull("model")) null else a.getString("model")),
            "node" to a.getString("node")))
        Signature.getInstance("SHA256withECDSA").run {
            initVerify(pub); update(payload.toByteArray(Charsets.UTF_8)); verify(Base64.decode(a.getString("sig"), 0))
        }
    }.getOrDefault(false)
}

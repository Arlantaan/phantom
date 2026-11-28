package org.phantom.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.graphics.Color
import android.os.Build
import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors

/**
 * The PHANTOM engine on this phone: identity, Bluetooth beacon, mesh swaps, AI answering, outbox.
 * ONE per process, owned by the KeepAlive foreground service, so it keeps working when the screen is
 * closed, locked, or destroyed by Android. The screen (MainActivity) only displays it.
 */
class Node private constructor(private val ctx: Context) {
    companion object {
        @Volatile private var instance: Node? = null
        fun get(c: Context): Node = instance ?: synchronized(this) {
            instance ?: Node(c.applicationContext).also { instance = it }
        }
    }

    val identity = Identity(ctx)
    val outbox = Outbox(ctx)
    var link = Link(outbox); private set
    val mesh = MeshStore(ctx) { link.verifyEnvelope(it) }
    val radio = Radio(ctx, identity.id, ::meshRequest) { changed() }
    val ai = Ai(ctx)
    /** The station's own Wi-Fi link, joined by itself: the fastest way to a station's local AI. */
    val wifiDirect = WifiDirect(ctx) { radio.log(it) }

    @Volatile var myHops = Radio.UNKNOWN_HOPS; private set
    @Volatile var reachable = false; private set
    @Volatile var gatewayName: String? = null; private set
    /** Is the station's own AI answering? It can be reachable with its AI gone (its console closed). */
    @Volatile var stationAi = true; private set
    @Volatile var answeredForOthers = 0; private set
    @Volatile private var centralHops = Radio.UNKNOWN_HOPS
    @Volatile private var centralAt = 0L

    // The four background loops (path, inbox, juggle, mesh) each own a thread for good.
    private val loops = Executors.newFixedThreadPool(4)
    // Everything else (fetching answers, sending, photos) has its own workers: up to 8 at once, the rest wait
    // in line. They used to share one pool of 5 with the loops, which left a single worker for every answer,
    // so answers came back one by one, each waiting up to 2 minutes for the one before.
    private val io = java.util.concurrent.ThreadPoolExecutor(8, 8, 30, java.util.concurrent.TimeUnit.SECONDS,
        java.util.concurrent.LinkedBlockingQueue()).apply { allowCoreThreadTimeOut(true) }
    private val main = Handler(Looper.getMainLooper())
    private val polling = ConcurrentHashMap.newKeySet<String>()
    private val attempted = ConcurrentHashMap.newKeySet<String>()

    /** The screen, if one is showing, refreshes when this is called. */
    @Volatile var listener: (() -> Unit)? = null
    private fun changed() = main.post { listener?.invoke() }

    private val crashPrefs = ctx.getSharedPreferences("phantom-crash", Context.MODE_PRIVATE)

    // The station's map: fetched once, kept on the phone, so it opens instantly and still works out of reach.
    private val mapPrefs = ctx.getSharedPreferences("phantom-map", Context.MODE_PRIVATE)
    private val mapBusy = ConcurrentHashMap.newKeySet<String>()
    private fun safeId(id: String) = id.filter { it.isLetterOrDigit() || it == '-' || it == '_' }.take(40)
    @Volatile var mapsJson: String? = mapPrefs.getString("maps", null); private set
    fun fetchMaps() = background("maps") { link.stationMaps()?.let { mapsJson = it; mapPrefs.edit().putString("maps", it).apply() } }
    fun reportWhere(lat: Double, lon: Double, acc: Double) = background("where") { link.where(lat, lon, acc) }
    fun mapJson(id: String): String? = mapPrefs.getString("map-${safeId(id)}", null)
    fun fetchMap(id: String) = safeId(id).let { s -> background("map-$s") { link.stationMap(s)?.let { mapPrefs.edit().putString("map-$s", it).apply() } } }
    /** The offline map tiles live in files/maps; the chat's map reads them through the app's own page origin. */
    fun tilesFile(id: String) = java.io.File(java.io.File(ctx.filesDir, "maps").apply { mkdirs() }, "${safeId(id)}.pmtiles")
    /** How far each map download has got (percent), for the screen. */
    val tilesProgress = ConcurrentHashMap<String, Int>()
    fun fetchTiles(id: String) {
        val s = safeId(id)
        if (tilesFile(s).length() == 0L) background("tiles-$s") {
            val world = s == WORLD
            if (world) mapNotice(0, null)
            val ok = link.download("/v1/map/tiles?id=$s", tilesFile(s)) { tilesProgress[s] = it; if (world) { worldPct = it; mapNotice(it, null) } }
            if (world) { worldFailed = !ok; mapNotice(tilesProgress[s] ?: worldPct, ok)
                // the older zoom 7 map is no longer needed: give the space back
                if (ok) { tilesFile("world").delete(); java.io.File(tilesFile("world").path + ".part").delete() } }
            tilesProgress.remove(s)
        }
    }

    /** The world map a station hands out: zoom 8 (towns, villages, main and secondary roads; ~570 MB). */
    val WORLD = "world8"
    @Volatile private var worldPct = 0
    @Volatile private var worldFailed = false
    /** For the map screen's progress bar: {"ready", "pct", "running", "failed"}. */
    fun worldStatus(): String = org.json.JSONObject().put("ready", tilesFile(WORLD).length() > 0).put("key", worldKey())
        .put("pct", tilesProgress[WORLD] ?: worldPct).put("running", "tiles-$WORLD" in mapBusy).put("failed", worldFailed).toString()
    fun fetchWorld() = fetchTiles(WORLD)

    /** The world map's download in the notification bar: a progress bar, then "ready" (or "paused"). */
    @Volatile private var noticePct = -1
    private fun mapNotice(pct: Int, done: Boolean?) {
        if (done == null && pct == noticePct) return
        noticePct = if (done == null) pct else -1
        val nm = ctx.getSystemService(NotificationManager::class.java)
        val b = if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(NotificationChannel("maps", "PHANTOM maps", NotificationManager.IMPORTANCE_LOW))
            Notification.Builder(ctx, "maps")
        } else @Suppress("DEPRECATION") Notification.Builder(ctx).setPriority(Notification.PRIORITY_LOW)
        val open = android.app.PendingIntent.getActivity(ctx, 3, android.content.Intent(ctx, MainActivity::class.java),
            android.app.PendingIntent.FLAG_IMMUTABLE or android.app.PendingIntent.FLAG_UPDATE_CURRENT)
        b.setSmallIcon(R.drawable.ic_phantom).setColor(Color.parseColor("#3fb950")).setShowWhen(false).setContentIntent(open)
        when (done) {
            null -> b.setOngoing(true).setOnlyAlertOnce(true).setProgress(100, pct, pct == 0)
                .setContentTitle("World map from the station · $pct%")
                .setContentText("Over Wi-Fi Direct, no data. Keep near the station.")
            true -> b.setAutoCancel(true).setContentTitle("World map ready")
                .setContentText("Towns, villages and roads everywhere, offline.")
            false -> b.setAutoCancel(true).setContentTitle("World map paused · $pct%")
                .setContentText("The link to the station dropped. It carries on near a station.")
        }
        runCatching { nm.notify(4, b.build()) }
    }

    /** The world map (towns, main roads, rivers, lakes: zoom 7, ~190 MB). A station hands it over Wi-Fi
     *  Direct in 2 MB pieces that survive a dropped link; it is then read in place, piece by piece. A build
     *  may also carry it inside the APK. Until then the small world map inside the app is used. */
    private val worldAsset by lazy { runCatching { ctx.assets.openFd("web/maps/world7.pmtiles") }.getOrNull() }
    private val worldAssetChannel by lazy { worldAsset?.let { java.io.FileInputStream(it.fileDescriptor).channel } }
    private var worldRaf: java.io.RandomAccessFile? = null
    /** The world map on this phone: zoom 8 (WORLD) once it is all here, else an older zoom 7 one. */
    private fun worldFile() = listOf(tilesFile(WORLD), tilesFile("world")).firstOrNull { it.length() > 0 }
    fun hasWorld() = worldFile() != null || worldAsset != null
    /** A name for the world map the screen is showing, so it knows when a better one has arrived. */
    fun worldKey() = when (worldFile()?.name) { "$WORLD.pmtiles" -> "world8"; null -> if (worldAsset != null) "world7" else "world5"; else -> "world7" }
    private var worldOpen: java.io.File? = null
    @Synchronized fun readWorld(offset: Long, length: Int): ByteArray? {
        val buf = java.nio.ByteBuffer.allocate(length.coerceIn(0, 16_000_000))
        val f = worldFile()
        val (ch, start) = if (f != null) {
            if (f != worldOpen) { worldRaf?.close(); worldRaf = java.io.RandomAccessFile(f, "r"); worldOpen = f }
            worldRaf!!.channel to 0L
        } else (worldAssetChannel ?: return null) to worldAsset!!.startOffset
        var at = start + offset
        while (buf.hasRemaining()) { val n = ch.read(buf, at); if (n <= 0) break; at += n }
        return buf.array()
    }
    fun tilesState(id: String) = when { tilesFile(id).length() > 0 -> "ready"; "tiles-${safeId(id)}" in mapBusy -> "loading"; else -> "none" }
    private fun background(key: String, work: () -> Unit) {
        if (!mapBusy.add(key)) return
        io.execute { try { work() } catch (e: Exception) { radio.log("$key: ${e.message}") } finally { mapBusy.remove(key) } }
    }

    init {
        link = Link(outbox, radio, wifi = { wifiNetwork() }, direct = { wifiDirect.stationIp }, directNet = { wifiDirect.localNet })
        // If PHANTOM ever crashes, keep the reason; the next start reports it to the gateway.
        val previous = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { t, e ->
            val frame = { f: StackTraceElement -> "${f.className.substringAfterLast('.')}.${f.methodName}:${f.lineNumber}" }
            val trace = e.stackTrace.take(4).joinToString(" < ", transform = frame)
            // Java's own frames say nothing about which part of PHANTOM did it: name PHANTOM's frames too.
            val ours = e.stackTrace.filter { it.className.startsWith("org.phantom") }.take(4).joinToString(" < ", transform = frame)
            // Out of threads: count the live ones by name, so the report shows which pool grew.
            val census = if (e is OutOfMemoryError) runCatching {
                Thread.getAllStackTraces().keys.groupingBy { it.name.replace(Regex("""\d+"""), "#") }.eachCount()
                    .entries.sortedByDescending { it.value }.take(6).joinToString(", ") { "${it.key}×${it.value}" }
            }.getOrDefault("?") else ""
            crashPrefs.edit().putString("last", "CRASH app ${BuildConfig.VERSION_NAME} on Android ${Build.VERSION.SDK_INT} " +
                "at ${java.text.SimpleDateFormat("MM-dd HH:mm", java.util.Locale.US).format(java.util.Date())} in ${t.name}: " +
                "${e.javaClass.name}: ${e.message} @ $trace | phantom: $ours" +
                (if (census.isNotEmpty()) " | threads ${Thread.activeCount()}: $census" else "")).commit()
            previous?.uncaughtException(t, e)
        }
    }

    private fun reportPendingCrash() {
        val last = crashPrefs.getString("last", null) ?: return
        link.report(identity.id, last)
        crashPrefs.edit().remove("last").apply()
        radio.log("reported last crash to the gateway")
    }

    @Volatile private var started = false

    /** Start everything once per process. Called by the KeepAlive service after permissions are granted. */
    @Synchronized fun start() {
        if (started) return
        started = true
        radio.log("PHANTOM engine started")
        radio.start(myHops)
        wifiDirect.start()
        loops.execute { loop("path", 2500) { tick() } }
        loops.execute { loop("inbox", 0) { listen() } }
        loops.execute { loop("juggle", 1500) { juggle() } }   // check for questions to help with every 1.5 s
        loops.execute { loop("mesh", 4000) { meshRound() } }
    }

    private fun loop(name: String, pauseMs: Long, body: () -> Unit) {
        while (!Thread.currentThread().isInterrupted) {
            try { body() } catch (e: InterruptedException) { return } catch (e: Exception) { radio.log("$name: ${e.message}") }
            try { Thread.sleep(if (pauseMs > 0) pauseMs else 1000) } catch (e: InterruptedException) { return }
        }
    }

    // --- path to a gateway, outbox, answers to this phone's questions ----------------------------

    @Volatile private var lastWifiReport = ""
    @Volatile private var lastWifiReportAt = 0L
    /**
     * Tell the station how this phone's Wi-Fi Direct is doing: only when something really changed, and at
     * most every 5 minutes. The attempt counter is left out of the comparison: it grows on every try, so
     * comparing it made every report look new and flooded the station's ledger.
     */
    private fun reportWifi() {
        val d = wifiDirect.diag()
        val key = d.replace(Regex("tries=\\d+ "), "")
        val now = System.currentTimeMillis()
        if (key == lastWifiReport || now - lastWifiReportAt < 300_000) return
        lastWifiReport = key; lastWifiReportAt = now
        link.report(identity.id, "wifi-direct (app ${BuildConfig.VERSION_NAME}): $d")
    }

    private fun tick() {
        wifiDirect.keepLinked()   // join the station's Wi-Fi Direct link whenever it's in reach
        val ok = try {
            val info = link.discover()
            if (outbox.operatorPub == null) outbox.operatorPub = info.getString("pub")
            gatewayName = "${info.getString("name")} · ${info.getString("node").take(8)}"
            stationAi = info.optBoolean("ai", true)   // older stations don't say: assume it answers
            true
        } catch (_: Exception) { false }
        if (ok) { reportPendingCrash(); flush(); reportWifi() }
        if (ok != reachable) radio.log(if (ok) "path to gateway ${gatewayName} via ${link.via}" else "path to gateway lost")
        reachable = ok
        statusBar(ok)
        changed()
    }

    private fun flush() {
        for (a in outbox.snapshot().filter { it.state == "outbox" }) {
            try {
                val refused = link.send(a.envelope)
                a.state = if (refused == null) "sent" else "refused: $refused"
                outbox.save()
            } catch (e: Link.Unreachable) { return }
        }
        for (a in outbox.snapshot().filter { it.state == "sent" && it.kind == "ask" }) if (polling.add(a.id)) poll(a)
    }

    /** Words of answers still being written, by question id (the station streams them). Not stored. */
    val partials = ConcurrentHashMap<String, String>()

    private fun poll(a: Ask) {
        io.execute {
            try {
                // Keep listening while the station writes: each new piece of the answer comes back at once.
                val until = System.currentTimeMillis() + 120_000
                while (a.state != "answered" && System.currentTimeMillis() < until) {
                    val r = link.poll(a.id, 20, partials[a.id]?.length ?: 0) ?: break
                    if (r.getString("state") == "answered") {
                        a.answer = r.getString("answer"); a.route = r.getString("route")
                        a.verified = link.verify(r); a.state = "answered"; outbox.save(); partials.remove(a.id)
                    } else {
                        val p = r.optString("partial")
                        if (p.isEmpty() || p == partials[a.id]) break   // nothing new for 20 s: try again next round
                        partials[a.id] = p
                    }
                    changed()
                }
            } catch (_: Exception) { }
            polling.remove(a.id)
            changed()
        }
    }

    private fun listen() {
        if (!reachable) return
        val r = link.inbox(identity.id, outbox.inboxCursor, 20) ?: return
        val items = r.getJSONArray("items")
        for (i in 0 until items.length()) {
            val it = items.getJSONObject(i)
            val env = it.getJSONObject("envelope")
            outbox.inboxCursor = maxOf(outbox.inboxCursor, it.getInt("n"))
            if (outbox.has(env.getString("id"))) continue
            val hops = it.getJSONArray("via").length()
            outbox.add(Ask(env.getString("id"), env.getJSONObject("body").getString("text"), env.toString(), "received",
                route = "$hops hop${if (hops == 1) "" else "s"} between nodes", verified = link.verifyEnvelope(env),
                at = System.currentTimeMillis(), kind = "in", peer = env.getString("device")))
            notifyMessage(env.getString("device"))
        }
        changed()
    }

    /** The phone's Wi-Fi network, connected even if it has no internet (a PHANTOM station's own Wi-Fi). */
    private fun wifiNetwork(): android.net.Network? {
        val cm = ctx.getSystemService(android.net.ConnectivityManager::class.java) ?: return null
        @Suppress("DEPRECATION")
        return cm.allNetworks.firstOrNull {
            cm.getNetworkCapabilities(it)?.hasTransport(android.net.NetworkCapabilities.TRANSPORT_WIFI) == true
        }
    }

    /** Ask the AI from the chat screen. Returns the question's id at once; the answer arrives in the outbox. */
    fun ask(text: String): String {
        val env = identity.ask(text)
        val a = Ask(env.getString("id"), text, env.toString(), "outbox", at = System.currentTimeMillis())
        outbox.add(a)
        changed()
        io.execute {
            // Local first, as a rule: Gemini Nano on this very phone, when it has it. Nothing leaves the phone.
            if (ai.nano.ready) ai.nano.answer(ai.prompt(text))?.let { n ->
                a.answer = n.text; a.route = "own-device"; a.verified = true; a.state = "answered"; outbox.save()
                changed(); return@execute
            }
            mesh.add(env, fromPeer = false)   // else a station's local AI, then the cloud
            if (reachable) flush(); changed()
        }
        return env.getString("id")
    }

    // --- photo questions: the photo goes to a station's local AI; this phone's data is the fallback -------

    class PhotoAsk(val question: String) {
        @Volatile var state = "sending"          // sending | sent | answered | failed
        @Volatile var answer: String? = null
        @Volatile var route: String? = null      // the station's route, or "own-cloud"
    }
    val photos = ConcurrentHashMap<String, PhotoAsk>()

    /**
     * Ask about a photo. The photo travels to the nearest station (over Wi-Fi, or split into Bluetooth
     * packets) and its local AI reads it. Local first, as a rule: this phone's own data (the cloud) is used
     * only when no station can be reached, or as a last resort if the station hasn't answered in 2 minutes.
     */
    fun askPhoto(text: String, jpegB64: String): String {
        val id = "photo-" + java.util.UUID.randomUUID()
        val p = PhotoAsk(text); photos[id] = p
        io.execute {
            // Gemini Nano on this phone reads the photo first, when it has it: the photo never leaves the phone.
            if (ai.nano.ready) ai.nano.answer(ai.prompt(text, jpegB64), jpegB64)?.let { n ->
                p.answer = n.text; p.route = "own-device"; p.state = "answered"; changed(); return@execute
            }
            val client = "app-" + identity.id.filter { it.isLetterOrDigit() }.take(30)
            val job = try { link.guestAsk(client, text, jpegB64) }
                      catch (e: Exception) { radio.log("photo to station: ${e.message}"); null }
            if (job != null) { p.state = "sent"; changed() }
            val t0 = System.currentTimeMillis()
            while (p.state != "answered") {
                if (job != null) runCatching { link.poll(job, 8) }.getOrNull()?.let { r ->
                    if (r.optString("state") == "answered") {
                        p.answer = r.getString("answer"); p.route = r.getString("route"); p.state = "answered"
                    }
                }
                if (p.state == "answered") break
                val waited = System.currentTimeMillis() - t0
                if ((job == null || waited > 120_000) && ai.online()) {
                    runCatching { ai.answer(text, jpegB64) }.getOrNull()?.let { r ->
                        if (p.state != "answered") { p.answer = r.text; p.route = "own-cloud"; p.state = "answered" }
                    }
                }
                if (p.state == "answered") break
                if ((job == null && !ai.online()) || waited > 5 * 60_000) { p.state = "failed"; break }   // the chat retries
                if (job == null) Thread.sleep(3000)
            }
            changed()
        }
        return id
    }

    fun send(text: String, to: String) {
        io.execute {
            val env = if (to.isEmpty()) identity.ask(text) else identity.msg(to, text)
            mesh.add(env, fromPeer = false)
            outbox.add(Ask(env.getString("id"), text, env.toString(), "outbox", at = System.currentTimeMillis(),
                kind = if (to.isEmpty()) "ask" else "msg", peer = to.ifEmpty { null }))
            changed()
            if (reachable) flush()
            changed()
        }
    }

    // --- the juggler: never depend on one connection --------------------------------------------

    private fun juggle() {
        if (reachable && ai.online()) lendConnection()
        else if (!reachable) answerOwnQuestions()
    }

    private fun lendConnection() {
        val job = link.uplinkClaim(identity.id) ?: return
        val where = "Android ${Build.VERSION.SDK_INT}, link ${link.via}, packet ${radio.gatewayMtu}"
        val r = try { ai.answer(job.getString("question")) } catch (e: Exception) {
            radio.log("AI failed: ${e.message}")
            link.report(identity.id, "AI failed while lending connection ($where): ${e.message}")
            return
        }
        // Every step reports its own failure: nothing on this path may fail silently again.
        try {
            val fields = mapOf("device" to identity.id, "id" to job.getString("id"), "model" to r.model,
                               "route" to r.route, "text" to r.text)
            val sig = identity.signBytes(Canonical.of(fields).toByteArray(Charsets.UTF_8))
            if (link.uplinkAnswer(JSONObject(fields).put("pub", Identity.b64(identity.spki)).put("sig", sig))) {
                answeredForOthers++; radio.log("answered a waiting gateway question with this phone's internet")
            } else link.report(identity.id, "sending answer failed: gateway refused it ($where, ${r.text.length} chars)")
        } catch (e: Exception) {
            radio.log("sending answer failed: ${e.message}")
            link.report(identity.id, "sending answer failed ($where, ${r.text.length} chars): ${e.message}")
        }
    }

    private fun answerOwnQuestions() {
        for (a in outbox.snapshot().filter { it.kind == "ask" && it.state == "outbox" }) {
            val r = try { ai.answer(a.question) } catch (_: Exception) { return }
            a.answer = r.text; a.route = if (r.route == "cloud") "own-cloud" else "own-device"
            a.verified = true; a.state = "answered"; outbox.save()
            changed()
        }
    }

    // --- the mesh: swaps with the gateway and with nearby phones ---------------------------------

    private fun meshRequest(req: JSONObject): JSONObject {
        centralHops = req.optInt("hops", Radio.UNKNOWN_HOPS); centralAt = System.currentTimeMillis()
        val out = JSONObject().put("hops", myHops)
        when (req.optString("m")) {
            "SYNC" -> {
                val theirs = req.optJSONArray("ids")?.let { a -> List(a.length()) { a.getString(it) } } ?: emptyList()
                out.put("items", JSONArray(mesh.missingFrom(theirs))).put("ids", JSONArray(mesh.ids().takeLast(150)))
            }
            "PUSH" -> req.optJSONArray("items")?.let { a -> for (i in 0 until a.length()) mesh.add(a.getJSONObject(i), fromPeer = true) }
        }
        settle()
        return out
    }

    private fun meshRound() {
        var best = Radio.UNKNOWN_HOPS
        // 1. Swap with the gateway this phone is attached to (Bluetooth or Wi-Fi), started by the phone.
        if (reachable) try {
            val r = link.meshSync(mesh.ids().takeLast(150), myHops)
            if (r != null) {
                var took = 0
                r.optJSONArray("items")?.let { a -> for (i in 0 until a.length()) if (mesh.add(a.getJSONObject(i), fromPeer = true)) took++ }
                val theirs = r.optJSONArray("ids")?.let { a -> List(a.length()) { a.getString(it) } } ?: emptyList()
                val give = mesh.missingFrom(theirs)
                val gave = give.isNotEmpty() && link.meshPush(give, identity.id)
                centralHops = r.optInt("hops", Radio.UNKNOWN_HOPS); centralAt = System.currentTimeMillis()
                if (took > 0 || gave) radio.log("swap with gateway: took $took, gave ${if (gave) give.size else 0}")
            }
        } catch (e: Exception) { radio.log("swap with gateway failed: ${e.message}") }
        // 2. Swap with each nearby PHANTOM phone this phone linked to.
        for (p in radio.peers.values.filter { it.ready }) {
            try {
                val r = p.request(JSONObject().put("m", "SYNC").put("hops", myHops).put("ids", JSONArray(mesh.ids().takeLast(150))))
                r.optJSONArray("items")?.let { a -> for (i in 0 until a.length()) mesh.add(a.getJSONObject(i), fromPeer = true) }
                p.hops = r.optInt("hops", p.hops)
                val theirs = r.optJSONArray("ids")?.let { a -> List(a.length()) { a.getString(it) } } ?: emptyList()
                val give = mesh.missingFrom(theirs)
                if (give.isNotEmpty()) p.request(JSONObject().put("m", "PUSH").put("items", JSONArray(give)))
            } catch (_: Exception) { }
        }
        for (p in radio.peers.values) if (p.ready) best = minOf(best, p.hops)
        if (System.currentTimeMillis() - centralAt < 15_000) best = minOf(best, centralHops)
        val online = ai.online()
        myHops = if (online) 0 else if (best >= Radio.UNKNOWN_HOPS - 1) Radio.UNKNOWN_HOPS else best + 1
        radio.advertise(myHops)
        if (online) answerForOthers()
        settle()
    }

    /**
     * This phone has internet: answer, from the cloud, mesh questions that no station can answer. Local first,
     * as a rule: while this phone can reach a station, it carries questions there for its local AI instead,
     * and a question is only answered from the cloud after it has waited 30 s with no station answer.
     */
    private fun answerForOthers() {
        if (reachable) return
        for (q in mesh.unansweredAsks()) {
            if (System.currentTimeMillis() - q.optLong("ts", 0) < 30_000) continue
            val id = q.getString("id")
            if (!attempted.add(id)) continue
            Thread.sleep((0..1500L).random())
            if (mesh.answerFor(id) != null) continue
            val r = try { ai.answer(q.getJSONObject("body").getString("q")) } catch (e: Exception) {
                attempted.remove(id); radio.log("AI could not answer: ${e.message}")
                if (reachable) link.report(identity.id, "AI failed answering for the mesh (Android ${Build.VERSION.SDK_INT}): ${e.message}")
                return }
            mesh.add(identity.ans(id, r.text, r.route, r.model), fromPeer = false)
            if (q.getString("device") != identity.id) { answeredForOthers++; radio.log("answered a question for ${q.getString("device").take(8)}") }
        }
    }

    /** Pick up answers to this phone's questions and messages addressed to it that arrived through the mesh. */
    private fun settle() {
        var changedAny = false
        for (a in outbox.snapshot().filter { it.kind == "ask" && it.state != "answered" }) {
            val ans = mesh.answerFor(a.id) ?: continue
            val b = ans.getJSONObject("body")
            val helper = ans.getString("device")
            a.answer = b.getString("text"); a.verified = true; a.state = "answered"
            a.route = if (helper == identity.id) (if (b.optString("route") == "cloud") "own-cloud" else "own-device")
                      else "mesh:${b.optString("route")}:${helper.take(8)}"
            changedAny = true
        }
        for (m in mesh.messagesFor(identity.id)) {
            if (outbox.has(m.getString("id"))) continue
            outbox.add(Ask(m.getString("id"), m.getJSONObject("body").getString("text"), m.toString(), "received",
                route = "through the PHANTOM mesh", verified = true, at = System.currentTimeMillis(), kind = "in",
                peer = m.getString("device")))
            notifyMessage(m.getString("device")); changedAny = true
        }
        if (changedAny) outbox.save()
        changed()
    }

    // --- notifications ---------------------------------------------------------------------------

    @Volatile private var lastStatus: Boolean? = null

    private fun statusBar(attached: Boolean) {
        if (lastStatus == attached) return
        lastStatus = attached
        ctx.getSystemService(NotificationManager::class.java).notify(KeepAlive.ID, KeepAlive.notification(ctx,
            if (attached) "PHANTOM · attached" else "PHANTOM · searching for a cell",
            if (attached) "Cell ${gatewayName ?: "?"} · Soft-SIM ${identity.id.take(8)}"
            else "No PHANTOM cell in range. Still carrying for the network."))
    }

    private fun notifyMessage(from: String) {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        val b = if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(NotificationChannel("messages", "PHANTOM messages", NotificationManager.IMPORTANCE_HIGH))
            Notification.Builder(ctx, "messages")
        } else @Suppress("DEPRECATION") Notification.Builder(ctx).setPriority(Notification.PRIORITY_HIGH)
        nm.notify(2, b.setSmallIcon(R.drawable.ic_phantom).setAutoCancel(true).setColor(Color.parseColor("#10b981"))
            .setContentTitle("PHANTOM message").setContentText("From ${from.take(8)}, no SIM needed").build())
    }
}

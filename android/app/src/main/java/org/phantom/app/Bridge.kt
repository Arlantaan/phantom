package org.phantom.app

import android.webkit.JavascriptInterface
import org.json.JSONObject

/**
 * What the chat screen (the shared PHANTOM chat, in a WebView) may ask the engine. Only our own bundled
 * page is ever loaded, so only it can call these.
 */
class Bridge(private val node: Node) {

    private fun station() = node.gatewayName?.substringBefore(" ·")

    /** Where answers come from right now, for the header. */
    @JavascriptInterface
    fun info(): String = JSONObject()
        .put("name", when {
            node.reachable && !node.stationAi && node.ai.online() -> "${station() ?: "PHANTOM"} · AI offline, using this phone's data"
            node.reachable && !node.stationAi -> "${station() ?: "PHANTOM"} · AI offline: open the station console"
            node.reachable -> station() ?: "PHANTOM"
            node.ai.online() -> "This phone's data"
            else -> "No path yet"
        })
        .put("reachable", node.reachable)
        .toString()

    /** Ask the AI. Returns the question's id; the answer is read with state(id). */
    @JavascriptInterface
    fun ask(question: String): String = node.ask(question.take(2000))

    /** Ask about a photo (base64 JPEG, already shrunk to fit Bluetooth). Returns an id for state(id). */
    @JavascriptInterface
    fun askPhoto(question: String, jpegB64: String): String = node.askPhoto(question.take(2000), jpegB64)

    /** One question's progress, in the chat's words. */
    @JavascriptInterface
    fun state(id: String): String {
        node.photos[id]?.let { p ->
            if (p.state != "answered") return JSONObject().put("state", p.state).toString()
            val (route, label) = when (p.route) {
                "own-cloud" -> "cloud" to "Cloud AI · this phone's data"
                "own-device" -> "on-device" to "Gemini Nano · on this phone"
                "on-device" -> "on-device" to "Local AI · via ${station() ?: "a PHANTOM station"}"
                "cache" -> "cache" to "Shared answer · asked before"
                else -> "cloud" to "Cloud AI · via ${station() ?: "a PHANTOM station"}"
            }
            return JSONObject().put("state", "answered").put("answer", p.answer).put("route", route).put("label", label).toString()
        }
        val a = node.outbox.snapshot().firstOrNull { it.id == id } ?: return JSONObject().put("state", "unknown").toString()
        if (a.state.startsWith("refused")) return JSONObject().put("state", "answered").put("route", "cache")
            .put("label", "Not answered").put("answer", "This question was refused: ${a.state.removePrefix("refused").trim(':', ' ')}").toString()
        if (a.state != "answered" || a.answer == null) return JSONObject().put("state", if (a.state == "outbox") "waiting" else "sent")
            .apply { node.partials[a.id]?.let { put("partial", it) } }.toString()
        val at = station() ?: "a PHANTOM station"
        val r = a.route ?: ""
        val (route, label) = when {
            r == "on-device" -> "on-device" to "Local AI · via $at"
            r == "cloud" -> "cloud" to "Cloud AI · via $at"
            r == "own-cloud" -> "cloud" to "Cloud AI · this phone's data"
            r == "own-device" -> "on-device" to "Gemini Nano · on this phone"
            r.startsWith("mesh:") -> r.split(":").let { p ->
                (if (p.getOrNull(1) == "cloud") "cloud" else "on-device") to
                    "${if (p.getOrNull(1) == "cloud") "Cloud" else "Local"} AI · via PHANTOM phone ${p.getOrNull(2)?.take(8) ?: ""}" }
            else -> "cache" to "Shared answer · asked before"
        }
        return JSONObject().put("state", "answered").put("answer", a.answer).put("route", route).put("label", label)
            .put("model", r).toString()
    }

    // --- the station's maps: fetched in the background, kept on the phone ------------------------------
    @JavascriptInterface fun fetchMaps() = node.fetchMaps()
    /** The phone's live GPS for the station: it prepares the map of where you are, if it has none. */
    @JavascriptInterface fun where(lat: Double, lon: Double, acc: Double) = node.reportWhere(lat, lon, acc)
    /** [{id, name, tiles}] as JSON, or "" until the station has answered once. */
    @JavascriptInterface fun mapsList(): String = node.mapsJson ?: ""
    @JavascriptInterface fun fetchMap(id: String) = node.fetchMap(id)
    /** One map as JSON, or "" while it is still on its way. */
    @JavascriptInterface fun mapData(id: String): String = node.mapJson(id) ?: ""
    /** Download the map's offline tiles; tilesState(id) says "loading", "ready" or "none". */
    @JavascriptInterface fun fetchTiles(id: String) = node.fetchTiles(id)
    @JavascriptInterface fun tilesState(id: String): String = node.tilesState(id)
    /** Percent of a map download so far, or -1 when none is running. */
    @JavascriptInterface fun tilesProgress(id: String): Int = node.tilesProgress[id] ?: -1
    /** The world map's download, for the progress bar on the map. */
    @JavascriptInterface fun worldStatus(): String = node.worldStatus()
    @JavascriptInterface fun fetchWorld() = node.fetchWorld()
    @JavascriptInterface fun worldKey(): String = node.worldKey()
    /** Is the world map built into this app? */
    @JavascriptInterface fun hasWorld(): Boolean = node.hasWorld()
    /** A piece of the built-in world map, base64: ~190 MB, read piece by piece, never whole. */
    @JavascriptInterface fun readWorld(offset: Double, length: Int): String = runCatching {
        node.readWorld(offset.toLong(), length)?.let { android.util.Base64.encodeToString(it, android.util.Base64.NO_WRAP) } ?: ""
    }.getOrDefault("")

    /** The details behind the scenes, for the Stations page. */
    @JavascriptInterface
    fun details(): String {
        val hops = node.myHops
        return JSONObject()
            .put("reachable", node.reachable)
            .put("station", station())
            .put("via", node.link.via)
            .put("wifiPermissionMissing", node.wifiDirect.missingPermission())
            .put("wifiDiag", node.wifiDirect.diag())
            .put("viaMs", if (node.link.via == "Wi-Fi") node.link.wifiMs else node.link.bluetoothMs)
            .put("number", node.identity.id)
            .put("world", if (node.tilesFile(node.WORLD).length() > 0) "ready" else node.tilesProgress[node.WORLD]?.let { "$it%" } ?: "small")
            .put("nano", node.ai.nano.also { it.recheck() }.status).put("nanoError", node.ai.nano.lastError).put("nanoDetail", node.ai.nano.detail)
            .put("bluetooth", node.radio.status)
            .put("linked", node.radio.peerCount)
            .put("internet", when (hops) { 0 -> "this phone"; Radio.UNKNOWN_HOPS -> "none in reach"; 1 -> "1 hop away"; else -> "$hops hops away" })
            .put("carried", node.mesh.carried)
            .put("answeredForOthers", node.answeredForOthers)
            .toString()
    }
}

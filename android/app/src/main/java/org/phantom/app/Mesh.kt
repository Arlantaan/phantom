package org.phantom.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

/**
 * What this phone carries for the PHANTOM mesh: signed envelopes of every kind (ask, msg, ans),
 * its own and other people's. When two phones meet they swap whatever the other is missing.
 * Nothing here is trusted on sight: every envelope's signature is checked before it is kept.
 */
class MeshStore(ctx: Context, private val verify: (JSONObject) -> Boolean) {
    companion object {
        const val MAX_ITEMS = 300
        const val MAX_AGE_MS = 24 * 3600 * 1000L
        const val BATCH = 12          // envelopes per exchange: keeps one Bluetooth exchange small
    }

    private val prefs = ctx.getSharedPreferences("phantom-mesh", Context.MODE_PRIVATE)
    private val items = LinkedHashMap<String, JSONObject>()   // id -> envelope, oldest first
    @Volatile var carried = 0; private set                    // envelopes received from other phones

    init {
        JSONArray(prefs.getString("items", "[]")).let { a ->
            for (i in 0 until a.length()) a.getJSONObject(i).let { items[it.getString("id")] = it }
        }
        carried = prefs.getInt("carried", 0)
    }

    @Synchronized fun ids(): List<String> = items.keys.toList()
    @Synchronized fun all(): List<JSONObject> = items.values.toList()
    @Synchronized fun has(id: String) = items.containsKey(id)

    /** Envelopes the other side doesn't have, newest first, at most BATCH. */
    @Synchronized fun missingFrom(theirIds: Collection<String>): List<JSONObject> {
        val theirs = theirIds.toHashSet()
        return items.values.reversed().filter { it.getString("id") !in theirs }.take(BATCH)
    }

    /** Keep an envelope if it is new, signed correctly and not stale. Returns true if it was new. */
    @Synchronized fun add(env: JSONObject, fromPeer: Boolean): Boolean {
        val id = env.optString("id")
        if (id.isEmpty() || items.containsKey(id)) return false
        if (System.currentTimeMillis() - env.optLong("ts") > MAX_AGE_MS) return false
        if (env.optString("kind") !in setOf("ask", "msg", "ans")) return false
        if (!verify(env)) return false
        items[id] = env
        while (items.size > MAX_ITEMS) items.remove(items.keys.first())
        if (fromPeer) carried++
        save()
        return true
    }

    /** The first valid answer anyone produced for this question. */
    @Synchronized fun answerFor(askId: String): JSONObject? =
        items.values.firstOrNull { it.getString("kind") == "ans" && it.getJSONObject("body").optString("for") == askId }

    /** Questions in the mesh that nobody has answered yet. */
    @Synchronized fun unansweredAsks(): List<JSONObject> {
        val answered = items.values.filter { it.getString("kind") == "ans" }
            .map { it.getJSONObject("body").optString("for") }.toHashSet()
        return items.values.filter { it.getString("kind") == "ask" && it.getString("id") !in answered }
    }

    @Synchronized fun messagesFor(me: String): List<JSONObject> =
        items.values.filter { it.getString("kind") == "msg" && it.getJSONObject("body").optString("to") == me }

    private fun save() {
        prefs.edit().putString("items", JSONArray(items.values.toList()).toString()).putInt("carried", carried).apply()
    }
}

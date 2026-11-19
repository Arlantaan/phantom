package org.phantom.app

import android.annotation.SuppressLint
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.wifi.WpsInfo
import android.net.wifi.p2p.WifiP2pConfig
import android.net.wifi.p2p.WifiP2pDevice
import android.net.wifi.p2p.WifiP2pManager
import android.os.Build
import android.os.Looper

/**
 * PHANTOM over Wi-Fi Direct: the phone links to a station device-to-device, by itself, the way Quick Share
 * does. It never joins the station as an ordinary Wi-Fi network, so the phone's normal Wi-Fi (and its
 * internet) and mobile data stay exactly as they are. Two ways, tried in turn, both automatic:
 *   1. fast join: join the station's Wi-Fi Direct group directly, with its known name and key;
 *   2. push-button: find the station as a nearby Wi-Fi Direct device and ask to link; the station accepts.
 * The station side is phantom_node/wifi_direct.py. Security does not rest on this link: every PHANTOM
 * question and answer is signed.
 */
@SuppressLint("MissingPermission")   // MainActivity asks for Nearby devices / location first
class WifiDirect(private val ctx: Context, private val log: (String) -> Unit) {
    companion object {
        const val SSID = "DIRECT-PH-PHANTOM"
        const val PASSPHRASE = "phantom-local-ai"
    }

    private val mgr = ctx.getSystemService(WifiP2pManager::class.java)
    private val channel = mgr?.initialize(ctx, Looper.getMainLooper(), null)

    /** The station's address on the Wi-Fi Direct link while linked, e.g. "192.168.137.1"; else null. */
    @Volatile var stationIp: String? = null; private set
    /** Not used any more (the station is never joined as an ordinary Wi-Fi); kept for the link layer. */
    val localNet: android.net.Network? get() = null

    @Volatile private var busySince = 0L      // an attempt is in flight since then (0 = none)
    @Volatile private var lastTry = 0L
    @Volatile private var method = 1          // push-button only: the station shows no network to fast-join
    @Volatile private var tries = 0

    // What happened on this phone's side, step by step, so a failure shows its real reason.
    private val trail = java.util.concurrent.ConcurrentLinkedDeque<String>()
    private fun note(s: String) {
        trail.addLast("${java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.US).format(java.util.Date())} $s")
        while (trail.size > 10) trail.pollFirst()
        log(s)
    }
    private fun granted(p: String) = ctx.checkSelfPermission(p) == android.content.pm.PackageManager.PERMISSION_GRANTED

    /** True when Android won't let PHANTOM use Wi-Fi Direct by itself yet. */
    fun missingPermission() = if (Build.VERSION.SDK_INT >= 33) !granted("android.permission.NEARBY_WIFI_DEVICES")
                              else !granted("android.permission.ACCESS_FINE_LOCATION")

    /** One line for the station and the Stations page: state, then the last steps and Android's answers. */
    fun diag(): String {
        val wm = ctx.applicationContext.getSystemService(android.net.wifi.WifiManager::class.java)
        return "sdk=${Build.VERSION.SDK_INT} nearby=${if (Build.VERSION.SDK_INT >= 33) granted("android.permission.NEARBY_WIFI_DEVICES") else "n/a"} " +
            "location=${granted("android.permission.ACCESS_FINE_LOCATION")} wifiOn=${wm?.isWifiEnabled} p2p=${mgr != null} " +
            "tries=$tries next=${if (method == 0) "fast-join" else "push-button"} station=$stationIp | " + trail.joinToString(" / ")
    }

    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            when (i.action) {
                WifiP2pManager.WIFI_P2P_CONNECTION_CHANGED_ACTION -> checkLink()
                WifiP2pManager.WIFI_P2P_PEERS_CHANGED_ACTION -> if (method == 1 && stationIp == null) pickPeer()
            }
        }
    }

    fun start() {
        if (mgr == null || channel == null) { note("Wi-Fi Direct: not on this phone"); return }
        val f = IntentFilter().apply {
            addAction(WifiP2pManager.WIFI_P2P_CONNECTION_CHANGED_ACTION)
            addAction(WifiP2pManager.WIFI_P2P_PEERS_CHANGED_ACTION)
        }
        if (Build.VERSION.SDK_INT >= 33) ctx.registerReceiver(receiver, f, Context.RECEIVER_NOT_EXPORTED)
        else ctx.registerReceiver(receiver, f)
        checkLink()
    }

    /** PHANTOM is on screen: try to link now instead of waiting for the next round. */
    fun linkNow() { lastTry = 0; keepLinked() }

    /** Called often by the engine: link to the station if we aren't (one attempt at a time, every 15 s). */
    fun keepLinked() {
        if (mgr == null || channel == null || stationIp != null) return
        if (missingPermission()) { if (tries == 0) note("Wi-Fi Direct: waiting for the Nearby devices permission"); return }
        val now = System.currentTimeMillis()
        if (busySince != 0L && now - busySince < 25_000) return        // an attempt is still running
        if (busySince != 0L) { note("Wi-Fi Direct: no answer from Android in 25 s"); busySince = 0; nextMethod() }
        if (now - lastTry < 15_000) return
        lastTry = now; busySince = now; tries++
        if (method == 0) fastJoin() else pushButton()
    }

    private fun nextMethod() { method = 1 }

    private fun listener(what: String, onOk: () -> Unit = {}) = object : WifiP2pManager.ActionListener {
        override fun onSuccess() { note("Wi-Fi Direct: $what accepted by Android"); onOk() }
        override fun onFailure(reason: Int) {
            note("Wi-Fi Direct: $what refused by Android (${reasonName(reason)})")
            busySince = 0; nextMethod()
        }
    }

    /** 1. Join the station's group directly, with its known name and key. Needs Android 10+. */
    private fun fastJoin() {
        if (Build.VERSION.SDK_INT < 29) { busySince = 0; nextMethod(); return }
        note("Wi-Fi Direct: fast join to $SSID")
        val config = WifiP2pConfig.Builder().setNetworkName(SSID).setPassphrase(PASSPHRASE).enablePersistentMode(false).build()
        try { mgr!!.connect(channel, config, listener("fast join") { checkLink() }) }
        catch (e: Exception) { note("Wi-Fi Direct: fast join error ${e.javaClass.simpleName}: ${e.message}"); busySince = 0; nextMethod() }
    }

    /** 2. Look for the station as a nearby Wi-Fi Direct device, then ask to link (the station accepts). */
    private fun pushButton() {
        note("Wi-Fi Direct: looking for the station nearby")
        try { mgr!!.discoverPeers(channel, listener("search")) }
        catch (e: Exception) { note("Wi-Fi Direct: search error ${e.javaClass.simpleName}: ${e.message}"); busySince = 0; nextMethod() }
    }

    private fun pickPeer() {
        try {
            mgr?.requestPeers(channel) { list ->
                val all = list?.deviceList.orEmpty()
                // The station runs its own group, so it shows as a group owner; prefer that, else any computer.
                val station = all.firstOrNull { it.isGroupOwner } ?: all.firstOrNull { it.primaryDeviceType?.startsWith("1-") == true }
                if (station == null) { note("Wi-Fi Direct: ${all.size} device(s) nearby, no station yet"); return@requestPeers }
                connectTo(station)
            }
        } catch (e: Exception) { note("Wi-Fi Direct: peers error ${e.javaClass.simpleName}: ${e.message}") }
    }

    private fun connectTo(d: WifiP2pDevice) {
        note("Wi-Fi Direct: asking ${d.deviceName} to link")
        val config = WifiP2pConfig().apply {
            deviceAddress = d.deviceAddress
            wps.setup = WpsInfo.PBC
            groupOwnerIntent = 0   // the station stays the group owner
        }
        try { mgr!!.connect(channel, config, listener("link to ${d.deviceName}") { checkLink() }) }
        catch (e: Exception) { note("Wi-Fi Direct: link error ${e.javaClass.simpleName}: ${e.message}"); busySince = 0 }
    }

    private fun checkLink() {
        try {
            mgr?.requestConnectionInfo(channel) { info ->
                val ip = if (info != null && info.groupFormed && !info.isGroupOwner) info.groupOwnerAddress?.hostAddress else null
                if (ip != stationIp) note(if (ip != null) "Wi-Fi Direct: LINKED to the station at $ip" else "Wi-Fi Direct: link closed")
                if (ip != null) { busySince = 0; tries = 0 }
                stationIp = ip
            }
        } catch (_: SecurityException) { }
    }

    private fun reasonName(r: Int) = when (r) {
        WifiP2pManager.P2P_UNSUPPORTED -> "Wi-Fi Direct not supported"
        WifiP2pManager.BUSY -> "busy"
        WifiP2pManager.ERROR -> "internal error"
        3 -> "no service requests"   // WifiP2pManager.NO_SERVICE_REQUESTS
        else -> "code $r"
    }

    fun stop() { runCatching { ctx.unregisterReceiver(receiver) } }
}

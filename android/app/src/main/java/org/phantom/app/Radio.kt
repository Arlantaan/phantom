package org.phantom.app

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothGattServer
import android.bluetooth.BluetoothGattServerCallback
import android.bluetooth.BluetoothGattService
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.le.AdvertiseCallback
import android.bluetooth.le.AdvertiseData
import android.bluetooth.le.AdvertiseSettings
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanFilter
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.os.Build
import android.os.ParcelUuid
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.util.UUID
import java.util.concurrent.CompletableFuture
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors
import java.util.concurrent.Semaphore
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

/**
 * PHANTOM over Bluetooth Low Energy: no SIM, no Wi-Fi network, no pairing.
 *
 * Every phone is both:
 *  - a BEACON (GATT server): it advertises the PHANTOM service plus, in its scan response, how many hops
 *    it is from the internet and the start of its PHANTOM number. Gateways and other phones connect to it.
 *  - a SCANNER (GATT client): it connects to PHANTOM phones it hears and swaps envelopes with them.
 * Only the phone with the smaller number initiates a link, so each pair of phones has exactly one link.
 *
 * Wire format, both directions: [msgId: 2 bytes][index: 1][count: 1][payload] chunks of a JSON object.
 * A JSON object with "m" is a request; with "c" it is the response to the request with the same msgId.
 *   Beacon -> its central: notifications on UP.  Central -> beacon: writes on DOWN.
 *   A gateway central announces itself with {"m":"HELLO","role":"gateway"}; phones send role "phone".
 */
@SuppressLint("MissingPermission")  // MainActivity requests the Bluetooth permissions before start()
class Radio(
    private val ctx: Context,
    private val myId: String,
    private val onMeshRequest: (JSONObject) -> JSONObject,   // a nearby phone's SYNC / PUSH
    private val onChange: () -> Unit,
) {
    companion object {
        val SERVICE: UUID = UUID.fromString("7a1e0001-6b2f-4e57-9c3d-50a0b1a5e001")
        val UP: UUID = UUID.fromString("7a1e0002-6b2f-4e57-9c3d-50a0b1a5e001")
        val DOWN: UUID = UUID.fromString("7a1e0003-6b2f-4e57-9c3d-50a0b1a5e001")
        val CCCD: UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")
        const val HEADER = 4
        const val LONG_EXTRA = 4          // extra header bytes of a long message: 2-byte index, 2-byte count
        const val MAX_ATTRIBUTE = 512
        const val MAKER = 0xFFFF          // Bluetooth SIG "no company" id, used for test/experimental data
        const val MAX_PEERS = 4
        const val UNKNOWN_HOPS = 255
    }

    private val manager = ctx.getSystemService(BluetoothManager::class.java)
    private var server: BluetoothGattServer? = null
    private lateinit var up: BluetoothGattCharacteristic
    // Bluetooth sends one message at a time, so its work waits in line on at most 4 threads. This used to be an
    // unlimited pool: on a slow link every waiting message got its own thread, until Android refused to make
    // more and PHANTOM crashed (OutOfMemoryError: pthread_create). Past 64 waiting, the oldest is dropped;
    // whoever sent it times out and tries again.
    private val work = java.util.concurrent.ThreadPoolExecutor(4, 4, 30, TimeUnit.SECONDS,
        java.util.concurrent.LinkedBlockingQueue(64), java.util.concurrent.ThreadPoolExecutor.DiscardOldestPolicy())
        .apply { allowCoreThreadTimeOut(true) }
    private val nextId = AtomicInteger(1)

    @Volatile var status = "off"; private set

    /** The last Bluetooth events, newest first, for the diagnostics panel. */
    val events = java.util.concurrent.ConcurrentLinkedDeque<String>()
    fun log(msg: String) {
        val t = java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.US).format(java.util.Date())
        events.addFirst("$t $msg")
        while (events.size > 25) events.pollLast()
        onChange()
    }

    // Packet size agreed per connection. The agreement can arrive before the connection is registered,
    // so it is kept by address and applied when the connection appears.
    private val mtus = ConcurrentHashMap<String, Int>()
    @Volatile private var advertisedHops = -1

    // ---------------- beacon side: the devices connected to this phone ------------------------------

    private class Central(val device: BluetoothDevice) {
        @Volatile var subscribed = false
        @Volatile var mtu = 23
        @Volatile var role = "unknown"
        val rebuild = Reassembler()
    }
    private val centrals = ConcurrentHashMap<String, Central>()
    private val notifyLock = Any()
    private val notified = Semaphore(0)
    private val pendingGateway = ConcurrentHashMap<Int, CompletableFuture<JSONObject>>()

    private val gateway get() = centrals.values.firstOrNull { it.role == "gateway" && it.subscribed }
    val ready get() = gateway != null
    val gatewayMtu get() = gateway?.mtu ?: 0

    // ---------------- scanner side: the phones this phone connected to ------------------------------

    inner class Peer(val device: BluetoothDevice, val number: String) {
        @Volatile var gatt: BluetoothGatt? = null
        @Volatile var ready = false
        @Volatile var mtu = 23
        @Volatile var hops = UNKNOWN_HOPS
        val pending = ConcurrentHashMap<Int, CompletableFuture<JSONObject>>()
        val rebuild = Reassembler()
        val writeDone = Semaphore(0)
        val opLock = Any()

        /** One request to this nearby phone; blocks until its response. */
        fun request(req: JSONObject, timeoutMs: Long = 15_000): JSONObject {
            val g = gatt ?: throw Link.Unreachable("peer gone")
            val id = nextId.getAndIncrement() and 0xFFFF
            val f = CompletableFuture<JSONObject>(); pending[id] = f
            try {
                val down = g.getService(SERVICE)?.getCharacteristic(DOWN) ?: throw Link.Unreachable("no PHANTOM service")
                synchronized(opLock) {
                    for (chunk in chunks(id, req.toString().toByteArray(Charsets.UTF_8), mtu)) {
                        writeDone.drainPermits()
                        val ok = if (Build.VERSION.SDK_INT >= 33)
                            g.writeCharacteristic(down, chunk, BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT) == BluetoothGatt.GATT_SUCCESS
                        else @Suppress("DEPRECATION") run {
                            down.writeType = BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT; down.value = chunk; g.writeCharacteristic(down)
                        }
                        if (!ok || !writeDone.tryAcquire(3, TimeUnit.SECONDS)) throw Link.Unreachable("write to peer failed")
                    }
                }
                return f.get(timeoutMs, TimeUnit.MILLISECONDS)
            } catch (e: Link.Unreachable) { throw e
            } catch (e: Exception) { throw Link.Unreachable("peer: ${e.message}")
            } finally { pending.remove(id) }
        }
    }
    val peers = ConcurrentHashMap<String, Peer>()      // by device address
    private val lastAttempt = ConcurrentHashMap<String, Long>()

    val peerCount get() = peers.values.count { it.ready } + centrals.values.count { it.role == "phone" && it.subscribed }

    // ---------------- start / advertise / scan --------------------------------------------------------

    /** Switch everything off: beacon, scanner, links. Called when the app is really closed. */
    fun stop() {
        val adapter = manager?.adapter ?: return
        runCatching {
            if (Build.VERSION.SDK_INT >= 26) beaconSet?.let { adapter.bluetoothLeAdvertiser?.stopAdvertisingSet(beaconSetCallback) }
            adapter.bluetoothLeAdvertiser?.stopAdvertising(advertiseCallback)
        }
        runCatching { adapter.bluetoothLeScanner?.stopScan(scanCallback) }
        peers.values.forEach { p -> runCatching { p.gatt?.disconnect(); p.gatt?.close() } }
        peers.clear()
        runCatching { server?.close() }
        server = null; beaconSet = null; advertisedHops = -1
        work.shutdownNow()
    }

    fun start(hops: Int) {
        val adapter = manager?.adapter
        if (adapter == null || !adapter.isEnabled) { status = "Bluetooth is off"; onChange(); return }
        if (server == null) {
            server = manager.openGattServer(ctx, serverCallback)
            up = BluetoothGattCharacteristic(UP, BluetoothGattCharacteristic.PROPERTY_NOTIFY or BluetoothGattCharacteristic.PROPERTY_READ,
                BluetoothGattCharacteristic.PERMISSION_READ).apply {
                addDescriptor(BluetoothGattDescriptor(CCCD, BluetoothGattDescriptor.PERMISSION_READ or BluetoothGattDescriptor.PERMISSION_WRITE))
            }
            val down = BluetoothGattCharacteristic(DOWN,
                BluetoothGattCharacteristic.PROPERTY_WRITE or BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE,
                BluetoothGattCharacteristic.PERMISSION_WRITE)
            server!!.addService(BluetoothGattService(SERVICE, BluetoothGattService.SERVICE_TYPE_PRIMARY).apply {
                addCharacteristic(up); addCharacteristic(down)
            })
            adapter.bluetoothLeScanner?.startScan(
                listOf(ScanFilter.Builder().setServiceUuid(ParcelUuid(SERVICE)).build()),
                ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), scanCallback)
        }
        advertise(hops)
    }

    @Volatile private var beaconSet: android.bluetooth.le.AdvertisingSet? = null

    private val beaconSetCallback by lazy {
        object : android.bluetooth.le.AdvertisingSetCallback() {
            override fun onAdvertisingSetStarted(set: android.bluetooth.le.AdvertisingSet?, txPower: Int, st: Int) {
                if (st == ADVERTISE_SUCCESS && set != null) {
                    beaconSet = set
                    set.setScanResponseData(scanResponse(advertisedHops))
                    status = "beacon on"; log("beacon on")
                } else { status = "beacon failed ($st)"; log("beacon FAILED to start, code $st") }
                onChange()
            }
            override fun onAdvertisingSetStopped(set: android.bluetooth.le.AdvertisingSet?) { log("beacon stopped") }
        }
    }

    private fun scanResponse(h: Int) =
        // [hops to internet][first 8 characters of this phone's PHANTOM number]
        AdvertiseData.Builder().addManufacturerData(MAKER, byteArrayOf(h.toByte()) + myId.take(8).toByteArray()).build()

    /**
     * Announce our distance to the internet. On Android 8+ the beacon is updated in place: restarting
     * it would give the phone a new random Bluetooth address, and every linked device would lose it.
     */
    fun advertise(hops: Int) {
        val h = hops.coerceIn(0, UNKNOWN_HOPS)
        if (h == advertisedHops) return
        val adv = manager?.adapter?.bluetoothLeAdvertiser ?: run { status = "this phone cannot send a Bluetooth beacon"; onChange(); return }
        if (Build.VERSION.SDK_INT >= 26) {
            val first = advertisedHops < 0
            advertisedHops = h
            beaconSet?.let { it.setScanResponseData(scanResponse(h)); return }
            if (!first) return   // the set is still starting; its first data is already close enough
            adv.startAdvertisingSet(
                android.bluetooth.le.AdvertisingSetParameters.Builder()
                    .setLegacyMode(true).setConnectable(true).setScannable(true)
                    .setInterval(android.bluetooth.le.AdvertisingSetParameters.INTERVAL_LOW)
                    .setTxPowerLevel(android.bluetooth.le.AdvertisingSetParameters.TX_POWER_HIGH).build(),
                AdvertiseData.Builder().addServiceUuid(ParcelUuid(SERVICE)).setIncludeDeviceName(false).build(),
                scanResponse(h), null, null, beaconSetCallback)
            return
        }
        if (advertisedHops >= 0) adv.stopAdvertising(advertiseCallback)
        advertisedHops = h
        adv.startAdvertising(
            AdvertiseSettings.Builder().setAdvertiseMode(AdvertiseSettings.ADVERTISE_MODE_LOW_LATENCY)
                .setTxPowerLevel(AdvertiseSettings.ADVERTISE_TX_POWER_HIGH).setConnectable(true).build(),
            AdvertiseData.Builder().addServiceUuid(ParcelUuid(SERVICE)).setIncludeDeviceName(false).build(),
            scanResponse(h), advertiseCallback)
    }

    private val advertiseCallback = object : AdvertiseCallback() {
        override fun onStartSuccess(s: AdvertiseSettings) { status = "beacon on"; onChange() }
        override fun onStartFailure(code: Int) { status = "beacon failed ($code)"; onChange() }
    }

    private val scanCallback = object : ScanCallback() {
        override fun onScanResult(type: Int, r: ScanResult) {
            val data = r.scanRecord?.getManufacturerSpecificData(MAKER) ?: return   // a gateway or old phone: not a mesh peer
            if (data.size < 2) return
            val number = String(data, 1, data.size - 1)
            val addr = r.device.address
            peers[addr]?.let { it.hops = data[0].toInt() and 0xFF; return }
            // One link per pair: the phone with the smaller number connects.
            if (number <= myId.take(8) || peers.size >= MAX_PEERS) return
            val now = System.currentTimeMillis()
            if (now - (lastAttempt[addr] ?: 0) < 20_000) return
            lastAttempt[addr] = now
            val p = Peer(r.device, number).also { it.hops = data[0].toInt() and 0xFF }
            peers[addr] = p
            p.gatt = r.device.connectGatt(ctx, false, peerCallback(p), BluetoothDevice.TRANSPORT_LE)
        }
    }

    private fun peerCallback(p: Peer) = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(g: BluetoothGatt, st: Int, newState: Int) {
            if (newState == BluetoothProfile.STATE_CONNECTED) g.requestMtu(247)
            else { p.ready = false; peers.remove(p.device.address); g.close(); p.pending.values.forEach { it.completeExceptionally(Link.Unreachable("peer left")) }; onChange() }
        }
        override fun onMtuChanged(g: BluetoothGatt, mtu: Int, st: Int) { p.mtu = mtu; g.discoverServices() }
        override fun onServicesDiscovered(g: BluetoothGatt, st: Int) {
            val upC = g.getService(SERVICE)?.getCharacteristic(UP) ?: return g.disconnect()
            g.setCharacteristicNotification(upC, true)
            val d = upC.getDescriptor(CCCD)
            if (Build.VERSION.SDK_INT >= 33) g.writeDescriptor(d, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE)
            else @Suppress("DEPRECATION") run { d.value = BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE; g.writeDescriptor(d) }
        }
        override fun onDescriptorWrite(g: BluetoothGatt, d: BluetoothGattDescriptor, st: Int) {
            work.execute {
                try {
                    p.request(JSONObject().put("m", "HELLO").put("role", "phone").put("number", myId))
                    p.ready = true; onChange()
                } catch (_: Exception) { g.disconnect() }
            }
        }
        override fun onCharacteristicWrite(g: BluetoothGatt, c: BluetoothGattCharacteristic, st: Int) { p.writeDone.release() }
        override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic, value: ByteArray) { fromPeer(p, value) }
        @Deprecated("API < 33") override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic) {
            @Suppress("DEPRECATION") if (Build.VERSION.SDK_INT < 33) fromPeer(p, c.value)
        }
    }

    private fun fromPeer(p: Peer, chunk: ByteArray) {
        val (id, json) = p.rebuild.add(chunk) ?: return
        if (json.has("c")) p.pending[id]?.complete(json)   // a beacon only sends us responses
    }

    // ---------------- requests to the gateway (this phone's HTTP path, carried over Bluetooth) --------

    fun call(method: String, path: String, body: String?, timeoutMs: Int): Pair<Int, String> {
        val gw = gateway ?: throw Link.Unreachable("no Bluetooth gateway")
        val room = (payload(gw.mtu) - LONG_EXTRA) * 0xFFFF
        val size = JSONObject().put("m", method).put("p", path).apply { if (body != null) put("b", body) }.toString().toByteArray().size
        if (size > room) throw Link.Unreachable("message is $size bytes but this Bluetooth link carries at most $room (packet ${gw.mtu})")
        val id = nextId.getAndIncrement() and 0xFFFF
        val f = CompletableFuture<JSONObject>(); pendingGateway[id] = f
        try {
            val req = JSONObject().put("m", method).put("p", path).apply { if (body != null) put("b", body) }
            notifyTo(gw, id, req)
            val r = f.get(timeoutMs.toLong() + 3000, TimeUnit.MILLISECONDS)
            return r.getInt("c") to r.optString("t")
        } catch (e: Link.Unreachable) { throw e
        } catch (e: Exception) { throw Link.Unreachable("Bluetooth link: ${e.message}")
        } finally { pendingGateway.remove(id) }
    }

    private fun notifyTo(c: Central, id: Int, json: JSONObject) {
        synchronized(notifyLock) {
            for (chunk in chunks(id, json.toString().toByteArray(Charsets.UTF_8), c.mtu)) {
                notified.drainPermits()
                val ok = if (Build.VERSION.SDK_INT >= 33) server?.notifyCharacteristicChanged(c.device, up, false, chunk) == BluetoothGatt.GATT_SUCCESS
                         else @Suppress("DEPRECATION") run { up.value = chunk; server?.notifyCharacteristicChanged(c.device, up, false) == true }
                if (!ok || !notified.tryAcquire(2, TimeUnit.SECONDS)) throw Link.Unreachable("Bluetooth send failed")
            }
        }
    }

    private val serverCallback = object : BluetoothGattServerCallback() {
        override fun onConnectionStateChange(device: BluetoothDevice, st: Int, newState: Int) {
            if (newState == BluetoothProfile.STATE_CONNECTED) {
                centrals[device.address] = Central(device).also { it.mtu = mtus[device.address] ?: 23 }
                log("linked: ${device.address} (packet ${mtus[device.address] ?: 23})")
            } else centrals.remove(device.address)?.let { gone ->
                log("unlinked: ${device.address}")
                if (gone.role == "gateway") pendingGateway.values.forEach { it.completeExceptionally(Link.Unreachable("gateway left")) }
            }
            onChange()
        }
        override fun onMtuChanged(device: BluetoothDevice, m: Int) {
            mtus[device.address] = m; centrals[device.address]?.mtu = m; log("packet size $m with ${device.address}")
        }
        override fun onNotificationSent(device: BluetoothDevice, st: Int) { notified.release() }
        override fun onDescriptorWriteRequest(device: BluetoothDevice, requestId: Int, d: BluetoothGattDescriptor,
                                              prepared: Boolean, responseNeeded: Boolean, offset: Int, value: ByteArray) {
            if (d.uuid == CCCD) centrals[device.address]?.let { c ->
                c.subscribed = value.isNotEmpty() && value[0].toInt() != 0
                // Older gateway bridges never say HELLO: treat an unannounced subscriber as a gateway after a moment.
                work.execute { Thread.sleep(1500); if (c.role == "unknown" && c.subscribed) { c.role = "gateway"; onChange() } }
            }
            if (responseNeeded) server?.sendResponse(device, requestId, BluetoothGatt.GATT_SUCCESS, 0, null)
            onChange()
        }
        override fun onCharacteristicReadRequest(device: BluetoothDevice, requestId: Int, offset: Int, c: BluetoothGattCharacteristic) {
            server?.sendResponse(device, requestId, BluetoothGatt.GATT_SUCCESS, 0, "PHANTOM".toByteArray())
        }
        override fun onCharacteristicWriteRequest(device: BluetoothDevice, requestId: Int, ch: BluetoothGattCharacteristic,
                                                  prepared: Boolean, responseNeeded: Boolean, offset: Int, value: ByteArray) {
            if (responseNeeded) server?.sendResponse(device, requestId, BluetoothGatt.GATT_SUCCESS, 0, null)
            val c = centrals[device.address] ?: return log("write from an unregistered link ${device.address}")
            if (ch.uuid != DOWN) return
            if (prepared || offset != 0) return log("long write ignored (${value.size} bytes at $offset)")
            val (id, json) = c.rebuild.add(value) ?: return
            if (json.has("c")) { pendingGateway[id]?.complete(json); return }      // the gateway answering us
            work.execute {                                                          // a request from a central
                val resp = try {
                    when (json.optString("m")) {
                        "HELLO" -> { c.role = json.optString("role", "phone"); onChange(); JSONObject().put("c", 200) }
                        "SYNC", "PUSH" -> onMeshRequest(json).put("c", 200)
                        else -> JSONObject().put("c", 404)
                    }
                } catch (e: Exception) { JSONObject().put("c", 500).put("t", e.message) }
                val m = json.optString("m")
                val r = runCatching { notifyTo(c, id, fit(resp, c.mtu)) }
                log("$m from ${c.role}: " + (r.exceptionOrNull()?.let { "reply FAILED (${it.message})" }
                    ?: "replied (${resp.optJSONArray("items")?.length() ?: 0} items, packet ${c.mtu})"))
            }
        }
    }

    /**
     * Bytes of message per packet. A Bluetooth attribute value can never exceed 512 bytes (Bluetooth Core
     * spec), whatever packet size the link announces; a larger notification or write is silently dropped.
     */
    private fun payload(mtu: Int) = (minOf(mtu - 3, MAX_ATTRIBUTE) - HEADER).coerceAtLeast(16)

    /** Trim a reply until it fits in 255 packets: drop carried items first, then the oldest ids. */
    private fun fit(resp: JSONObject, mtu: Int): JSONObject {
        val budget = payload(mtu) * 250
        fun size() = resp.toString().toByteArray(Charsets.UTF_8).size
        resp.optJSONArray("items")?.let { a -> while (size() > budget && a.length() > 0) a.remove(a.length() - 1) }
        resp.optJSONArray("ids")?.let { a -> while (size() > budget && a.length() > 0) a.remove(0) }
        return resp
    }

    // ---------------- framing -------------------------------------------------------------------------

    // A message is cut into packets and rebuilt on the other side, whatever packet size the link allows.
    //   Up to 255 packets:  [id: 2][index: 1][count: 1][payload]
    //   More (a photo over a small-packet link): [id: 2][0][0][index: 2][count: 2][payload], up to 65535 packets.
    // Count 0 marks the long form, so an older receiver drops those packets instead of misreading them.

    private fun chunks(id: Int, data: ByteArray, mtu: Int): List<ByteArray> {
        val size = payload(mtu)
        val count = maxOf(1, (data.size + size - 1) / size)
        fun part(i: Int, n: Int) = data.copyOfRange(minOf(data.size, i * n), minOf(data.size, (i + 1) * n))
        if (count <= 255) return (0 until count).map { i ->
            byteArrayOf((id shr 8).toByte(), id.toByte(), i.toByte(), count.toByte()) + part(i, size)
        }
        val big = size - LONG_EXTRA
        val bigCount = (data.size + big - 1) / big
        if (bigCount > 0xFFFF) throw Link.Unreachable("message too large for Bluetooth")
        return (0 until bigCount).map { i ->
            byteArrayOf((id shr 8).toByte(), id.toByte(), 0, 0, (i shr 8).toByte(), i.toByte(),
                (bigCount shr 8).toByte(), bigCount.toByte()) + part(i, big)
        }
    }

    class Reassembler {
        private val parts = ConcurrentHashMap<Int, Array<ByteArray?>>()
        fun add(chunk: ByteArray): Pair<Int, JSONObject>? {
            if (chunk.size < HEADER) return null
            val id = ((chunk[0].toInt() and 0xFF) shl 8) or (chunk[1].toInt() and 0xFF)
            var index = chunk[2].toInt() and 0xFF
            var count = chunk[3].toInt() and 0xFF
            var start = HEADER
            if (count == 0 && index == 0 && chunk.size >= HEADER + LONG_EXTRA) {   // the long form
                index = ((chunk[4].toInt() and 0xFF) shl 8) or (chunk[5].toInt() and 0xFF)
                count = ((chunk[6].toInt() and 0xFF) shl 8) or (chunk[7].toInt() and 0xFF)
                start = HEADER + LONG_EXTRA
            }
            if (count == 0 || index >= count) return null
            val arr = parts.getOrPut(id) { arrayOfNulls(count) }.let { if (it.size != count) arrayOfNulls<ByteArray>(count).also { n -> parts[id] = n } else it }
            arr[index] = chunk.copyOfRange(start, chunk.size)
            if (arr.any { it == null }) return null
            parts.remove(id)
            val text = ByteArrayOutputStream().apply { arr.forEach { write(it!!) } }.toString("UTF-8")
            return runCatching { id to JSONObject(text) }.getOrNull()
        }
    }
}

package org.phantom.app

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.MediaStore
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.core.content.FileProvider
import androidx.webkit.WebViewAssetLoader
import java.io.File

/**
 * The PHANTOM screen: the same chat as the web (phantom_node/static/chat.js, bundled into the app), talking
 * to the engine (Node) through Bridge. The engine runs in the KeepAlive service: closing, locking or losing
 * this screen never stops the network.
 */
class MainActivity : Activity() {
    companion object { private const val PHOTO = 7; private const val LOCATION = 10 }
    private var pendingGeo: Pair<String, android.webkit.GeolocationPermissions.Callback>? = null
    private lateinit var node: Node
    private lateinit var web: WebView
    private lateinit var voice: Voice
    private lateinit var compass: Compass

    // The bundled page is served from a private https origin, so the chat's JavaScript modules load normally.
    private val assets by lazy {
        WebViewAssetLoader.Builder().addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(this))
            // the station's offline maps, downloaded into the app's own storage
            .addPathHandler("/maps/", WebViewAssetLoader.InternalStoragePathHandler(this, File(filesDir, "maps").apply { mkdirs() }))
            .build()
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        node = Node.get(this)
        web = WebView(this).apply {
            setBackgroundColor(Color.parseColor("#050806"))
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true            // chats and saved answers live in localStorage
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            settings.setGeolocationEnabled(true)        // "Add my location": GPS, works with no internet
            addJavascriptInterface(Bridge(node), "PhantomApp")
            webViewClient = object : WebViewClient() {
                override fun shouldInterceptRequest(view: WebView, req: WebResourceRequest): WebResourceResponse? =
                    assets.shouldInterceptRequest(req.url)
                override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
                    if (req.url.host == "appassets.androidplatform.net") return false
                    // Anything else (a link in an answer) opens outside PHANTOM, never inside this screen.
                    runCatching { startActivity(Intent(Intent.ACTION_VIEW, req.url)) }
                    return true
                }
            }
            // The chat's + button asks for a photo. A WebView can't open the camera or gallery by itself: we do it.
            webChromeClient = object : WebChromeClient() {
                // The chat asks for the location only when you tap "Add my location". Android asks you once.
                override fun onGeolocationPermissionsShowPrompt(origin: String, cb: android.webkit.GeolocationPermissions.Callback) {
                    if (checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION) == android.content.pm.PackageManager.PERMISSION_GRANTED) {
                        cb.invoke(origin, true, false)
                    } else {
                        pendingGeo = origin to cb
                        requestPermissions(arrayOf(android.Manifest.permission.ACCESS_FINE_LOCATION,
                            android.Manifest.permission.ACCESS_COARSE_LOCATION), LOCATION)
                    }
                }
                override fun onShowFileChooser(view: WebView, cb: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
                    photoCallback?.onReceiveValue(null)   // a chooser left open earlier is closed with no photo
                    photoCallback = cb
                    // "Take a photo" asks with capture on: open the camera straight away. "Upload a photo": the gallery.
                    return runCatching { pickPhoto(camera = params.isCaptureEnabled) }.isSuccess
                        .also { ok -> if (!ok) { cb.onReceiveValue(null); photoCallback = null } }
                }
            }
        }
        voice = Voice(this, web) { lang, pcm -> node.link.hear(lang, pcm) }   // the station hears what this phone can't
        compass = Compass(this, web)
        web.addJavascriptInterface(voice, "PhantomVoice")   // mic and read-aloud for the chat
        web.loadUrl("https://appassets.androidplatform.net/assets/web/index.html")
        setContentView(web)

        val wanted = mutableListOf<String>()
        if (Build.VERSION.SDK_INT >= 33) wanted += "android.permission.POST_NOTIFICATIONS"
        if (Build.VERSION.SDK_INT >= 31) wanted += listOf("android.permission.BLUETOOTH_ADVERTISE",
            "android.permission.BLUETOOTH_CONNECT", "android.permission.BLUETOOTH_SCAN")
        if (Build.VERSION.SDK_INT >= 33) wanted += "android.permission.NEARBY_WIFI_DEVICES"   // Wi-Fi Direct to stations
        else wanted += "android.permission.ACCESS_FINE_LOCATION"   // Android 12 and older: Bluetooth beacons, Wi-Fi Direct
        val missing = wanted.filter { checkSelfPermission(it) != android.content.pm.PackageManager.PERMISSION_GRANTED }
        if (missing.isNotEmpty()) requestPermissions(missing.toTypedArray(), 1) else KeepAlive.start(this)
    }

    // --- photos: camera or gallery, handed back to the chat ---------------------------------------------

    private var photoCallback: ValueCallback<Array<Uri>>? = null
    private var cameraPhoto: File? = null

    /** `camera`: open the phone's camera app now. Otherwise pick an existing photo (gallery, files). */
    private fun pickPhoto(camera: Boolean) {
        cameraPhoto = null
        val intent = if (camera) {
            val dir = File(cacheDir, "photos").apply { mkdirs(); listFiles()?.forEach { it.delete() } }   // old shots go
            val shot = File(dir, "phantom-${System.currentTimeMillis()}.jpg").also { cameraPhoto = it }
            Intent(MediaStore.ACTION_IMAGE_CAPTURE)
                .putExtra(MediaStore.EXTRA_OUTPUT, FileProvider.getUriForFile(this, "$packageName.photos", shot))
                .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION or Intent.FLAG_GRANT_READ_URI_PERMISSION)
        } else Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("image/*")
        @Suppress("DEPRECATION") startActivityForResult(intent, PHOTO)
    }

    @Deprecated("Activity result API needs AndroidX activity; this screen is a plain Activity")
    override fun onActivityResult(code: Int, result: Int, data: Intent?) {
        @Suppress("DEPRECATION") super.onActivityResult(code, result, data)
        if (code == Voice.VOICE_SCREEN) { voice.voiceScreenResult(result == RESULT_OK, data); return }
        if (code != PHOTO) return
        val cb = photoCallback ?: return
        photoCallback = null
        val picked = data?.data
        val shot = cameraPhoto?.takeIf { it.length() > 0 }
        val uri = when {
            result != RESULT_OK -> null
            shot != null -> FileProvider.getUriForFile(this, "$packageName.photos", shot)   // from the camera
            picked != null -> picked                                              // from the gallery or files
            else -> null
        }
        cb.onReceiveValue(uri?.let { arrayOf(it) })
    }

    private var askedWifiPermission = false
    private var askedWifiOn = false

    /**
     * Wi-Fi Direct needs the phone's Wi-Fi switched on (on, not connected to anything). With it off, PHANTOM
     * can only use Bluetooth, which is far slower. Apps can't switch Wi-Fi on themselves since Android 10, so
     * show Android's small Wi-Fi panel once per launch: one tap and it's on.
     */
    private fun askWifiOn() {
        if (askedWifiOn) return
        val wm = applicationContext.getSystemService(android.net.wifi.WifiManager::class.java) ?: return
        if (wm.isWifiEnabled) return
        askedWifiOn = true
        if (Build.VERSION.SDK_INT >= 29) {
            android.widget.Toast.makeText(this, "Turn on Wi-Fi so PHANTOM can reach the station fast. No network needed.",
                android.widget.Toast.LENGTH_LONG).show()
            runCatching { startActivity(Intent(android.provider.Settings.Panel.ACTION_WIFI)) }
        } else @Suppress("DEPRECATION") runCatching { wm.isWifiEnabled = true }
    }

    override fun onResume() {
        super.onResume()
        // Linking to a station's Wi-Fi by itself needs "Nearby devices" (Android 13+) or location (older).
        // Ask whenever it's missing, not just on the very first launch.
        if (node.wifiDirect.missingPermission() && !askedWifiPermission) {
            askedWifiPermission = true
            requestPermissions(arrayOf(if (Build.VERSION.SDK_INT >= 33) "android.permission.NEARBY_WIFI_DEVICES"
                                       else "android.permission.ACCESS_FINE_LOCATION"), 1)
        } else {
            askWifiOn()
            node.wifiDirect.linkNow()   // on screen: link to a station's Wi-Fi now (Android asks "Connect?" once, ever)
        }
        compass.start()   // which way you face, for the arrow on the map
        node.listener = { web.evaluateJavascript("window.phantomChanged && window.phantomChanged()", null) }
    }
    override fun onPause() { node.listener = null; compass.stop(); super.onPause() }
    override fun onDestroy() { voice.close(); web.destroy(); super.onDestroy() }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, results: IntArray) {
        if (code == LOCATION) {
            pendingGeo?.let { (origin, cb) -> cb.invoke(origin, results.any { it == android.content.pm.PackageManager.PERMISSION_GRANTED }, false) }
            pendingGeo = null; return
        }
        if (code == Voice.MIC_PERMISSION) {
            voice.permissionResult(results.firstOrNull() == android.content.pm.PackageManager.PERMISSION_GRANTED); return
        }
        KeepAlive.start(this)        // starts the engine with whatever we were allowed
        node.wifiDirect.linkNow()    // and links to a station's Wi-Fi now that we may
    }

    /** Back hides PHANTOM instead of closing it: the network keeps running in the background. */
    @Deprecated("Back button") override fun onBackPressed() { moveTaskToBack(true) }
}

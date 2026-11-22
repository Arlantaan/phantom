package org.phantom.app

import android.app.Activity
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.view.Surface
import android.webkit.WebView
import kotlin.math.abs

/** The phone's compass: which way you are facing, from its own sensors (no internet, no GPS needed).
 *  Sent to the map as degrees from north, so the "you are here" dot gets an arrow. */
class Compass(private val activity: Activity, private val web: WebView) : SensorEventListener {
    private val sensors = activity.getSystemService(Activity.SENSOR_SERVICE) as SensorManager
    private val rotation = sensors.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR)
        ?: sensors.getDefaultSensor(Sensor.TYPE_GEOMAGNETIC_ROTATION_VECTOR)
    private val m = FloatArray(9)
    private val r = FloatArray(9)
    private var east = 0.0
    private var north = 0.0
    private var sent = -999.0
    private var sentAt = 0L
    private var rough = false

    fun start() { rotation?.let { sensors.registerListener(this, it, SensorManager.SENSOR_DELAY_GAME) } }
    fun stop() { sensors.unregisterListener(this) }

    override fun onSensorChanged(e: SensorEvent) {
        SensorManager.getRotationMatrixFromVector(m, e.values)
        // The arrow follows the top of the screen, whichever way the phone is turned.
        @Suppress("DEPRECATION")
        val (x, y) = when (activity.windowManager.defaultDisplay.rotation) {
            Surface.ROTATION_90 -> SensorManager.AXIS_Y to SensorManager.AXIS_MINUS_X
            Surface.ROTATION_180 -> SensorManager.AXIS_MINUS_X to SensorManager.AXIS_MINUS_Y
            Surface.ROTATION_270 -> SensorManager.AXIS_MINUS_Y to SensorManager.AXIS_X
            else -> SensorManager.AXIS_X to SensorManager.AXIS_Y
        }
        SensorManager.remapCoordinateSystem(m, x, y, r)
        // Where you face = the top of the phone plus the back of the phone, both flattened onto the ground.
        // Flat in the hand the top points ahead; held up to look at it the back points ahead; tilted in
        // between both point the same way. (getOrientation flips and spins when the phone is upright.)
        val e1 = (r[1] - r[2]).toDouble(); val n1 = (r[4] - r[5]).toDouble()
        val len = Math.hypot(e1, n1); if (len < 1e-3) return
        // Smooth out the sensor's shiver: follow real turns, ignore the jitter.
        val k = 0.12
        east += k * (e1 / len - east); north += k * (n1 / len - north)
        val deg = (Math.toDegrees(Math.atan2(east, north)) + 360) % 360
        val now = System.currentTimeMillis()
        var diff = abs(deg - sent); if (diff > 180) diff = 360 - diff
        val bad = e.accuracy <= SensorManager.SENSOR_STATUS_ACCURACY_LOW
        if ((diff < 3 || now - sentAt < 100) && bad == rough) return
        sent = deg; sentAt = now; rough = bad
        web.evaluateJavascript("window.phantomHeading && window.phantomHeading(${deg.toInt()}, ${bad})", null)
    }

    override fun onAccuracyChanged(s: Sensor?, accuracy: Int) {}
}

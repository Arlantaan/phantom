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
 *  Sent to the map as degrees from north, so the "you are here" dot gets an arrow.
 *
 *  Built from the two sensors every phone has, the magnet sensor and gravity, each smoothed hard, the way
 *  plain compass apps do. (Android's "rotation vector" is only good with a real gyroscope; budget phones
 *  imitate one, and that imitation wobbles and drifts.) */
class Compass(private val activity: Activity, private val web: WebView) : SensorEventListener {
    private val sensors = activity.getSystemService(Activity.SENSOR_SERVICE) as SensorManager
    private val accel = sensors.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
    private val magnet = sensors.getDefaultSensor(Sensor.TYPE_MAGNETIC_FIELD)
    private val gravity = FloatArray(3)
    private val field = FloatArray(3)
    private var haveG = false
    private var haveM = false
    private val m = FloatArray(9)
    private val r = FloatArray(9)
    private var east = 0.0
    private var north = 0.0
    private var started = false
    private var sent = -999.0
    private var sentAt = 0L
    private var rough = false
    private var sentRough = false

    fun start() {
        if (accel == null || magnet == null) return
        sensors.registerListener(this, accel, SensorManager.SENSOR_DELAY_GAME)
        sensors.registerListener(this, magnet, SensorManager.SENSOR_DELAY_GAME)
    }
    fun stop() { sensors.unregisterListener(this); started = false }

    private fun smooth(into: FloatArray, v: FloatArray, have: Boolean, k: Float) {
        for (i in 0..2) into[i] = if (have) into[i] + k * (v[i] - into[i]) else v[i]
    }

    override fun onSensorChanged(e: SensorEvent) {
        when (e.sensor.type) {
            Sensor.TYPE_ACCELEROMETER -> { smooth(gravity, e.values, haveG, 0.08f); haveG = true }
            Sensor.TYPE_MAGNETIC_FIELD -> { smooth(field, e.values, haveM, 0.10f); haveM = true }
            else -> return
        }
        if (!haveG || !haveM || !SensorManager.getRotationMatrix(m, null, gravity, field)) return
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
        // between both point the same way. (Plain azimuth flips and spins when the phone is upright.)
        val e1 = (r[1] - r[2]).toDouble(); val n1 = (r[4] - r[5]).toDouble()
        val len = Math.hypot(e1, n1); if (len < 1e-3) return
        if (!started) { east = e1 / len; north = n1 / len; started = true }
        else { val k = 0.15; east += k * (e1 / len - east); north += k * (n1 / len - north) }
        val deg = (Math.toDegrees(Math.atan2(east, north)) + 360) % 360
        val now = System.currentTimeMillis()
        var diff = abs(deg - sent); if (diff > 180) diff = 360 - diff
        // Only real turns (4° or more), at most 8 a second: the arrow holds still when you do.
        if ((diff < 4 || now - sentAt < 120) && rough == sentRough) return
        sent = deg; sentAt = now; sentRough = rough
        web.evaluateJavascript("window.phantomHeading && window.phantomHeading(${deg.toInt()}, $rough)", null)
    }

    /** The magnet sensor says how sure it is. Unsure means it needs a figure 8 to calibrate. */
    override fun onAccuracyChanged(s: Sensor?, accuracy: Int) {
        if (s?.type == Sensor.TYPE_MAGNETIC_FIELD) rough = accuracy <= SensorManager.SENSOR_STATUS_ACCURACY_LOW
    }
}

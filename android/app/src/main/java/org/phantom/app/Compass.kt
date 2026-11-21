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
    private val o = FloatArray(3)
    private var sent = -999f
    private var sentAt = 0L

    fun start() { rotation?.let { sensors.registerListener(this, it, SensorManager.SENSOR_DELAY_UI) } }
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
        SensorManager.getOrientation(r, o)
        val deg = ((Math.toDegrees(o[0].toDouble()) + 360) % 360).toFloat()
        val now = System.currentTimeMillis()
        var diff = abs(deg - sent); if (diff > 180) diff = 360 - diff
        if (diff < 2f || now - sentAt < 80) return   // smooth and light: only real turns, ~12 per second at most
        sent = deg; sentAt = now
        web.evaluateJavascript("window.phantomHeading && window.phantomHeading(${deg.toInt()})", null)
    }

    override fun onAccuracyChanged(s: Sensor?, accuracy: Int) {}
}

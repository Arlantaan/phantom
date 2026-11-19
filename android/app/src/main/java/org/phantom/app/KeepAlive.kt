package org.phantom.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Color
import android.os.Build
import android.os.IBinder

/**
 * Keeps PHANTOM running when its screen is not showing: a foreground service with a permanent
 * notification. Without it Android (Samsung especially) pauses or kills the app when you switch away
 * or the screen locks, and the Bluetooth beacon goes silent, so nobody can reach this phone.
 */
class KeepAlive : Service() {
    companion object {
        const val ID = 1

        fun start(ctx: Context) {
            val i = Intent(ctx, KeepAlive::class.java)
            try {
                if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i) else ctx.startService(i)
            } catch (_: Exception) { /* not allowed right now (e.g. permissions missing); the screen still works */ }
        }

        fun notification(ctx: Context, title: String, text: String): Notification {
            val b = if (Build.VERSION.SDK_INT >= 26) {
                ctx.getSystemService(NotificationManager::class.java).createNotificationChannel(
                    NotificationChannel("network", "PHANTOM network", NotificationManager.IMPORTANCE_LOW))
                Notification.Builder(ctx, "network")
            } else @Suppress("DEPRECATION") Notification.Builder(ctx).setPriority(Notification.PRIORITY_LOW)
            val open = PendingIntent.getActivity(ctx, 0, Intent(ctx, MainActivity::class.java),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            return b.setSmallIcon(R.drawable.ic_phantom).setOngoing(true).setShowWhen(false).setContentIntent(open)
                .setContentTitle(title).setContentText(text).setColor(Color.parseColor("#3fb950")).build()
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val n = notification(this, "PHANTOM is running", "Carrying messages for the network, even when this screen is closed.")
        try {
            if (Build.VERSION.SDK_INT >= 29) startForeground(ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE)
            else startForeground(ID, n)
        } catch (_: Exception) { stopSelf(); return START_NOT_STICKY }
        Node.get(this).start()          // the network lives here, not in the screen
        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null
}

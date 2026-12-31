package com.gta4recomp

import android.content.Context
import android.os.PowerManager
import android.os.Process
import android.os.SystemClock
import android.util.Log
import java.io.File

/** Private USB experiment. Only this process may stop itself if the host goes away. */
internal object LabMonitor {
    private var started = false

    @Synchronized fun arm(context: Context) {
        check(context.packageName == Fold8Ce.LAB_PACKAGE ||
              (context.packageName == Fold8Ce.PLAY_PACKAGE &&
               (context.applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0))
        if (started) return
        started = true
        val power = context.getSystemService(PowerManager::class.java)
        val stamp = File(context.filesDir, "lab3-uptime")
        Thread({
            Log.i("LabMonitor", "armed")
            while (true) {
                val reason = try {
                    // Host atomically replaces a sample of /proc/uptime on this device.
                    val boot = stamp.readText().trim().substringBefore('.').toLong()
                    val age = SystemClock.elapsedRealtime() / 1000 - boot
                    when {
                        age !in 0L..5L -> "host timeout"
                        power.currentThermalStatus >= PowerManager.THERMAL_STATUS_SEVERE -> "thermal"
                        else -> null
                    }
                } catch (_: Exception) { "no supervision" }
                if (reason != null) {
                    Log.e("LabMonitor", reason)
                    Process.killProcess(Process.myPid())
                    return@Thread
                }
                SystemClock.sleep(1000)
            }
        }, "LabMonitor").apply { isDaemon = true }.start()
    }
}

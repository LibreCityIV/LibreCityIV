package com.gta4recomp

internal fun playerWarning(battery: String?, saveUnconfirmed: Boolean, playing: Boolean): String? {
    if (!saveUnconfirmed) return battery
    // Keep the in-game alert clear of IV's top-left save notification.
    val message = if (playing) "Save not confirmed.\nTry another slot."
                  else "Last save not confirmed. Check your progress when you load."
    return if (battery == null) message else "$message\n$battery"
}

// UI thread only. Keep the warning visible until the charge recovers past 7%.
internal class FoldBattery {
    private var warningPct: Int? = null
    private var markedSession = 0L

    fun update(level: Int, scale: Int, plugged: Int) {
        if (scale <= 0 || level !in 0..scale || plugged < 0) {
            warningPct = null
            return
        }
        val pct = (level * 100L / scale).toInt()
        if (plugged != 0 || pct > 7) {
            warningPct = null
            markedSession = 0L
        } else if (pct <= 5 || warningPct != null) {
            warningPct = pct
        }
    }

    fun message(session: Long, mark: (Long, Int) -> Unit): String? {
        val pct = warningPct ?: return null
        if (session > 0 && session != markedSession && pct <= 5) {
            markedSession = session
            mark(session, pct)
        }
        return "Low battery ($pct%)." + if (session > 0) " Save in-game now." else ""
    }
}

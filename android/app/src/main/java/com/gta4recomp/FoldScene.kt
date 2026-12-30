package com.gta4recomp

import android.os.SystemClock
import android.util.Log
import java.io.File
import java.nio.file.Files
import java.nio.file.LinkOption

/** One offscreen diagnostic per supervised Lab launcher process. */
internal object FoldScene {
    private const val TAG = "FoldSceneCtl"
    private external fun run(smoke: Boolean): Int

    private var worker: Thread? = null
    private var closed = false
    val selected get() = worker != null

    fun prepare(activity: MainActivity) {
        check(activity.packageName == Fold8Ce.LAB_PACKAGE && !selected)
        val flag = File(activity.filesDir, "fold-scene").toPath()
        val end = SystemClock.elapsedRealtime() + 30000L
        worker = Thread({
            val result = try {
                check(!Files.exists(flag, LinkOption.NOFOLLOW_LINKS))
                Log.i(TAG, "ready")
                while (!Files.exists(flag, LinkOption.NOFOLLOW_LINKS) &&
                    SystemClock.elapsedRealtime() < end) SystemClock.sleep(100)
                check(SystemClock.elapsedRealtime() < end)
                check(Files.isRegularFile(flag, LinkOption.NOFOLLOW_LINKS))
                check(Files.size(flag) in 4L..5L)
                val mode = Files.readAllBytes(flag).toString(Charsets.US_ASCII)
                check(mode == "smoke" || mode == "high")
                System.loadLibrary("foldscene")
                Log.i(TAG, "begin $mode")
                run(mode == "smoke")
            } catch (_: Exception) {
                -1
            } catch (_: LinkageError) {
                -2
            }
            Log.i(TAG, "result $result")
        }, "FoldScene").also { it.start() }
    }

    /** F10 can acknowledge a completed scene only after the native call returned. */
    fun close() {
        val thread = worker ?: return
        if (!thread.isAlive && !closed) {
            closed = true
            Log.i(TAG, "closed")
        }
    }
}

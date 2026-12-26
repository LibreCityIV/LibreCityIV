package com.gta4recomp

// UI thread only. No Surface or delayed callback survives a lifecycle change.
internal class FoldFrameRate {
    private var baseline: Int? = null
    private var attempts = 0
    private var accepted = false

    fun reset(presents: Int? = null) {
        baseline = presents
        attempts = 0
        accepted = false
    }

    fun sample(presents: Int, displayHz: Float, request: () -> Boolean) {
        val before = baseline
        if (before == null || presents < before) {
            reset(presents)
            return
        }
        // A Present can still be in flight when the surface changes. Wait for
        // progress on the new window instead of relying on a startup timeout.
        if (presents - before < 2) return
        baseline = presents
        if (attempts >= 3) return
        // The first vote is needed even if Android still reports 60 at launch.
        // Retry only on failure or a lower observed rate, never every frame.
        if (accepted && !(displayHz > 0f && displayHz < 59f)) return
        attempts++
        accepted = request()
    }
}

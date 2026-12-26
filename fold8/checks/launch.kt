package com.gta4recomp

import java.io.File
import java.nio.file.Files

private fun reject(message: String, run: () -> Unit) {
    val error = runCatching { run() }.exceptionOrNull()
    check(error is IllegalStateException && error.message?.contains(message) == true) {
        "Expected rejection for $message, got $error"
    }
}

private fun checkFrameRate() {
    val rate = FoldFrameRate()
    var calls = 0
    fun tick(frames: Int, hz: Float, ok: Boolean = true) {
        rate.sample(frames, hz) { calls++; ok }
    }
    rate.reset(0)
    tick(0, 60f)
    tick(1, 60f)
    check(calls == 0)
    tick(2, 60f)
    tick(2, 30f)
    tick(30, 59.94f)
    tick(90, 0f)
    check(calls == 1)
    tick(150, 30f)
    tick(210, 60f)
    check(calls == 2)
    repeat(8) { tick(270 + it * 60, 24f) }
    check(calls == 3)
    rate.reset() // resume with the previous frame count
    tick(750, 30f)
    tick(751, 30f)
    check(calls == 3)
    tick(752, 60f, false)
    tick(812, 60f)
    check(calls == 5)
    rate.reset(812) // replacement surface
    tick(812, 60f)
    tick(816, 60f)
    check(calls == 6)
    tick(0, 60f)
    tick(5, 60f)
    check(calls == 7)
    println("PASS: delayed 60 Hz request, bounded retry, resume, replacement and relaunch")
}

fun main(args: Array<String>) {
    checkFrameRate()
    val root = File(args[0]).canonicalFile
    val game = Fold8Ce.gameDir(root)
    val exe = File(game, "GTAIV.exe")
    fun create(path: String) {
        val dst = File(game, path)
        dst.parentFile.mkdirs()
        check(dst.createNewFile())
    }
    fun has(episode: Int) = Fold8Ce.checkAssets(game, episode).startsWith("OK:")
    reject("unavailable") { Fold8Ce.gameDir(null) }
    Files.createSymbolicLink(game.toPath(), root.toPath())
    reject("Redirected") { Fold8Ce.gameDir(root) }
    check(game.delete() && game.mkdir())
    reject("Missing") { Fold8Ce.verifiedExe(root) }
    for (p in listOf("common/data/hud.dat", "common/data/fonts.dat", "common/text/american.gxt")) create(p)
    Files.createSymbolicLink(exe.toPath(), File(game, "common/data/hud.dat").toPath())
    reject("redirected") { Fold8Ce.verifiedExe(root) }
    check(exe.delete() && exe.createNewFile())
    reject("size") { Fold8Ce.verifiedExe(root) }
    exe.writeBytes(ByteArray(Fold8Ce.SIZE))
    reject("SHA-256") { Fold8Ce.verifiedExe(root) }
    println("PASS: missing storage, redirected folder, absent/link/short EXE and wrong same-size digest")

    check(!has(0))
    check(File(game, "pc").mkdir() && !has(0))
    check(File(game, "movies").mkdir() && has(0) && !has(1) && !has(2))
    for ((index, episode) in listOf("TLAD", "TBoGT").withIndex()) {
        for (suffix in listOf("content.dat", "setup2.xml", "common/text/american.gxt")) create("$episode/$suffix")
        check(!has(index + 1))
        check(File(game, "$episode/pc").mkdir() && has(index + 1) && has(0))
    }
    check(!has(3))
    println("PASS: IV alone, TLAD without TBoGT, both episodes and incomplete groups")

    if (args.size == 2) {
        val source = File(args[1])
        check(Fold8Ce.checkAssets(source, 0).startsWith("OK:"))
        val original = File(source, "GTAIV.exe")
        original.copyTo(exe, overwrite = true)
        val verified = Fold8Ce.verifiedExe(root)
        exe.writeBytes(byteArrayOf(1))
        check(original.readBytes().contentEquals(verified))
        reject("size") { Fold8Ce.verifiedExe(root) }
        println("PASS: CE 1.2.0.59 verified, detached bytes unchanged, next launch rechecks disk")
    }
}

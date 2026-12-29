// slots.py appends the Android picker and transfer methods before compilation.
@file:JvmName("MainActivity")
package com.gta4recomp

import java.io.*
import java.nio.file.Files

class Uri(val input: InputStream = ByteArrayInputStream(byteArrayOf()),
          val output: ByteArrayOutputStream = ByteArrayOutputStream())
object contentResolver {
    fun openInputStream(uri: Uri): InputStream? = uri.input
    fun openOutputStream(uri: Uri): OutputStream? = uri.output
}
private lateinit var profile: File
private fun getInternalSaveDir() = profile
private external fun fakeState(value: Int)
private external fun lastEpisode(value: Int)

class Intent(val action: String) {
    companion object {
        const val ACTION_CREATE_DOCUMENT = "create"
        const val CATEGORY_OPENABLE = "openable"
        const val EXTRA_TITLE = "title"
    }
    var type = ""
    var title: String? = null
    fun addCategory(key: String) { check(key == CATEGORY_OPENABLE) }
    fun putExtra(key: String, value: String) { check(key == EXTRA_TITLE); title = value }
}
private object statusText { var text = "" }
private var suggested: String? = null
private var pendingExport: FoldSlots.Export? = null
private fun <T> slotTask(message: String, work: () -> T, done: (T) -> Unit) {
    statusText.text = message
    done(work())
}
private fun startActivityForResult(intent: Intent, request: Int) {
    check(intent.action == Intent.ACTION_CREATE_DOCUMENT && request == REQ_EXPORT_SAVE)
    suggested = intent.title
}

fun main(args: Array<String>) {
    System.load(File(args.single(), "import-jni").canonicalPath)
    fun setup(name: String): File {
        profile = File(args.single(), name).canonicalFile
        check(profile.mkdir())
        File(profile, "SGTA400.bak").writeText("previous")
        return File(profile, "SGTA400").apply {
            writeText("original")
            check(setLastModified(1500000000000L))
        }
    }
    fun export(expected: ByteArray): Boolean {
        suggested = null
        launchExportSavePicker()
        val target = Uri()
        val status = exportSaveToUri(target, checkNotNull(pendingExport))
        val matches = target.output.toByteArray().contentEquals(expected)
        println("$status suggested=$suggested matches=$matches")
        return suggested == "SGTA400" && matches
    }
    val failures = mutableListOf<String>()
    val original = "original".toByteArray()
    fun reject(name: String, input: InputStream) {
        val slot = setup(name)
        val result = importSaveFromUri(Uri(input))
        println("$name: $result")
        val preserved = slot.readBytes().contentEquals(original) &&
                        File(profile, "SGTA400.bak").readText() == "previous"
        val clean = !File(profile, "SGTA400.import.tmp").exists()
        println("liveBytes=${slot.length()} preserved=$preserved clean=$clean")
        if (!preserved || !clean || result.startsWith("Imported ")) failures.add(name)
    }

    val normal = setup("control")
    val input = File(args.single(), "fixture").readBytes()
    check(importSaveFromUri(Uri(input.inputStream())).startsWith("Imported SGTA400"))
    check(normal.readBytes().contentEquals(input))
    check(File(profile, "SGTA400.bak").readText() == "original")
    check(export(input))

    reject("empty", byteArrayOf().inputStream())
    reject("truncated", input.copyOf(input.size - 1).inputStream())
    reject("trailing", (input + 1.toByte()).inputStream())
    reject("damaged", input.copyOf().apply { this[lastIndex] = 1 }.inputStream())
    reject("episode-format", File(args.single(), "episode").inputStream())
    reject("zeroRead", object : InputStream() {
        override fun read(): Int = error("unexpected single-byte read")
        override fun read(bytes: ByteArray, off: Int, len: Int) = 0
    })
    for (state in 1..2) {
        fakeState(state)
        reject("busy-$state", input.inputStream())
    }
    fakeState(0)
    val replacement = File(args.single(), "next").readBytes()
    for (episode in 0..2) {
        lastEpisode(episode)
        val damaged = setup("last-$episode")
        val good = File(profile, "SGTA400.bak")
        damaged.writeBytes(replacement.copyOf().apply { this[lastIndex] = 1 })
        good.writeBytes(input)
        repeat(2) {
            check(importSaveFromUri(Uri(replacement.inputStream())).startsWith("Imported SGTA400"))
            check(damaged.readBytes().contentEquals(replacement))
            check(good.readBytes().contentEquals(input)) { "Lost backup after episode $episode" }
        }
    }
    lastEpisode(0)
    val otherCampaign = setup("existing-episode")
    val episodeBytes = File(args.single(), "episode").readBytes()
    otherCampaign.writeBytes(episodeBytes)
    check(!importSaveFromUri(Uri(input.inputStream())).startsWith("Imported"))
    check(otherCampaign.readBytes().contentEquals(episodeBytes))
    check(File(profile, "SGTA400.bak").readText() == "previous")
    val previous = setup("retry")
    previous.writeBytes(input)
    repeat(2) {
        val short = input.copyOf(input.size - 1)
        check(!importSaveFromUri(Uri(short.inputStream())).startsWith("Imported"))
        check(!nativeImportSlot(profile.absolutePath, short).startsWith("Imported"))
        check(previous.readBytes().contentEquals(input))
        check(File(profile, "SGTA400.bak").readText() == "previous")
    }
    val maximum = File(args.single(), "limit").readBytes()
    reject("oversized", (maximum + 1.toByte()).inputStream())
    check(!nativeImportSlot(profile.absolutePath, maximum + 1.toByte()).startsWith("Imported"))
    val boundary = setup("limit-case")
    check(importSaveFromUri(Uri(maximum.inputStream())).startsWith("Imported"))
    check(boundary.readBytes().contentEquals(maximum))
    val linked = setup("link")
    check(linked.delete())
    val backup = File(profile, "SGTA400.bak")
    Files.createSymbolicLink(linked.toPath(), backup.toPath())
    check(!importSaveFromUri(Uri(input.inputStream())).startsWith("Imported"))
    check(Files.isSymbolicLink(linked.toPath()) && backup.readText() == "previous")
    val broken = object : InputStream() {
        var started = false
        override fun read(): Int = error("unexpected single-byte read")
        override fun read(bytes: ByteArray, off: Int, len: Int): Int {
            if (started) throw IOException("injected after three bytes")
            check(len >= 3)
            "abc".toByteArray().copyInto(bytes, off)
            started = true
            return 3
        }
    }
    reject("interrupted", broken)
    if (!export(original)) failures.add("export after interruption")
    // Leftovers from an earlier process must be ignored even after the
    // importer starts cleaning up its own failed writes.
    for (suffix in listOf("import.tmp", "bak.tmp", "bak", "tmp")) {
        setup(suffix)
        File(profile, "SGTA400.$suffix").apply {
            writeText("partial")
            check(setLastModified(1600000000000L))
        }
        if (!export(original)) failures.add("stale .$suffix")
    }
    val selected = setup("export")
    for (name in listOf("SGTA4_EMERGENCY_GUARD.sav", "SGTA4xx", "SGTA4000", "SGTA4", "SGTA400.old")) {
        File(profile, name).writeText("not a slot")
    }
    File(profile, "SGTA401").createNewFile()
    File(profile, "SGTA402").mkdir()
    Files.createSymbolicLink(File(profile, "SGTA403").toPath(), selected.toPath())
    RandomAccessFile(File(profile, "SGTA404"), "rw").use { it.setLength(FoldSlots.LIMIT + 1L) }
    check(export(original))
    val ticket = checkNotNull(pendingExport)
    File(profile, "SGTA411").writeText("newer")
    selected.writeText("modified")
    check(selected.setLastModified(ticket.modified))
    check(selected.length() == ticket.size.toLong())
    val out = Uri()
    check(exportSaveToUri(out, ticket).startsWith("Exported SGTA400 "))
    check(out.output.toByteArray().contentEquals(original))
    check(FoldSlots.latest(profile)?.name == "SGTA411")
    check(selected.delete())
    Files.createSymbolicLink(selected.toPath(), File(profile, "SGTA411").toPath())
    var opened = false
    check(runCatching { FoldSlots.export(profile, ticket) { opened = true; out.output } }.isFailure)
    check(!opened)
    if (failures.isNotEmpty()) {
        println("FAIL: ${failures.joinToString()}")
        kotlin.system.exitProcess(1)
    }
}

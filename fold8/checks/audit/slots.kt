// slots.py appends the Android picker and transfer methods before compilation.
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
private fun startActivityForResult(intent: Intent, request: Int) {
    check(intent.action == Intent.ACTION_CREATE_DOCUMENT && request == REQ_EXPORT_SAVE)
    suggested = intent.title
}

fun main(args: Array<String>) {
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
    println(importSaveFromUri(Uri(input.inputStream())))
    check(normal.readBytes().contentEquals(input))
    check(File(profile, "SGTA400.bak").readText() == "original")
    check(export(input))

    reject("empty", byteArrayOf().inputStream())
    reject("truncated", input.copyOf(input.size - 1).inputStream())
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

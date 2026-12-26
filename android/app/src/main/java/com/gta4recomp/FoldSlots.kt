package com.gta4recomp

import java.io.DataInputStream
import java.io.File
import java.io.InputStream
import java.io.OutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS

internal object FoldSlots {
    const val LIMIT = 16 * 1024 * 1024
    private val name = Regex("SGTA4[0-9]{2}", RegexOption.IGNORE_CASE)

    data class Export(val name: String, val size: Long, val modified: Long)

    // Read exactly the declared length and look for trailing data. The
    // native classifier checks the whole structure before touching the slot.
    fun readCandidate(input: InputStream): ByteArray {
        fun fill(dst: ByteArray, start: Int) {
            var pos = start
            while (pos < dst.size) {
                val count = input.read(dst, pos, dst.size - pos)
                check(count in 1..(dst.size - pos)) { "Incomplete slot" }
                pos += count
            }
        }
        val header = ByteArray(16)
        fill(header, 0)
        val size = ByteBuffer.wrap(header).order(ByteOrder.LITTLE_ENDIAN).getInt(4)
        check(size in 0x110..LIMIT) { "Invalid slot size or file larger than 16 MiB" }
        val bytes = header.copyOf(size)
        fill(bytes, header.size)
        check(input.read() == -1) { "Unexpected data after slot" }
        return bytes
    }

    private fun describe(file: File): Export? {
        if (!name.matches(file.name) || !Files.isRegularFile(file.toPath(), NOFOLLOW_LINKS)) return null
        val size = file.length()
        if (size !in 1L..LIMIT.toLong()) return null
        return Export(file.name, size, file.lastModified())
    }

    fun latest(dir: File): Export? {
        if (dir.canonicalFile != dir.absoluteFile) return null
        return dir.listFiles()?.mapNotNull(::describe)
            ?.maxWithOrNull(compareBy<Export> { it.modified }.thenBy { it.name })
    }

    // Keep the picker's selection even if a different slot becomes newer.
    // Do not open the output provider before the complete input is available.
    fun export(dir: File, selected: Export, open: () -> OutputStream?) {
        check(dir.canonicalFile == dir.absoluteFile && name.matches(selected.name)) { "Invalid profile or slot" }
        val src = File(dir, selected.name)
        check(describe(src) == selected) { "Slot changed. Select it again." }
        val bytes = ByteArray(selected.size.toInt())
        DataInputStream(Files.newInputStream(src.toPath(), NOFOLLOW_LINKS)).use {
            it.readFully(bytes)
            check(it.read() == -1) { "Slot grew during export" }
        }
        check(describe(src) == selected) { "Slot changed during export" }
        checkNotNull(open()) { "Cannot open destination" }.use {
            it.write(bytes)
            it.flush()
        }
    }
}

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

    class Export(val name: String, val modified: Long, internal val bytes: ByteArray) {
        val size get() = bytes.size
    }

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

    private fun eligible(file: File) = name.matches(file.name) &&
        Files.isRegularFile(file.toPath(), NOFOLLOW_LINKS) && file.length() in 1L..LIMIT.toLong()

    // Take one bounded snapshot before showing the picker. A replacement can
    // have exactly the same name, length and modification time as the original.
    fun latest(dir: File): Export? {
        if (dir.canonicalFile != dir.absoluteFile) return null
        val src = dir.listFiles()?.filter(::eligible)
            ?.maxWithOrNull(compareBy<File> { it.lastModified() }.thenBy { it.name }) ?: return null
        val modified = src.lastModified()
        val size = src.length()
        check(size in 1L..LIMIT.toLong()) { "Invalid slot size" }
        val bytes = ByteArray(size.toInt())
        DataInputStream(Files.newInputStream(src.toPath(), NOFOLLOW_LINKS)).use {
            it.readFully(bytes)
            check(it.read() == -1) { "Slot grew during export" }
        }
        check(src.lastModified() == modified) { "Slot changed during export" }
        return Export(src.name, modified, bytes)
    }

    fun export(dir: File, selected: Export, open: () -> OutputStream?) {
        val src = File(dir, selected.name)
        check(dir.canonicalFile == dir.absoluteFile && name.matches(selected.name) &&
              eligible(src) && src.length() == selected.size.toLong() && src.lastModified() == selected.modified) {
            "Slot changed. Select it again."
        }
        checkNotNull(open()) { "Cannot open destination" }.use {
            it.write(selected.bytes)
            it.flush()
        }
    }
}

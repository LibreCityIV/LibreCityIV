package com.gta4recomp

import java.io.DataInputStream
import java.io.File
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.StandardCopyOption.ATOMIC_MOVE
import java.security.MessageDigest
import java.util.zip.ZipEntry
import java.util.zip.ZipFile

/** Private Builder data only. The native loader rechecks every digest before use. */
internal object BuilderMods {
    private const val PREFIX = "assets/librecity/"
    private const val INDEX = PREFIX + "index.tsv"
    private const val MARKER = "fold-modpack"
    private const val LIST = "modpack/index.tsv"
    private val row = Regex("""(img|file)\t([1-9][0-9]{0,9})\t([a-f0-9]{64})\t(update/[A-Za-z0-9 ._+()/-]{1,240})""")
    private val types = setOf("img", "dat", "ide", "ipl", "wpl", "xml", "gxt", "wtd", "wpfl",
        "rpf", "wdr", "wdd", "wft", "wbd", "wbn", "wbu", "wbs", "wad", "dat12", "dat15", "dat16")

    private data class Asset(val path: String, val size: Long, val hash: String)

    private fun parse(bytes: ByteArray): List<Asset> {
        val lines = bytes.toString(Charsets.UTF_8).split('\n', limit = 4099)
        require(lines.size in 3..4098 && lines.last().isEmpty() && lines.first() == "fold8-mod-1\tdata")
        val names = mutableSetOf<String>()
        var total = 0L
        var files = false
        return lines.subList(1, lines.lastIndex).map { line ->
            val (kind, count, hash, path) = requireNotNull(row.matchEntire(line)) { "Invalid mod index" }.destructured
            val key = path.lowercase()
            require(names.add(key) && key.split('/').none {
                it.isEmpty() || it.endsWith('.') || it.endsWith(' ') || it == "shaders"
            }) { "Unsafe mod path" }
            if (kind == "img") {
                require(!files && key.endsWith(".img") && path.length <= 126)
            } else {
                files = true
                require(key.substringAfterLast('.') in types && !key.endsWith("/frontend_menus.xml"))
            }
            val size = count.toLong()
            total += size
            require(size <= 1_600_000_000L && total <= 3_900_000_000L) { "Mod size limit exceeded" }
            Asset(path, size, hash)
        }
    }

    private fun ByteArray.hex() = joinToString("") { "%02x".format(it) }

    private fun regular(file: File, size: Long): Boolean =
        file.canonicalFile == file && Files.isRegularFile(file.toPath(), NOFOLLOW_LINKS) && file.length() == size

    private fun remove(file: File) {
        if (Files.isDirectory(file.toPath(), NOFOLLOW_LINKS)) {
            checkNotNull(file.listFiles()).forEach { remove(it) }
        }
        Files.deleteIfExists(file.toPath())
    }

    private fun move(from: File, to: File) {
        Files.move(from.toPath(), to.toPath(), ATOMIC_MOVE)
    }

    private fun extract(zip: ZipFile, root: File, assets: List<Asset>) {
        val buffer = ByteArray(256 * 1024)
        val digest = MessageDigest.getInstance("SHA-256")
        for (asset in assets) {
            val entry = checkNotNull(zip.getEntry(PREFIX + asset.hash)) { "Missing mod data" }
            check(entry.method == ZipEntry.STORED && entry.size == asset.size && entry.compressedSize == asset.size)
            val file = File(root, asset.path)
            Files.createDirectories(file.parentFile!!.toPath())
            check(file.canonicalFile == file && file.createNewFile())
            zip.getInputStream(entry).use { input ->
                file.outputStream().use { output ->
                    var left = asset.size
                    while (left > 0) {
                        val n = input.read(buffer, 0, minOf(buffer.size.toLong(), left).toInt())
                        check(n > 0) { "Incomplete mod data" }
                        digest.update(buffer, 0, n)
                        output.write(buffer, 0, n)
                        left -= n
                    }
                    check(input.read() == -1 && digest.digest().hex() == asset.hash) { "Corrupt mod data" }
                    output.fd.sync()
                }
            }
        }
    }

    @Synchronized
    fun install(apk: File, filesDir: File) {
        val root = File(filesDir.canonicalFile, "builder-mods")
        val current = File(root, "current")
        val stage = File(root, "stage")
        val previous = File(root, "previous")
        for (dir in listOf(root, current, previous, stage)) {
            check(!Files.isSymbolicLink(dir.toPath()) && (!dir.exists() || dir.isDirectory)) {
                "Redirected mod directory"
            }
        }
        if (!current.exists() && previous.exists()) move(previous, current)
        remove(stage)
        remove(previous)
        ZipFile(apk).use { zip ->
            val entry = zip.getEntry(INDEX)
            if (entry == null) {
                if (current.exists()) {
                    move(current, stage)
                    remove(stage)
                }
                return
            }
            require(entry.size in 1L..2_097_152L)
            val index = ByteArray(entry.size.toInt())
            DataInputStream(zip.getInputStream(entry)).use {
                it.readFully(index)
                require(it.read() == -1)
            }
            val assets = parse(index)
            val marker = MessageDigest.getInstance("SHA-256").digest(index).hex().toByteArray()
            fun matches(name: String, data: ByteArray): Boolean {
                val file = File(current, name)
                return regular(file, data.size.toLong()) && file.readBytes().contentEquals(data)
            }
            if (matches(MARKER, marker) && matches(LIST, index) &&
                assets.all { regular(File(current, "modpack/" + it.path), it.size) }) return

            check(filesDir.usableSpace >= assets.sumOf { it.size } + index.size) { "Not enough space for mods" }
            check(stage.mkdirs())
            try {
                extract(zip, File(stage, "modpack"), assets)
                File(stage, LIST).writeBytes(index)
                File(stage, MARKER).writeBytes(marker)
                // Interrupted between renames? Restore previous before examining the next APK.
                if (current.exists()) move(current, previous)
                try {
                    move(stage, current)
                } catch (e: Exception) {
                    if (previous.exists()) move(previous, current)
                    throw e
                }
                remove(previous)
            } finally {
                remove(stage)
            }
        }
    }
}

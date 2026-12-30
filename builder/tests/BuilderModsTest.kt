package com.gta4recomp

import java.io.File
import java.nio.file.Files
import java.security.MessageDigest
import java.util.zip.CRC32
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/** Compile with BuilderMods.kt using Kotlin/JVM. Only synthetic, local ZIPs. */
private fun sha(bytes: ByteArray) = MessageDigest.getInstance("SHA-256")
    .digest(bytes).joinToString("") { "%02x".format(it) }

private fun make(apk: File, index: String?, objects: Map<String, ByteArray>, stored: Boolean = true) {
    ZipOutputStream(apk.outputStream()).use { zip ->
        fun put(name: String, data: ByteArray) {
            val entry = ZipEntry("assets/librecity/$name")
            if (stored) {
                entry.method = ZipEntry.STORED
                entry.size = data.size.toLong()
                entry.crc = CRC32().also { it.update(data) }.value
            }
            zip.putNextEntry(entry)
            zip.write(data)
            zip.closeEntry()
        }
        if (index != null) put("index.tsv", index.toByteArray())
        for ((hash, bytes) in objects) put(hash, bytes)
    }
}

fun main() {
    val tmp = Files.createTempDirectory("builder-mods-").toFile()
    try {
        val apk = File(tmp, "app.apk")
        val dir = File(tmp, "internal").also { check(it.mkdir()) }
        val root = File(dir, "builder-mods")
        val current = File(root, "current")
        val previous = File(root, "previous")
        val marker = File(current, "fold-modpack")
        val list = File(current, "modpack/index.tsv")
        val image = "update/Various Fixes/IV/IVWPL.img"
        val path = "update/pc/data/maps/entry.ide"
        val target = File(current, "modpack/$path")
        val payload = "entry".toByteArray()
        val hash = sha(payload)
        val objects = mapOf(hash to payload)
        val header = "fold8-mod-1\tdata\n"
        val row = "file\t5\t$hash\t$path\n"
        val index = header + "img\t5\t$hash\t$image\n" + row
        fun install() = BuilderMods.install(apk, dir)
        fun intact() {
            check(target.readBytes().contentEquals(payload))
            check(File(current, "modpack/$image").readBytes().contentEquals(payload))
            check(marker.readText() == sha(index.toByteArray()) && list.readText() == index)
            check(!previous.exists() && !File(root, "stage").exists())
        }
        make(apk, null, emptyMap())
        install()
        check(!current.exists())
        make(apk, index, objects)
        install()
        intact()
        check(target.setLastModified(100000L))
        install()
        check(target.lastModified() == 100000L)
        marker.writeText("broken")
        install()
        intact()
        list.writeText(index.replace("file", "File"))
        install()
        intact()
        target.writeText("truncated")
        install()
        intact()

        // Recover either side of the swap and discard incomplete staging.
        check(current.renameTo(previous))
        check(File(root, "stage").mkdir())
        install()
        intact()
        check(previous.mkdir())
        install()
        intact()
        val outside = File(tmp, "untouched").also { it.writeText("hello") }
        check(target.delete())
        Files.createSymbolicLink(target.toPath(), outside.toPath())
        install()
        intact()
        check(outside.readText() == "hello" && !Files.isSymbolicLink(target.toPath()))

        fun reject(bad: String, data: Map<String, ByteArray> = objects, stored: Boolean = true) {
            make(apk, bad, data, stored)
            check(runCatching { install() }.isFailure)
            intact()
        }
        for (invalid in listOf("update/../outside.ide", "update//x.ide", "update/x\\y.ide",
                               "update/x.dll", "update/shaders/x.dat", "/tmp/file.ide", "plugins/x.ide")) {
            reject(header + row.replace(path, invalid))
        }
        reject(header + row + row.replace("entry", "ENTRY"))
        reject(header + row.trimEnd())
        reject(header + row.replace("\t5\t", "\t1600000001\t"))
        reject(header + (1..3).joinToString("") {
            row.replace("\t5\t", "\t1500000000\t").replace("entry", "entry$it")
        })
        reject(header + row, emptyMap())
        reject(header + row, mapOf(hash to "wrong".toByteArray()))
        reject(header + row, stored = false)
        make(apk, header + row, objects)
        install()
        check(target.isFile && !File(current, "modpack/$image").exists())
        make(apk, null, emptyMap())
        install()
        check(!current.exists() && outside.readText() == "hello")
        println("BuilderMods OK")
    } finally {
        tmp.deleteRecursively()
    }
}

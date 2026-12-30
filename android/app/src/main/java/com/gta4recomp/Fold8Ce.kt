package com.gta4recomp

import java.io.DataInputStream
import java.io.File
import java.security.MessageDigest

/** Stage 1's CE fingerprint, checked on every launch before handing the same bytes to JNI. */
internal object Fold8Ce {
    const val PACKAGE = "com.gta4recomp.fold8"
    const val BUILDER_PACKAGE = "org.librecityiv.android"
    const val LAB_PACKAGE = "$PACKAGE.lab"
    const val MOTION_PACKAGE = "$PACKAGE.motion"
    const val TAG = "GTA4Fold8"
    const val PROFILE = "gta4_docs/Rockstar Games/GTA IV/Profiles/F0000001"
    const val SIZE = 17_425_752
    const val SHA256 = "9432ec0c4cf02234f027f4a216ae2d640237ae1d6fb3ee6180d423d7a5574c7e"

    fun gameDir(externalFiles: File?): File {
        val root = checkNotNull(externalFiles) { "App storage unavailable" }.canonicalFile
        val dir = File(root, "game")
        check(dir.canonicalFile == dir) { "Redirected game directory" }
        return dir
    }

    fun checkAssets(game: File, episode: Int): String {
        val required = mutableListOf("GTAIV.exe", "common/text/american.gxt",
            "common/data/hud.dat", "common/data/fonts.dat")
        val dirs = mutableListOf("pc", "movies")
        val extra = when (episode) {
            0 -> null
            1 -> "TLAD"
            2 -> "TBoGT"
            else -> return "ERROR: Unknown episode"
        }
        if (extra != null) {
            required += listOf("$extra/common/text/american.gxt", "$extra/setup2.xml", "$extra/content.dat")
            dirs += "$extra/pc"
        }
        val missing = required.filterNot { File(game, it).isFile } + dirs.filterNot { File(game, it).isDirectory }
        if (missing.isNotEmpty()) return "MISSING: " + missing.joinToString()
        return "OK: ${extra ?: "IV"} paths present. SHA-256 checked at launch."
    }

    // A non-debug installation cannot receive files in its private directory via run-as.
    // Accept just the original offline runtime, never an entire profile or an arbitrary DLL.
    private const val SUPPORT_SHA = "b0d37c9cc7b5d47d0d7122c201060422b5b265bd30339f9d56b3e430b5f28372"
    private const val SUPPORT_SIZE = 1_586_152

    private fun originalSupport(dir: File): Pair<String, ByteArray>? {
        check(dir.canonicalFile == dir) { "Redirected support directory" }
        val candidates = dir.listFiles() ?: return null
        for (file in candidates) {
            if (!file.name.matches(Regex("[A-Za-z0-9_ .-]{1,120}[.][dD][lL][lL]")) ||
                file.canonicalFile != file || !file.isFile || file.length() != SUPPORT_SIZE.toLong()) continue
            val bytes = ByteArray(SUPPORT_SIZE)
            DataInputStream(file.inputStream()).use {
                it.readFully(bytes)
                check(it.read() == -1) { "Support file changed during import" }
            }
            val hash = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
            if (hash == SUPPORT_SHA) return Pair(file.name, bytes)
        }
        return null
    }

    fun prepareSupport(externalFiles: File?, internalFiles: File) {
        val dest = File(internalFiles.canonicalFile, "gta4_docs/Rockstar Games/Social Club")
        if (originalSupport(dest) != null) return
        val source = File(checkNotNull(externalFiles) { "App storage unavailable" }.canonicalFile, "support")
        val (name, bytes) = checkNotNull(originalSupport(source)) {
            "Copy the original Social Club DLL to $source and retry."
        }
        check(dest.mkdirs() || dest.isDirectory) { "Cannot create support directory" }
        check(dest.canonicalFile == dest) { "Redirected support directory" }
        val target = File(dest, name)
        check(!target.exists() && target.canonicalFile == target) { "Conflicting support file" }
        val tmp = File.createTempFile("runtime-", ".tmp", dest)
        try {
            tmp.outputStream().use { it.write(bytes); it.fd.sync() }
            java.nio.file.Files.move(tmp.toPath(), target.toPath())
        } finally {
            tmp.delete()
        }
    }

    fun verifiedExe(externalFiles: File?): ByteArray {
        val exe = File(gameDir(externalFiles), "GTAIV.exe")
        check(exe.canonicalFile == exe && exe.isFile) { "Missing or redirected GTAIV.exe" }
        check(exe.length() == SIZE.toLong()) { "Unexpected GTAIV.exe size" }
        val bytes = ByteArray(SIZE)
        DataInputStream(exe.inputStream()).use {
            it.readFully(bytes)
            check(it.read() == -1) { "GTAIV.exe changed during read" }
        }
        val hash = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        check(hash == SHA256) { "GTAIV.exe SHA-256 mismatch (expected CE 1.2.0.59)" }
        return bytes
    }
}

package com.gta4recomp

import java.io.DataInputStream
import java.io.File
import java.security.MessageDigest

/** Stage 1's CE fingerprint, checked on every launch before handing the same bytes to JNI. */
internal object Fold8Ce {
    const val PACKAGE = "com.gta4recomp.fold8"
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

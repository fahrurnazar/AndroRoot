package com.androroot.waextract

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import java.io.ByteArrayInputStream
import java.io.InputStream
import java.util.zip.ZipInputStream

/**
 * Mengubah Intent share dari WhatsApp (atau file yang dipilih manual) menjadi
 * bahan siap-proses: teks chat + sumber media + tebakan nama group.
 */
object ShareIntake {

    data class Intake(
        val chatText: String,
        val media: Extractor.MediaSource,
        val group: String
    )

    private val EMPTY_MEDIA = object : Extractor.MediaSource {
        override fun has(name: String) = false
        override fun open(name: String): InputStream? = null
    }

    private class UriMediaSource(
        private val ctx: Context,
        private val map: Map<String, Uri>
    ) : Extractor.MediaSource {
        override fun has(name: String) = map.containsKey(name.lowercase())
        override fun open(name: String): InputStream? =
            map[name.lowercase()]?.let { ctx.contentResolver.openInputStream(it) }
    }

    private class ZipMediaSource(
        private val map: Map<String, ByteArray>
    ) : Extractor.MediaSource {
        override fun has(name: String) = map.containsKey(name.lowercase())
        override fun open(name: String): InputStream? =
            map[name.lowercase()]?.let { ByteArrayInputStream(it) }
    }

    @Suppress("DEPRECATION")
    fun fromIntent(ctx: Context, intent: Intent): Intake? {
        val uris = ArrayList<Uri>()
        when (intent.action) {
            Intent.ACTION_SEND -> {
                (intent.getParcelableExtra<Uri>(Intent.EXTRA_STREAM))?.let { uris.add(it) }
            }
            Intent.ACTION_SEND_MULTIPLE -> {
                intent.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM)?.let { uris.addAll(it) }
            }
        }

        // Fallback: teks chat langsung di EXTRA_TEXT (tanpa media)
        if (uris.isEmpty()) {
            val txt = intent.getStringExtra(Intent.EXTRA_TEXT)
            if (!txt.isNullOrBlank()) {
                return Intake(txt, EMPTY_MEDIA, "WhatsAppChat")
            }
            return null
        }
        return fromUris(ctx, uris)
    }

    fun fromUris(ctx: Context, uris: List<Uri>): Intake? {
        // Satu file zip -> ekstrak ke memori
        if (uris.size == 1) {
            val name = displayName(ctx, uris[0]) ?: ""
            if (name.lowercase().endsWith(".zip")) {
                return fromZip(ctx, uris[0], name)
            }
        }

        // Kumpulan file: cari txt terbaik + petakan media
        val named = uris.mapNotNull { u -> displayName(ctx, u)?.let { it to u } }
        if (named.isEmpty()) return null

        val txtEntry = named
            .filter { it.first.lowercase().endsWith(".txt") }
            .maxByOrNull { scoreTxt(it.first) }
            ?: return null

        val chatText = readText(ctx, txtEntry.second) ?: return null
        val mediaMap = HashMap<String, Uri>()
        for ((n, u) in named) {
            if (u == txtEntry.second) continue
            mediaMap[n.lowercase()] = u
        }
        return Intake(chatText, UriMediaSource(ctx, mediaMap), guessGroup(txtEntry.first))
    }

    private fun fromZip(ctx: Context, uri: Uri, zipName: String): Intake? {
        val entries = HashMap<String, ByteArray>()
        var chatText: String? = null
        var chatEntryName: String? = null
        ctx.contentResolver.openInputStream(uri)?.use { raw ->
            ZipInputStream(raw).use { zis ->
                var e = zis.nextEntry
                while (e != null) {
                    if (!e.isDirectory) {
                        val base = e.name.substringAfterLast('/')
                        val bytes = zis.readBytes()
                        if (base.lowercase().endsWith(".txt") &&
                            (chatEntryName == null || scoreTxt(base) > scoreTxt(chatEntryName!!))
                        ) {
                            chatText = String(bytes, Charsets.UTF_8)
                            chatEntryName = base
                        } else {
                            entries[base.lowercase()] = bytes
                        }
                    }
                    zis.closeEntry()
                    e = zis.nextEntry
                }
            }
        }
        val text = chatText ?: return null
        val group = guessGroup(chatEntryName ?: zipName)
        return Intake(text, ZipMediaSource(entries), group)
    }

    private fun scoreTxt(name: String): Int {
        val n = name.lowercase()
        var s = 0
        if (n == "_chat.txt") s += 100
        if (n.startsWith("whatsapp chat")) s += 80
        s += n.length.coerceAtMost(50)
        return s
    }

    fun guessGroup(fileName: String): String {
        val patterns = listOf(
            Regex("""WhatsApp Chat with (.+)\.txt""", RegexOption.IGNORE_CASE),
            Regex("""WhatsApp Chat - (.+)\.txt""", RegexOption.IGNORE_CASE),
            Regex("""Chat WhatsApp dengan (.+)\.txt""", RegexOption.IGNORE_CASE),
            Regex("""WhatsApp Chat with (.+)\.zip""", RegexOption.IGNORE_CASE)
        )
        for (p in patterns) p.find(fileName)?.let { return it.groupValues[1].trim() }
        return fileName.substringBeforeLast('.').ifBlank { "WhatsAppChat" }
    }

    private fun displayName(ctx: Context, uri: Uri): String? {
        try {
            ctx.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                ?.use { c -> if (c.moveToFirst()) return c.getString(0) }
        } catch (_: Exception) {}
        return uri.lastPathSegment?.substringAfterLast('/')
    }

    private fun readText(ctx: Context, uri: Uri): String? = try {
        ctx.contentResolver.openInputStream(uri)?.use { it.readBytes().toString(Charsets.UTF_8) }
    } catch (e: Exception) { null }
}

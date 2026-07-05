package com.androroot.waextract

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Environment
import android.provider.MediaStore
import java.io.OutputStream

/**
 * Menulis hasil ekstraksi ke penyimpanan bersama lewat MediaStore:
 *   Download/WhatsAppExtractor/<folder>/[sub/]<file>
 * Tidak butuh izin runtime pada Android 10+ (API 29+).
 */
class Storage(private val context: Context, private val baseFolder: String) {

    private val root = "${Environment.DIRECTORY_DOWNLOADS}/WhatsAppExtractor/$baseFolder"

    /** Tulis konten teks (mis. chat.txt). Mengembalikan Uri atau null. */
    fun writeText(fileName: String, text: String): Uri? =
        writeStream(null, fileName, "text/plain") { it.write(text.toByteArray(Charsets.UTF_8)) }

    /**
     * Salin sebuah file media dari [source] ke sub-folder yang sesuai.
     * @return true bila berhasil.
     */
    fun copyMedia(sub: String, fileName: String, source: () -> java.io.InputStream?): Boolean {
        val ins = source() ?: return false
        return try {
            val uri = writeStream(sub, fileName, MediaUtil.mimeFor(fileName)) { out ->
                ins.copyTo(out, 64 * 1024)
            }
            uri != null
        } finally {
            try { ins.close() } catch (_: Exception) {}
        }
    }

    private fun writeStream(
        sub: String?,
        fileName: String,
        mime: String,
        writer: (OutputStream) -> Unit
    ): Uri? {
        val relPath = if (sub == null) root else "$root/$sub"
        val values = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, fileName)
            put(MediaStore.Downloads.MIME_TYPE, mime)
            put(MediaStore.Downloads.RELATIVE_PATH, relPath)
            put(MediaStore.Downloads.IS_PENDING, 1)
        }
        val resolver = context.contentResolver
        val collection = MediaStore.Downloads.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
        val uri = resolver.insert(collection, values) ?: return null
        try {
            resolver.openOutputStream(uri)?.use { writer(it) } ?: run {
                resolver.delete(uri, null, null)
                return null
            }
        } catch (e: Exception) {
            resolver.delete(uri, null, null)
            return null
        }
        values.clear()
        values.put(MediaStore.Downloads.IS_PENDING, 0)
        resolver.update(uri, values, null, null)
        return uri
    }

    fun displayPath(): String = "Download/WhatsAppExtractor/$baseFolder"
}

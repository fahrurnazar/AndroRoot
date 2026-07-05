package com.androroot.waextract

object MediaUtil {
    private val IMAGE = setOf("jpg", "jpeg", "png", "gif", "webp", "bmp", "heic", "heif")
    private val DOC = setOf("pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
        "txt", "csv", "rtf", "odt", "ods", "odp", "vcf", "zip")
    private val AUDIO = setOf("opus", "mp3", "m4a", "aac", "ogg", "wav", "amr")
    private val VIDEO = setOf("mp4", "3gp", "mov", "mkv", "avi", "webm")

    /** images | documents | audio | video | other */
    fun subfolder(fileName: String): String {
        val ext = fileName.substringAfterLast('.', "").lowercase()
        return when (ext) {
            in IMAGE -> "images"
            in DOC -> "documents"
            in AUDIO -> "audio"
            in VIDEO -> "video"
            else -> "other"
        }
    }

    fun sanitizeFolder(name: String): String {
        val cleaned = name.replace(Regex("""[<>:"/\\|?*\x00-\x1f]"""), "_").trim().trim('.')
        return cleaned.ifEmpty { "WhatsAppChat" }
    }

    fun mimeFor(fileName: String): String {
        val ext = fileName.substringAfterLast('.', "").lowercase()
        return when (ext) {
            "jpg", "jpeg" -> "image/jpeg"
            "png" -> "image/png"
            "gif" -> "image/gif"
            "webp" -> "image/webp"
            "pdf" -> "application/pdf"
            "mp4" -> "video/mp4"
            "opus", "ogg" -> "audio/ogg"
            "mp3" -> "audio/mpeg"
            "txt" -> "text/plain"
            else -> "application/octet-stream"
        }
    }
}

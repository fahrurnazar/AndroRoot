package com.androroot.waextract

import android.content.Context
import java.io.InputStream
import java.time.LocalDate
import java.time.format.DateTimeFormatter

object Extractor {

    private val TS = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm")

    data class Result(
        val group: String,
        val displayPath: String,
        val totalMessages: Int,
        val totalInRange: Int,
        val counts: Map<String, Int>,
        val missingMedia: Int,
        val omittedMedia: Int
    )

    /** Sumber byte media hasil share (nama file -> InputStream). */
    interface MediaSource {
        fun has(name: String): Boolean
        fun open(name: String): InputStream?
    }

    fun run(
        context: Context,
        chatText: String,
        media: MediaSource,
        start: LocalDate,
        end: LocalDate,
        groupName: String,
        mediaTypes: Set<String>,
        progress: (String) -> Unit
    ): Result {
        val mode = ChatParser.detectMode(chatText)
        progress("Mem-parse chat (format ${mode.uppercase()}) ...")
        val messages = ChatParser.parse(chatText, mode)
        val parsedOk = messages.filter { it.dt != null }
        val inRange = parsedOk.filter {
            val d = it.dt!!.toLocalDate()
            !d.isBefore(start) && !d.isAfter(end)
        }
        progress("Pesan dalam periode: ${inRange.size}")

        val folder = "${MediaUtil.sanitizeFolder(groupName)}_" +
            "${start.format(DateTimeFormatter.BASIC_ISO_DATE)}-${end.format(DateTimeFormatter.BASIC_ISO_DATE)}"
        val storage = Storage(context, folder)

        val counts = linkedMapOf(
            "images" to 0, "documents" to 0, "audio" to 0, "video" to 0, "other" to 0
        )
        var missing = 0
        var omitted = 0

        val sb = StringBuilder()
        sb.append("# Ekstrak WhatsApp: ").append(groupName).append('\n')
        sb.append("# Periode: ").append(start).append(" s/d ").append(end).append('\n')
        sb.append("# Jumlah pesan: ").append(inRange.size).append('\n')
        sb.append("#").append("-".repeat(60)).append("\n\n")

        for (m in inRange) {
            val ts = m.dt!!.format(TS)
            val who = m.sender ?: "(sistem)"
            if (m.media != null) {
                sb.append("[").append(ts).append("] ").append(who)
                    .append(": <media: ").append(m.media).append(">\n")
                val sub = MediaUtil.subfolder(m.media)
                if (sub !in mediaTypes) continue
                if (media.has(m.media)) {
                    val ok = storage.copyMedia(sub, m.media) { media.open(m.media) }
                    if (ok) counts[sub] = (counts[sub] ?: 0) + 1 else missing++
                } else {
                    missing++
                }
            } else {
                val body = m.body.replace("\n", "\n    ")
                sb.append("[").append(ts).append("] ").append(who).append(": ").append(body).append('\n')
                val t = m.body.trim()
                if (t == "<Media omitted>" || t.endsWith("omitted>", ignoreCase = true)) omitted++
            }
        }

        progress("Menulis chat.txt ...")
        storage.writeText("chat.txt", sb.toString())

        return Result(
            group = groupName,
            displayPath = storage.displayPath(),
            totalMessages = messages.size,
            totalInRange = inRange.size,
            counts = counts,
            missingMedia = missing,
            omittedMedia = omitted
        )
    }
}

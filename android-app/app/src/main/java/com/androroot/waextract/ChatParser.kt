package com.androroot.waextract

import java.time.LocalDate
import java.time.LocalDateTime

/**
 * Parser transkrip "Export Chat" WhatsApp (port dari whatsapp_extract.py).
 * Menangani format Android ("06/01/2024, 10.15 - Sender: msg") & iOS
 * ("[06/01/2024, 10:15:00] Sender: msg"), pesan multi-baris, media, emoji,
 * dan karakter invisible (U+200E dsb).
 */
object ChatParser {

    data class Msg(
        val dt: LocalDateTime?,
        val sender: String?,   // null = pesan sistem
        val body: String,
        val media: String?     // nama file media bila ada
    )

    private val INVISIBLE = setOf(
        '‎', '‏', '‪', '‫', '‬',
        '⁦', '⁧', '⁨', '⁩', '﻿'
    )

    private val RE_IOS = Regex("""^\[([^\]]+)\]\s(.*)$""")
    private val RE_ANDROID = Regex(
        """^(\d{1,2}[/.]\d{1,2}[/.]\d{2,4},?\s+\d{1,2}[:.]\d{2}(?:[:.]\d{2})?\s*(?:[APap]\.?[Mm]\.?)?)\s+-\s+(.*)$"""
    )
    private val RE_MEDIA_ANDROID = Regex("""^(.+?)\s*\(file attached\)\s*$""")
    private val RE_MEDIA_IOS = Regex("""^<attached:\s*(.+?)>\s*$""")
    private val RE_TIME = Regex("""(\d{1,2})[:.](\d{2})(?:[:.](\d{2}))?\s*([APap])\.?([Mm])\.?""")
    private val RE_TIME_24 = Regex("""(\d{1,2})[:.](\d{2})(?:[:.](\d{2}))?""")
    private val RE_DATE_COMP = Regex("""(\d{1,2})[/.](\d{1,2})[/.](\d{2,4})""")

    fun stripMarks(s: String): String =
        buildString(s.length) { for (c in s) if (c !in INVISIBLE) append(c) }

    /** Deteksi otomatis dd/MM vs MM/dd dengan mencari komponen > 12. */
    fun detectDateFormat(sampleLines: List<String>): String {
        var firstGt12 = false
        var secondGt12 = false
        for (ln in sampleLines) {
            val m = RE_DATE_COMP.find(stripMarks(ln)) ?: continue
            val a = m.groupValues[1].toInt()
            val b = m.groupValues[2].toInt()
            if (a > 12) firstGt12 = true
            if (b > 12) secondGt12 = true
        }
        return if (secondGt12 && !firstGt12) "mdy" else "dmy"
    }

    /** Parse string tanggal-waktu WhatsApp menjadi LocalDateTime (null bila gagal). */
    fun parseDt(raw: String, mode: String): LocalDateTime? {
        val s = stripMarks(raw).trim()
        val commaIdx = s.indexOf(',')
        val datePart: String
        val timePart: String
        if (commaIdx >= 0) {
            datePart = s.substring(0, commaIdx).trim()
            timePart = s.substring(commaIdx + 1).trim()
        } else {
            val sp = s.lastIndexOf(' ')
            if (sp < 0) return null
            datePart = s.substring(0, sp).trim()
            timePart = s.substring(sp + 1).trim()
        }

        val dm = RE_DATE_COMP.find(datePart) ?: return null
        val n1 = dm.groupValues[1].toInt()
        val n2 = dm.groupValues[2].toInt()
        var year = dm.groupValues[3].toInt()
        if (year < 100) year += 2000
        val day: Int
        val month: Int
        if (mode == "mdy") { month = n1; day = n2 } else { day = n1; month = n2 }

        var hour: Int
        val minute: Int
        val second: Int
        val ampm = RE_TIME.find(timePart)
        if (ampm != null) {
            hour = ampm.groupValues[1].toInt()
            minute = ampm.groupValues[2].toInt()
            second = ampm.groupValues[3].ifEmpty { "0" }.toInt()
            val isPm = ampm.groupValues[4].uppercase() == "P"
            if (isPm && hour != 12) hour += 12
            if (!isPm && hour == 12) hour = 0
        } else {
            val t = RE_TIME_24.find(timePart) ?: return null
            hour = t.groupValues[1].toInt()
            minute = t.groupValues[2].toInt()
            second = t.groupValues[3].ifEmpty { "0" }.toInt()
        }

        return try {
            LocalDateTime.of(year, month, day, hour, minute, second)
        } catch (e: Exception) {
            null
        }
    }

    private fun splitSender(rest: String): Pair<String?, String> {
        val idx = rest.indexOf(": ")
        return if (idx == -1) Pair(null, rest)
        else Pair(rest.substring(0, idx).trim(), rest.substring(idx + 2))
    }

    private fun detectMedia(body: String): String? {
        val b = body.trim()
        RE_MEDIA_ANDROID.find(b)?.let { return it.groupValues[1].trim() }
        RE_MEDIA_IOS.find(b)?.let { return it.groupValues[1].trim() }
        return null
    }

    /** Parse seluruh transkrip. */
    fun parse(text: String, mode: String): List<Msg> {
        val lines = text.split("\n")
        val out = ArrayList<Msg>()
        var curDt: LocalDateTime? = null
        var curSender: String? = null
        var curBody = StringBuilder()
        var have = false

        fun flush() {
            if (have) {
                val body = curBody.toString()
                out.add(Msg(curDt, curSender, body, detectMedia(body)))
            }
        }

        for (rawLine in lines) {
            val line = stripMarks(rawLine).trimEnd('\r')
            val mi = RE_IOS.find(line)
            val ma = if (mi == null) RE_ANDROID.find(line) else null
            val m = mi ?: ma
            if (m != null) {
                flush()
                curDt = parseDt(m.groupValues[1], mode)
                val (sender, body) = splitSender(m.groupValues[2])
                curSender = sender
                curBody = StringBuilder(body)
                have = true
            } else if (have) {
                curBody.append("\n").append(line)
            }
        }
        flush()
        return out
    }

    fun detectMode(text: String): String {
        val sample = text.split("\n").take(500)
        return detectDateFormat(sample)
    }
}

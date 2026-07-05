package com.androroot.waextract

import android.app.Activity
import android.app.DatePickerDialog
import android.graphics.Color
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import kotlin.concurrent.thread

/**
 * UI (dibangun programatik) untuk memilih periode + tipe media lalu menjalankan
 * ekstraksi. Dipakai oleh ShareReceiverActivity maupun MainActivity (pilih manual).
 */
object ExtractFlow {

    private val DFMT = DateTimeFormatter.ofPattern("dd-MM-yyyy")

    fun show(activity: Activity, intake: ShareIntake.Intake) {
        var start = LocalDate.now().minusMonths(1)
        var end = LocalDate.now()

        val root = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            val p = dp(activity, 16)
            setPadding(p, p, p, p)
        }

        fun label(text: String, sizeSp: Float = 14f, bold: Boolean = false) = TextView(activity).apply {
            this.text = text
            textSize = sizeSp
            if (bold) setTypeface(typeface, android.graphics.Typeface.BOLD)
            setPadding(0, dp(activity, 8), 0, dp(activity, 4))
        }

        root.addView(label("Ekstrak Chat WhatsApp", 20f, true))
        root.addView(label("Group terdeteksi — boleh diubah:"))

        val groupEdit = EditText(activity).apply {
            setText(intake.group)
            inputType = InputType.TYPE_CLASS_TEXT
        }
        root.addView(groupEdit)

        val startBtn = Button(activity)
        val endBtn = Button(activity)
        fun refresh() {
            startBtn.text = "Tanggal awal: ${start.format(DFMT)}"
            endBtn.text = "Tanggal akhir: ${end.format(DFMT)}"
        }
        startBtn.setOnClickListener {
            DatePickerDialog(activity, { _, y, m, d ->
                start = LocalDate.of(y, m + 1, d); refresh()
            }, start.year, start.monthValue - 1, start.dayOfMonth).show()
        }
        endBtn.setOnClickListener {
            DatePickerDialog(activity, { _, y, m, d ->
                end = LocalDate.of(y, m + 1, d); refresh()
            }, end.year, end.monthValue - 1, end.dayOfMonth).show()
        }
        refresh()
        root.addView(label("Periode:"))
        root.addView(startBtn)
        root.addView(endBtn)

        root.addView(label("Sertakan media:"))
        val cbImages = CheckBox(activity).apply { text = "Gambar (images)"; isChecked = true }
        val cbDocs = CheckBox(activity).apply { text = "Dokumen (documents)"; isChecked = true }
        val cbAudio = CheckBox(activity).apply { text = "Audio / voice note"; isChecked = true }
        val cbVideo = CheckBox(activity).apply { text = "Video"; isChecked = true }
        listOf(cbImages, cbDocs, cbAudio, cbVideo).forEach { root.addView(it) }

        val runBtn = Button(activity).apply {
            text = "EKSTRAK"
            setPadding(0, dp(activity, 12), 0, dp(activity, 12))
        }
        root.addView(runBtn)

        val status = TextView(activity).apply {
            setPadding(0, dp(activity, 12), 0, 0)
            setTextColor(Color.LTGRAY)
            textSize = 13f
        }
        root.addView(status)

        runBtn.setOnClickListener {
            if (end.isBefore(start)) {
                status.text = "⚠ Tanggal akhir sebelum tanggal awal."
                return@setOnClickListener
            }
            val group = groupEdit.text.toString().ifBlank { "WhatsAppChat" }
            val types = HashSet<String>().apply {
                if (cbImages.isChecked) add("images")
                if (cbDocs.isChecked) add("documents")
                if (cbAudio.isChecked) add("audio")
                if (cbVideo.isChecked) add("video")
                add("other")
            }
            runBtn.isEnabled = false
            status.text = "Memproses ..."
            thread {
                try {
                    val res = Extractor.run(
                        activity, intake.chatText, intake.media, start, end, group, types
                    ) { msg -> activity.runOnUiThread { status.append("\n$msg") } }
                    activity.runOnUiThread {
                        runBtn.isEnabled = true
                        status.text = buildString {
                            append("✓ SELESAI\n\n")
                            append("Tersimpan di:\n").append(res.displayPath).append("/\n\n")
                            append("Pesan dalam periode: ").append(res.totalInRange).append('\n')
                            for ((k, v) in res.counts) if (v > 0) append("• $k: $v file\n")
                            if (res.missingMedia > 0)
                                append("• media tak tersedia di export: ").append(res.missingMedia).append('\n')
                            if (res.omittedMedia > 0)
                                append("• pesan <Media omitted>: ").append(res.omittedMedia).append('\n')
                        }
                    }
                } catch (e: Exception) {
                    activity.runOnUiThread {
                        runBtn.isEnabled = true
                        status.text = "Gagal: ${e.message}"
                    }
                }
            }
        }

        val scroll = ScrollView(activity).apply {
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
            )
            addView(root)
        }
        activity.setContentView(scroll)
    }

    private fun dp(a: Activity, v: Int): Int =
        (v * a.resources.displayMetrics.density).toInt()
}

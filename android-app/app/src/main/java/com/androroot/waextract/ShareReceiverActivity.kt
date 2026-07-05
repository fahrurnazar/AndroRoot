package com.androroot.waextract

import android.os.Bundle
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity

/** Menerima hasil "Export Chat" WhatsApp lalu menampilkan alur ekstraksi. */
class ShareReceiverActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val intake = try {
            ShareIntake.fromIntent(this, intent)
        } catch (e: Exception) {
            null
        }
        if (intake == null) {
            val tv = TextView(this).apply {
                text = "Tidak menemukan data chat pada yang dibagikan.\n\n" +
                    "Pastikan Anda memakai WhatsApp → Group → Export Chat → " +
                    "Sertakan Media, lalu bagikan ke aplikasi ini."
                val p = (16 * resources.displayMetrics.density).toInt()
                setPadding(p, p, p, p)
            }
            setContentView(tv)
            return
        }
        ExtractFlow.show(this, intake)
    }
}

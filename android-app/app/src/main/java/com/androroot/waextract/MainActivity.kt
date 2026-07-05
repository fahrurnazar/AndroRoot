package com.androroot.waextract

import android.os.Bundle
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity

class MainActivity : AppCompatActivity() {

    private val picker = registerForActivityResult(
        ActivityResultContracts.OpenDocument()
    ) { uri ->
        if (uri == null) return@registerForActivityResult
        try {
            contentResolver.takePersistableUriPermission(
                uri, android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION
            )
        } catch (_: Exception) {}
        val intake = ShareIntake.fromUris(this, listOf(uri))
        if (intake != null) ExtractFlow.show(this, intake)
        else Toast.makeText(this, "File tidak dikenali (butuh .zip atau .txt export)", Toast.LENGTH_LONG).show()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val p = dp(16)
            setPadding(p, p, p, p)
        }

        root.addView(TextView(this).apply {
            text = "WA Extractor"
            textSize = 22f
            setTypeface(typeface, android.graphics.Typeface.BOLD)
        })

        root.addView(TextView(this).apply {
            text = """
                Ekstrak chat group WhatsApp ke chat.txt + folder media, per periode.

                CARA PAKAI (disarankan):
                1. Buka WhatsApp → group yang diinginkan.
                2. Ketuk nama group → Export Chat / Ekspor Chat.
                3. Pilih "Sertakan Media".
                4. Pada menu berbagi, pilih "WA Extractor".
                5. Tentukan periode → tekan EKSTRAK.

                Hasil tersimpan di:
                Download/WhatsAppExtractor/<NamaGroup>_<periode>/

                Alternatif: jika Anda sudah menyimpan file export (.zip/.txt)
                di HP, gunakan tombol di bawah.
            """.trimIndent()
            textSize = 14f
            setPadding(0, dp(12), 0, dp(16))
        })

        root.addView(Button(this).apply {
            text = "Pilih file export (.zip / .txt)"
            setOnClickListener {
                picker.launch(arrayOf("application/zip", "text/plain", "text/*", "*/*"))
            }
        })

        val scroll = ScrollView(this).apply {
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
            )
            addView(root)
        }
        setContentView(scroll)
    }

    private fun dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()
}

# WA Extractor — APK Android (Fase 3)

Aplikasi Android **non-root** yang mengekstrak chat group WhatsApp ke `chat.txt` + folder
media (image, dokumen, audio, video) untuk **rentang periode**, dengan pola **share-target**:
Anda "Export Chat → bagikan ke app ini", sisanya otomatis.

Hasil disimpan di: `Download/WhatsAppExtractor/<NamaGroup>_<tglAwal>-<tglAkhir>/`

## Cara pakai (di HP setelah APK terpasang)
1. WhatsApp → buka group → ketuk nama group → **Export Chat / Ekspor Chat**.
2. Pilih **Sertakan Media**.
3. Di menu berbagi, pilih **WA Extractor**.
4. Tentukan **tanggal awal & akhir**, centang tipe media → **EKSTRAK**.
5. Buka folder hasil di *Files → Download → WhatsAppExtractor*.

> Alternatif: simpan file export (`.zip`/`.txt`) di HP, buka app, tekan
> **"Pilih file export"**.

## Arsitektur (ringkas)
| File | Peran |
|---|---|
| `ShareReceiverActivity` | Menerima Intent share dari WhatsApp |
| `MainActivity` | Layar utama + pemilih file manual |
| `ShareIntake` | Baca URI/zip → teks chat + sumber media + nama group |
| `ChatParser` | Parse transkrip (Android/iOS, multi-baris, tanggal dmy/mdy) |
| `Extractor` | Filter periode + tulis transkrip + salin media |
| `Storage` | Tulis ke `Download/` via MediaStore (tanpa izin runtime) |

Batas non-root sama seperti tool desktop: teks & pemetaan media→group berasal dari
*Export Chat*; database WhatsApp tak dibaca (butuh root).

## Build
Butuh JDK 17 + Android SDK (compileSdk 34, build-tools 34.0.0).
```bat
:: dari folder android-app
gradlew.bat assembleDebug
:: APK: app\build\outputs\apk\debug\app-debug.apk
```
Pasang ke HP: `adb install -r app\build\outputs\apk\debug\app-debug.apk`

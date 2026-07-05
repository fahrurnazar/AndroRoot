# WhatsApp Chat Extractor — Tool Desktop (Fase 1)

Mengekstrak chat group WhatsApp ke file **`chat.txt`** + folder media (**image, dokumen**, audio, video)
untuk **rentang periode** tertentu. Nama folder output otomatis: `NamaGroup_tglAwal-tglAkhir`.

> **Tidak butuh root, tidak butuh koneksi internet, tidak butuh install library apa pun.**
> Cukup Python 3.9+ (di PC ini sudah ada Python 3.14 — panggil dengan `py`).

---

## Cara pakai — 3 langkah

### 1. Export chat dari WhatsApp (di HP)
1. Buka **group** yang diinginkan.
2. Ketuk **nama group** (paling atas) → scroll ke bawah → **Export Chat / Ekspor Chat**.
3. Pilih **Sertakan Media / Include Media** (supaya image & dokumen ikut).
4. Kirim hasilnya ke PC (lewat email ke diri sendiri, Google Drive, atau kabel USB).
   Hasilnya berupa file **`.zip`** atau kumpulan file (`_chat.txt` + media).

> Catatan batasan WhatsApp: "Include Media" mengekspor **±10.000 pesan terakhir**; tanpa media hingga
> ±40.000 pesan. Jadi periode sangat lama mungkin terpotong oleh WhatsApp sendiri (bukan oleh tool ini).
> Untuk ekstraksi penuh tanpa batas → butuh jalur **root** (Fase 2).

### 2. Simpan hasil export di PC
Taruh file `.zip` (atau folder hasil export) di mana saja, misalnya di Desktop.

### 3. Jalankan tool

**Cara mudah (double-click):**
- Klik dua kali **`run.bat`** → jawab pertanyaan (path file, tanggal awal, tanggal akhir).

**Cara CLI (lebih fleksibel):**
```bat
py whatsapp_extract.py --input "WhatsApp Chat with Tim Proyek.zip" --start 2024-01-01 --end 2024-03-31
```

Hasil muncul di folder: `Tim Proyek_20240101-20240331/`
```
Tim Proyek_20240101-20240331/
├── chat.txt          <- transkrip teks yang sudah difilter periode
├── images/           <- foto (jpg, png, ...)
├── documents/        <- pdf, docx, xlsx, ...
├── audio/            <- voice note (opsional)
└── video/            <- video (opsional)
```

---

## Opsi CLI

| Opsi | Arti | Contoh |
|---|---|---|
| `--input`, `-i` | File `.zip` / `.txt` atau folder hasil export | `-i chat.zip` |
| `--start`, `-s` | Tanggal awal (inklusif) | `-s 2024-01-01` |
| `--end`, `-e` | Tanggal akhir (inklusif) | `-e 2024-03-31` |
| `--group`, `-g` | Paksa nama group (default: deteksi otomatis) | `-g "Tim Proyek"` |
| `--out`, `-o` | Folder induk output (default: folder saat ini) | `-o D:\Hasil` |
| `--media` | Tipe media yang disalin | `--media images,documents` |
| `--dateformat` | `auto` / `dmy` / `mdy` (default auto) | `--dateformat dmy` |

Tipe media valid: `images`, `documents`, `audio`, `video`, `other`.

---

## Mode CONNECTED (adb) — tarik langsung dari HP tanpa root

Bila HP tersambung via **USB debugging**, tool bisa menarik data langsung — **tanpa root**.
(WhatsApp menaruh media di `/sdcard/Android/media/com.whatsapp/...` yang dapat dibaca adb.)

**Prasyarat:** `winget install Google.PlatformTools`, aktifkan USB debugging di HP, ketuk *Allow*.

```bat
:: cek koneksi
py whatsapp_extract.py --adb-check

:: connected: cari file export di HP, tarik, proses, lengkapi media dari HP
py whatsapp_extract.py --connected -s 2024-01-01 -e 2024-03-31

:: dengan export yang sudah di PC, tapi media dilengkapi dari HP
py whatsapp_extract.py --connected -i chat.zip -s 2024-01-01 -e 2024-03-31
```

Apa yang dilakukan mode connected:
1. **Cari & tarik** file `WhatsApp Chat*.txt/.zip` dari HP (folder Download/Documents) bila `--input` kosong.
2. **Lengkapi media**: file yang dirujuk di chat tetapi tak ada di export → ditarik dari folder
   media WhatsApp di HP berdasarkan nama (menembus batas ~10.000 pesan milik export WhatsApp).

Flag terkait:
| Flag | Arti |
|---|---|
| `--connected`, `-c` | Aktifkan mode adb |
| `--adb-path` | Tentukan lokasi `adb.exe` bila tak auto-terdeteksi |
| `--no-complete-media` | Jangan lengkapi media via adb |
| `--pull-period-media` | Tarik **semua** media WhatsApp di HP dalam periode (⚠️ **lintas semua chat, bukan per-group** — jaring pengaman untuk media `<Media omitted>`) |
| `--adb-check` | Cek status adb & perangkat lalu keluar |

> **Batas non-root:** database chat (`/data/data/com.whatsapp`) tetap tak bisa dibaca (butuh root).
> Karena itu **teks** & pemetaan "media milik group X" tetap berasal dari *Export Chat*. Media boleh
> dilengkapi dari HP, tetapi pesan yang di-export sebagai `<Media omitted>` (tanpa nama file) tak bisa
> dipetakan ke group secara pasti tanpa root.

---

## Catatan teknis
- Format tanggal WhatsApp berbeda antar HP (locale). Tool ini mendeteksi **DD/MM vs MM/DD**
  otomatis; kalau hasil terasa salah, paksa dengan `--dateformat dmy` (umum di Indonesia).
- Mendukung format **Android** (`06/01/2024, 10.15 - ...`) dan **iOS** (`[06/01/2024, 10:15:00] ...`).
- Pesan multi-baris, emoji, karakter invisible WhatsApp (U+200E) sudah ditangani.
- Jika export dilakukan **tanpa media**, transkrip tetap dibuat; media akan ditandai tidak tersedia.

---

## Roadmap
- **Fase 1:** tool desktop, memproses hasil Export Chat. ✅
- **Fase 2:** integrasi adb (non-root) — auto-tarik export + lengkapi media dari HP. ✅
  (Perangkat teruji: Xiaomi 23127PN0CG, Android 16 / HyperOS 3, **tidak di-root** → jalur non-root.)
- **Fase 3:** port ke aplikasi **APK Android** (share-target: "Export Chat → bagikan ke app ini"). ⏳

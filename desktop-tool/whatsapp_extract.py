#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WhatsApp Chat Extractor (Desktop / Fase 1 + mode connected adb)
===============================================================

Memproses hasil fitur resmi "Export Chat" WhatsApp (zip/folder/txt) lalu:
  1. Mem-filter pesan berdasarkan rentang periode (tanggal awal s/d akhir).
  2. Menulis transkrip teks ke <folder-output>/chat.txt
  3. Menyalin media (image, dokumen, audio, video) yang berada dalam rentang
     periode ke sub-folder terpisah.
  4. Nama folder output = "<NamaGroup>_<tglAwal>-<tglAkhir>".

Mode CONNECTED (opsional, --connected): bila HP tersambung via adb (tanpa root),
tool bisa:
  * mencari + menarik file Export Chat langsung dari HP,
  * melengkapi media yang dirujuk di chat tapi tak ada di export, dengan menarik
    file itu dari folder media WhatsApp di HP.

Hanya standard library Python 3.9+. adb hanya diperlukan untuk mode connected.

Contoh:
  # offline (hasil export sudah di PC)
  py whatsapp_extract.py -i "WhatsApp Chat with Grup.zip" -s 2024-01-01 -e 2024-03-31

  # connected (cari export di HP + lengkapi media dari HP)
  py whatsapp_extract.py --connected -s 2024-01-01 -e 2024-03-31

  # cek koneksi adb
  py whatsapp_extract.py --adb-check
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import tempfile
import zipfile
from datetime import date, datetime

# --------------------------------------------------------------------------- #
# Konstanta klasifikasi media berdasarkan ekstensi
# --------------------------------------------------------------------------- #
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".heif"}
DOC_EXT = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
           ".txt", ".csv", ".rtf", ".odt", ".ods", ".odp", ".vcf", ".zip"}
AUDIO_EXT = {".opus", ".mp3", ".m4a", ".aac", ".ogg", ".wav", ".amr"}
VIDEO_EXT = {".mp4", ".3gp", ".mov", ".mkv", ".avi", ".webm"}

# Karakter kontrol bidi/invisible yang sering disisipkan WhatsApp
INVISIBLE = dict.fromkeys(map(ord, "‎‏‪‫‬⁦⁧⁨⁩﻿"), None)

# --------------------------------------------------------------------------- #
# Deteksi awal baris pesan (dua varian: Android "dash" & iOS "bracket")
# --------------------------------------------------------------------------- #
RE_IOS = re.compile(r"^\[(?P<dt>[^\]]+)\]\s(?P<rest>.*)$")
RE_ANDROID = re.compile(
    r"^(?P<dt>\d{1,2}[/.]\d{1,2}[/.]\d{2,4},?\s+"
    r"\d{1,2}[:.]\d{2}(?:[:.]\d{2})?\s*(?:[APap]\.?[Mm]\.?)?)\s+-\s+(?P<rest>.*)$"
)

DT_FORMATS = [
    "%d/%m/%Y, %H.%M.%S", "%d/%m/%Y, %H.%M", "%d/%m/%Y, %H:%M:%S", "%d/%m/%Y, %H:%M",
    "%d/%m/%y, %H.%M.%S", "%d/%m/%y, %H.%M", "%d/%m/%y, %H:%M:%S", "%d/%m/%y, %H:%M",
    "%m/%d/%Y, %H:%M:%S", "%m/%d/%Y, %H:%M", "%m/%d/%y, %H:%M:%S", "%m/%d/%y, %H:%M",
    "%d/%m/%Y, %I:%M:%S %p", "%d/%m/%Y, %I:%M %p", "%d/%m/%y, %I:%M %p",
    "%m/%d/%Y, %I:%M:%S %p", "%m/%d/%Y, %I:%M %p", "%m/%d/%y, %I:%M %p",
]

RE_MEDIA_ANDROID = re.compile(r"^(?P<fn>.+?)\s*\(file attached\)\s*$")
RE_MEDIA_IOS = re.compile(r"^<attached:\s*(?P<fn>.+?)>\s*$")
# Nama file WhatsApp yang memuat tanggal: IMG-20240507-WA0006.jpg, DOC-.., VID-.., PTT-.., AUD-..
RE_WA_DATED = re.compile(r"-(\d{8})-WA", re.IGNORECASE)


def strip_marks(text: str) -> str:
    return text.translate(INVISIBLE)


def normalize_dt_string(s: str) -> str:
    s = strip_marks(s).strip()
    s = s.replace(" ", " ")
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"([APap])\.?[Mm]\.?", lambda m: m.group(1).upper() + "M", s)
    return s


def parse_dt(raw: str) -> datetime | None:
    s = normalize_dt_string(raw)
    for fmt in DT_FORMATS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def detect_dateformat(sample_lines: list[str]) -> str:
    first_gt12 = second_gt12 = False
    date_re = re.compile(r"(\d{1,2})[/.](\d{1,2})[/.]\d{2,4}")
    for ln in sample_lines:
        m = date_re.search(strip_marks(ln))
        if not m:
            continue
        a, b = int(m.group(1)), int(m.group(2))
        if a > 12:
            first_gt12 = True
        if b > 12:
            second_gt12 = True
    if second_gt12 and not first_gt12:
        return "mdy"
    return "dmy"


def reorder_formats(mode: str) -> None:
    global DT_FORMATS
    dmy = [f for f in DT_FORMATS if f.startswith("%d/%m")]
    mdy = [f for f in DT_FORMATS if f.startswith("%m/%d")]
    DT_FORMATS = (mdy + dmy) if mode == "mdy" else (dmy + mdy)


# --------------------------------------------------------------------------- #
class Message:
    __slots__ = ("dt", "sender", "body", "media")

    def __init__(self, dt, sender, body):
        self.dt = dt
        self.sender = sender
        self.body = body
        self.media = None


def split_sender(rest: str):
    idx = rest.find(": ")
    if idx == -1:
        return None, rest
    return rest[:idx].strip(), rest[idx + 2:]


def parse_chat(txt_path: str) -> list[Message]:
    with open(txt_path, "r", encoding="utf-8", errors="replace") as f:
        raw_lines = f.read().splitlines()

    messages: list[Message] = []
    current: Message | None = None
    for raw in raw_lines:
        line = strip_marks(raw)
        m = RE_IOS.match(line) or RE_ANDROID.match(line)
        if m:
            if current is not None:
                messages.append(current)
            dt = parse_dt(m.group("dt"))
            sender, body = split_sender(m.group("rest"))
            current = Message(dt, sender, body)
        else:
            if current is not None:
                current.body += "\n" + line
    if current is not None:
        messages.append(current)

    for msg in messages:
        b = msg.body.strip()
        mm = RE_MEDIA_ANDROID.match(b) or RE_MEDIA_IOS.match(b)
        if mm:
            msg.media = mm.group("fn").strip()
    return messages


# --------------------------------------------------------------------------- #
def find_chat_txt(root: str) -> str | None:
    candidates = []
    for dirpath, _dirs, files in os.walk(root):
        for fn in files:
            if fn.lower().endswith(".txt"):
                candidates.append(os.path.join(dirpath, fn))
    if not candidates:
        return None

    def score(path):
        name = os.path.basename(path).lower()
        s = 0
        if name == "_chat.txt":
            s += 100
        if name.startswith("whatsapp chat"):
            s += 80
        s += os.path.getsize(path) / 1_000_000
        return s

    return max(candidates, key=score)


def index_media(root: str, chat_txt: str) -> dict[str, str]:
    idx = {}
    chat_abs = os.path.abspath(chat_txt)
    for dirpath, _dirs, files in os.walk(root):
        for fn in files:
            p = os.path.join(dirpath, fn)
            if os.path.abspath(p) == chat_abs:
                continue
            if fn.lower().endswith(".txt") and fn.lower().startswith(("whatsapp chat", "_chat")):
                continue
            idx.setdefault(fn.lower(), p)
    return idx


def guess_group_name(chat_txt: str, input_path: str | None) -> str:
    base = os.path.basename(chat_txt)
    for pat in (r"WhatsApp Chat with (.+)\.txt", r"WhatsApp Chat - (.+)\.txt",
                r"Chat WhatsApp dengan (.+)\.txt"):
        m = re.match(pat, base, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    if input_path:
        ib = os.path.basename(input_path.rstrip("/\\"))
        ib = re.sub(r"\.(zip)$", "", ib, flags=re.IGNORECASE)
        ib = re.sub(r"(?i)^WhatsApp Chat (with|-) ", "", ib).strip()
        if ib:
            return ib
    return "WhatsAppChat"


def sanitize(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().strip(".")
    return name or "WhatsAppChat"


def media_subfolder(ext: str) -> str:
    ext = ext.lower()
    if ext in IMAGE_EXT:
        return "images"
    if ext in DOC_EXT:
        return "documents"
    if ext in AUDIO_EXT:
        return "audio"
    if ext in VIDEO_EXT:
        return "video"
    return "other"


# --------------------------------------------------------------------------- #
# Proses utama
# --------------------------------------------------------------------------- #
def run(input_path, start, end, group, out_root, dateformat, media_types,
        adb=None, complete_media=True, pull_period_media=False):
    tmpdirs: list[str] = []
    try:
        # 0) Input tidak diberikan + adb ada -> cari & tarik export dari HP
        if not input_path and adb is not None:
            print("[*] Mode connected: mencari file Export Chat di HP ...")
            exps = adb.find_exports()
            if not exps:
                sys.exit("[X] Tidak ada file 'WhatsApp Chat*.(txt|zip)' di HP.\n"
                         "    Lakukan Export Chat di WhatsApp, simpan ke penyimpanan HP "
                         "(mis. folder Download), lalu ulangi.")
            print(f"[*] {len(exps)} kandidat ditemukan. Terbaru dipakai:")
            for e in exps[:5]:
                print(f"      {e['size']:>10} B  {os.path.basename(e['path'])}")
            chosen = exps[0]
            pt = tempfile.mkdtemp(prefix="wa_pull_"); tmpdirs.append(pt)
            local = os.path.join(pt, os.path.basename(chosen["path"]))
            print(f"[*] Menarik: {chosen['path']}")
            if not adb.pull(chosen["path"], local):
                sys.exit("[X] Gagal menarik file export dari HP.")
            input_path = local

        if not input_path or not os.path.exists(input_path):
            sys.exit(f"[X] Input tidak ditemukan: {input_path}")

        # 1) Siapkan root (extract zip bila perlu)
        if os.path.isfile(input_path) and input_path.lower().endswith(".zip"):
            et = tempfile.mkdtemp(prefix="wa_extract_"); tmpdirs.append(et)
            print(f"[*] Meng-ekstrak zip ...")
            with zipfile.ZipFile(input_path) as z:
                z.extractall(et)
            root = et
        elif os.path.isdir(input_path):
            root = input_path
        elif os.path.isfile(input_path) and input_path.lower().endswith(".txt"):
            root = os.path.dirname(os.path.abspath(input_path)) or "."
        else:
            sys.exit("[X] Input harus berupa file .zip, file .txt, atau folder export.")

        # 2) Temukan chat txt
        if os.path.isfile(input_path) and input_path.lower().endswith(".txt"):
            chat_txt = input_path
        else:
            chat_txt = find_chat_txt(root)
        if not chat_txt:
            sys.exit("[X] File chat (_chat.txt / 'WhatsApp Chat with ....txt') tidak ditemukan.")
        print(f"[*] File chat  : {os.path.basename(chat_txt)}")

        # 3) Format tanggal
        with open(chat_txt, "r", encoding="utf-8", errors="replace") as f:
            head = [next(f, "") for _ in range(500)]
        mode = dateformat if dateformat != "auto" else detect_dateformat(head)
        reorder_formats(mode)
        print(f"[*] Format tgl : {mode.upper()}")

        # 4) Parse
        messages = parse_chat(chat_txt)
        parsed_ok = [m for m in messages if m.dt is not None]
        print(f"[*] Pesan terbaca: {len(messages)} (timestamp valid: {len(parsed_ok)})")
        if not parsed_ok:
            sys.exit("[X] Tidak ada pesan dengan timestamp valid. Coba --dateformat dmy / mdy.")

        # 5) Nama group & folder output
        if not group:
            group = guess_group_name(chat_txt, input_path)
        group_clean = sanitize(group)
        folder = f"{group_clean}_{start:%Y%m%d}-{end:%Y%m%d}"
        out_dir = os.path.join(out_root, folder)
        os.makedirs(out_dir, exist_ok=True)
        print(f"[*] Group      : {group}")
        print(f"[*] Periode    : {start:%Y-%m-%d} s/d {end:%Y-%m-%d}")
        print(f"[*] Output ke  : {out_dir}")

        # 6) Filter periode (inklusif, berbasis tanggal)
        in_range = [m for m in parsed_ok if start <= m.dt.date() <= end]
        print(f"[*] Pesan dalam periode: {len(in_range)}")

        # 7) Index media lokal & tulis transkrip
        local_media = index_media(root, chat_txt)
        counts = {"images": 0, "documents": 0, "audio": 0, "video": 0, "other": 0}
        pending = []          # media dirujuk tapi belum ada lokal -> (filename, sub, dst_dir)
        omitted_count = 0     # <Media omitted> tanpa nama file (tak bisa dipulihkan by-name)

        transcript_path = os.path.join(out_dir, "chat.txt")
        with open(transcript_path, "w", encoding="utf-8") as out:
            out.write(f"# Ekstrak WhatsApp: {group}\n")
            out.write(f"# Periode: {start:%Y-%m-%d} s/d {end:%Y-%m-%d}\n")
            out.write(f"# Jumlah pesan: {len(in_range)}\n")
            out.write("#" + "-" * 60 + "\n\n")
            for m in in_range:
                ts = m.dt.strftime("%Y-%m-%d %H:%M")
                who = m.sender if m.sender else "(sistem)"
                if m.media:
                    out.write(f"[{ts}] {who}: <media: {m.media}>\n")
                    ext = os.path.splitext(m.media)[1]
                    sub = media_subfolder(ext)
                    if sub not in media_types:
                        continue
                    dst_dir = os.path.join(out_dir, sub)
                    src = local_media.get(m.media.lower())
                    if src and os.path.exists(src):
                        os.makedirs(dst_dir, exist_ok=True)
                        dst = os.path.join(dst_dir, os.path.basename(m.media))
                        if not os.path.exists(dst):
                            shutil.copy2(src, dst)
                        counts[sub] += 1
                    else:
                        pending.append((m.media, sub, dst_dir))
                else:
                    body = m.body.replace("\n", "\n    ")
                    out.write(f"[{ts}] {who}: {body}\n")
                    if m.body.strip().lower().endswith("omitted>") or \
                       m.body.strip() == "<Media omitted>":
                        omitted_count += 1

        # 8) Lengkapi media yang hilang dari HP (mode connected)
        pulled = 0
        still_missing = 0
        if pending and adb is not None and complete_media:
            print(f"[*] {len(pending)} media dirujuk tapi tak ada di export. "
                  f"Menarik dari HP via adb ...")
            phone_idx = adb.build_media_index()
            for fn, sub, dst_dir in pending:
                remote = phone_idx.get(fn.lower())
                if remote:
                    os.makedirs(dst_dir, exist_ok=True)
                    if adb.pull(remote, os.path.join(dst_dir, os.path.basename(fn))):
                        counts[sub] += 1
                        pulled += 1
                    else:
                        still_missing += 1
                else:
                    still_missing += 1
        else:
            still_missing = len(pending)

        # 9) (Opsional) Dump SEMUA media WhatsApp di HP yang tanggalnya dalam periode
        #    CATATAN: ini TIDAK difilter per-group (semua chat), sebagai jaring pengaman
        #    untuk media yang di-export sebagai "<Media omitted>".
        period_dump = 0
        if pull_period_media and adb is not None:
            print("[*] Menarik SEMUA media WhatsApp di HP dalam periode "
                  "(lintas semua chat, TIDAK per-group) ...")
            phone_idx = locals().get("phone_idx") or adb.build_media_index()
            dump_dir = os.path.join(out_dir, "all_media_in_period (semua chat)")
            for fn_lower, remote in phone_idx.items():
                m = RE_WA_DATED.search(fn_lower)
                if not m:
                    continue
                try:
                    d = datetime.strptime(m.group(1), "%Y%m%d").date()
                except ValueError:
                    continue
                if not (start <= d <= end):
                    continue
                ext = os.path.splitext(fn_lower)[1]
                sub = media_subfolder(ext)
                if sub not in media_types:
                    continue
                dd = os.path.join(dump_dir, sub)
                os.makedirs(dd, exist_ok=True)
                if adb.pull(remote, os.path.join(dd, os.path.basename(remote))):
                    period_dump += 1

        # 10) Ringkasan
        print("\n===== RINGKASAN =====")
        print(f"  Transkrip : {transcript_path}")
        for k in ("images", "documents", "audio", "video", "other"):
            if counts[k]:
                print(f"  {k:9}: {counts[k]} file")
        if pulled:
            print(f"  [+] {pulled} media dilengkapi dari HP via adb")
        if still_missing:
            print(f"  [!] {still_missing} media tak ditemukan (export 'without media' "
                  f"atau file sudah dihapus di HP)")
        if omitted_count:
            print(f"  [i] {omitted_count} pesan bertanda <Media omitted> (tanpa nama file — "
                  f"tak bisa dipulihkan by-name; gunakan --pull-period-media bila perlu)")
        if period_dump:
            print(f"  [+] {period_dump} file di folder 'all_media_in_period (semua chat)'")
        print("  Selesai. ✓")
        return out_dir

    finally:
        for d in tmpdirs:
            if d and os.path.isdir(d):
                shutil.rmtree(d, ignore_errors=True)


# --------------------------------------------------------------------------- #
# adb wiring (import opsional)
# --------------------------------------------------------------------------- #
def make_adb(adb_path):
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import adb_helper
    except Exception as e:
        sys.exit(f"[X] Gagal memuat adb_helper.py: {e}")
    path = adb_helper.find_adb(adb_path)
    if not path:
        sys.exit("[X] adb tidak ditemukan. Install: winget install Google.PlatformTools")
    a = adb_helper.Adb(path)
    devs = a.devices()
    ready = [s for s, st in devs if st == "device"]
    unauth = [s for s, st in devs if st == "unauthorized"]
    if not ready:
        msg = "[X] Tidak ada perangkat siap."
        if unauth:
            msg += " Ada perangkat 'unauthorized' — buka HP & ketuk 'Allow USB debugging'."
        else:
            msg += " Sambungkan HP + aktifkan USB debugging."
        sys.exit(msg)
    a.serial = ready[0]
    info = a.device_info()
    print(f"[*] adb: {os.path.basename(path)} | Perangkat: "
          f"{info.get('brand')} {info.get('model')} (Android {info.get('android')})")
    return a


# --------------------------------------------------------------------------- #
# CLI + mode interaktif
# --------------------------------------------------------------------------- #
def parse_date(s: str) -> date:
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise argparse.ArgumentTypeError(f"Tanggal tidak valid: {s} (pakai YYYY-MM-DD)")


def interactive():
    print("=== WhatsApp Chat Extractor (mode interaktif) ===")
    conn = input("Pakai mode connected (tarik dari HP via adb)? [y/N]: ").strip().lower()
    if conn == "y":
        inp = None
    else:
        inp = input("Path file .zip / .txt / folder hasil Export Chat: ").strip().strip('"')
    s = input("Tanggal awal (YYYY-MM-DD): ").strip()
    e = input("Tanggal akhir (YYYY-MM-DD): ").strip()
    g = input("Nama group (kosongkan = deteksi otomatis): ").strip()
    o = input("Folder output (kosongkan = folder saat ini): ").strip() or "."
    return (conn == "y"), inp, parse_date(s), parse_date(e), (g or None), o


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    ap = argparse.ArgumentParser(description="Ekstrak chat WhatsApp dari hasil Export Chat.")
    ap.add_argument("--input", "-i", help="File .zip / .txt atau folder hasil Export Chat")
    ap.add_argument("--start", "-s", type=parse_date, help="Tanggal awal (YYYY-MM-DD)")
    ap.add_argument("--end", "-e", type=parse_date, help="Tanggal akhir (YYYY-MM-DD)")
    ap.add_argument("--group", "-g", default=None, help="Nama group (default: deteksi otomatis)")
    ap.add_argument("--out", "-o", default=".", help="Folder output induk (default: folder saat ini)")
    ap.add_argument("--dateformat", choices=["auto", "dmy", "mdy"], default="auto")
    ap.add_argument("--media", default="images,documents,audio,video,other",
                    help="Tipe media disalin (images,documents,audio,video,other)")
    # connected / adb
    ap.add_argument("--connected", "-c", action="store_true",
                    help="Aktifkan mode adb (cari export di HP + lengkapi media dari HP)")
    ap.add_argument("--adb-path", default=None, help="Path adb.exe (bila tak auto-terdeteksi)")
    ap.add_argument("--no-complete-media", action="store_true",
                    help="Jangan melengkapi media yang hilang via adb")
    ap.add_argument("--pull-period-media", action="store_true",
                    help="Tarik SEMUA media WhatsApp di HP dalam periode (lintas chat, bukan per-group)")
    ap.add_argument("--adb-check", action="store_true", help="Cek koneksi adb lalu keluar")
    args = ap.parse_args(argv)

    # --adb-check: hanya laporkan status
    if args.adb_check:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import adb_helper
        st = adb_helper.quick_status(args.adb_path)
        if not st["ok"]:
            sys.exit(f"[X] {st['reason']}. Install: winget install Google.PlatformTools")
        print(f"adb        : {st['adb']}")
        print(f"devices    : {st['devices']}")
        if st["ready"]:
            print(f"siap       : {st['ready']}")
            print(f"info       : {st['info']}")
        if st["unauthorized"]:
            print(f"[!] unauthorized: {st['unauthorized']} — ketuk 'Allow USB debugging' di HP.")
        return

    media_types = {x.strip().lower() for x in args.media.split(",") if x.strip()}

    # Mode interaktif bila dijalankan tanpa argumen sama sekali
    if len(sys.argv) == 1:
        connected, inp, start, end, group, out = interactive()
        adb = make_adb(None) if connected else None
        return run(inp, start, end, group, out, "auto", media_types,
                   adb=adb, complete_media=True, pull_period_media=False)

    if not args.start or not args.end:
        ap.error("--start dan --end wajib diisi.")
    if args.start > args.end:
        ap.error("Tanggal awal tidak boleh setelah tanggal akhir.")
    if not args.connected and not args.input:
        ap.error("Beri --input, atau pakai --connected untuk menarik export dari HP.")

    adb = make_adb(args.adb_path) if args.connected else None
    run(args.input, args.start, args.end, args.group, args.out, args.dateformat,
        media_types, adb=adb, complete_media=(not args.no_complete_media),
        pull_period_media=args.pull_period_media)


if __name__ == "__main__":
    main()

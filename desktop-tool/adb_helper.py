# -*- coding: utf-8 -*-
"""
adb_helper.py — lapisan tipis di atas `adb` untuk mode "connected".

Dipakai oleh whatsapp_extract.py agar bisa:
  * mendeteksi adb.exe & perangkat otomatis,
  * mencari + menarik file hasil Export Chat dari HP,
  * menarik file media WhatsApp langsung dari HP berdasarkan nama
    (folder /sdcard/Android/media/com.whatsapp/... yang dapat diakses TANPA root).

Tidak butuh library eksternal.
"""

from __future__ import annotations

import glob
import os
import re
import subprocess
from shutil import which

WA_MEDIA_ROOT = "/sdcard/Android/media/com.whatsapp/WhatsApp/Media"
# Lokasi umum tempat hasil "Export Chat" tersimpan bila di-save ke penyimpanan HP
EXPORT_SEARCH_DIRS = [
    "/sdcard/Download",
    "/sdcard/Documents",
    "/sdcard/Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Documents",
    "/sdcard",
]


class AdbError(RuntimeError):
    pass


def find_adb(explicit: str | None = None) -> str | None:
    """Cari adb.exe: argumen eksplisit -> PATH -> instalasi winget -> lokasi umum."""
    cands: list[str] = []
    if explicit:
        cands.append(explicit)
    onpath = which("adb")
    if onpath:
        cands.append(onpath)
    la = os.environ.get("LOCALAPPDATA", "")
    if la:
        cands += glob.glob(os.path.join(
            la, "Microsoft", "WinGet", "Packages",
            "Google.PlatformTools*", "platform-tools", "adb.exe"))
        cands.append(os.path.join(la, "Android", "Sdk", "platform-tools", "adb.exe"))
        cands.append(os.path.join(la, "Microsoft", "WindowsApps", "adb.exe"))
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


class Adb:
    def __init__(self, adb_path: str, serial: str | None = None):
        self.adb = adb_path
        self.serial = serial

    # -- primitif ---------------------------------------------------------- #
    def _base(self) -> list[str]:
        b = [self.adb]
        if self.serial:
            b += ["-s", self.serial]
        return b

    def run(self, *args: str, timeout: int = 120) -> subprocess.CompletedProcess:
        return subprocess.run(
            self._base() + list(args),
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout)

    def shell(self, cmd: str, timeout: int = 120) -> str:
        cp = self.run("shell", cmd, timeout=timeout)
        return cp.stdout

    # -- perangkat --------------------------------------------------------- #
    def devices(self) -> list[tuple[str, str]]:
        cp = self.run("devices")
        out = []
        for line in cp.stdout.splitlines()[1:]:
            line = line.strip()
            if not line or "\t" not in line:
                continue
            serial, state = line.split("\t", 1)
            out.append((serial.strip(), state.strip()))
        return out

    def getprop(self, key: str) -> str:
        return self.shell(f"getprop {key}").strip()

    def device_info(self) -> dict:
        return {
            "brand": self.getprop("ro.product.brand"),
            "model": self.getprop("ro.product.model"),
            "android": self.getprop("ro.build.version.release"),
            "sdk": self.getprop("ro.build.version.sdk"),
        }

    # -- file -------------------------------------------------------------- #
    def pull(self, remote: str, local: str, timeout: int = 600) -> bool:
        os.makedirs(os.path.dirname(os.path.abspath(local)), exist_ok=True)
        cp = self.run("pull", remote, local, timeout=timeout)
        return cp.returncode == 0 and os.path.exists(local)

    def find_exports(self) -> list[dict]:
        """Cari file hasil Export Chat (*.txt / *.zip berpola 'WhatsApp Chat')."""
        # -newer tidak dipakai; ambil daftar + ukuran, urutkan by mtime via stat
        dirs = " ".join(f"'{d}'" for d in EXPORT_SEARCH_DIRS)
        # cari file txt/zip yang namanya mengandung 'chat' (case-insensitive)
        cmd = (f"find {dirs} -maxdepth 3 -type f "
               f"\\( -iname '*whatsapp*chat*' -o -iname '_chat*' \\) "
               f"\\( -iname '*.txt' -o -iname '*.zip' \\) 2>/dev/null")
        out = self.shell(cmd, timeout=60)
        paths = [p.strip() for p in out.splitlines() if p.strip()]
        # de-dup (karena /sdcard overlap dgn subdir)
        seen, uniq = set(), []
        for p in paths:
            if p not in seen:
                seen.add(p)
                uniq.append(p)
        results = []
        for p in uniq:
            # ambil ukuran & mtime (epoch) via stat toybox
            st = self.shell(f"stat -c '%s|%Y' '{p}' 2>/dev/null").strip()
            size, mtime = 0, 0
            if "|" in st:
                s, m = st.split("|", 1)
                size = int(s) if s.isdigit() else 0
                mtime = int(m) if m.isdigit() else 0
            results.append({"path": p, "size": size, "mtime": mtime})
        results.sort(key=lambda r: r["mtime"], reverse=True)
        return results

    def build_media_index(self) -> dict[str, str]:
        """Peta basename(lower) -> path remote untuk seluruh media WhatsApp di HP."""
        cmd = f"find '{WA_MEDIA_ROOT}' -type f 2>/dev/null"
        out = self.shell(cmd, timeout=180)
        idx: dict[str, str] = {}
        for line in out.splitlines():
            p = line.strip()
            if not p:
                continue
            idx.setdefault(os.path.basename(p).lower(), p)
        return idx


def quick_status(adb_path: str | None = None) -> dict:
    """Ringkasan cepat untuk perintah --adb-check."""
    path = find_adb(adb_path)
    if not path:
        return {"ok": False, "reason": "adb tidak ditemukan"}
    a = Adb(path)
    devs = a.devices()
    ready = [s for s, st in devs if st == "device"]
    unauth = [s for s, st in devs if st == "unauthorized"]
    info = {}
    if ready:
        a.serial = ready[0]
        info = a.device_info()
    return {"ok": True, "adb": path, "devices": devs,
            "ready": ready, "unauthorized": unauth, "info": info}

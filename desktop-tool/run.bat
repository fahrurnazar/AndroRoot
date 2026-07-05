@echo off
REM ============================================================
REM  WhatsApp Chat Extractor - launcher interaktif
REM  Double-click file ini, lalu ikuti pertanyaannya.
REM ============================================================
chcp 65001 >nul
setlocal

REM Pastikan Python (launcher 'py') tersedia
where py >nul 2>&1
if errorlevel 1 (
  echo [X] Python tidak ditemukan. Install dari https://www.python.org/downloads/
  echo     Saat install, centang "Add Python to PATH".
  pause
  exit /b 1
)

REM Jalankan. Tanpa argumen -> mode interaktif. Dengan argumen -> diteruskan.
py "%~dp0whatsapp_extract.py" %*

echo.
pause
endlocal

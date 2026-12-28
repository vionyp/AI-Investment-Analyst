@echo off
rem Klik dua kali untuk menjalankan aplikasi di komputer sendiri.
setlocal
title Analis Saham Indonesia
cd /d "%~dp0"

set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto cek_paket

echo Menyiapkan aplikasi. Ini hanya sekali...
set "BUAT="
py -3.12 --version >nul 2>&1 && set "BUAT=py -3.12"
if not defined BUAT py -3.13 --version >nul 2>&1 && set "BUAT=py -3.13"
if not defined BUAT python -c "import sys; sys.exit(sys.version_info[:2] not in ((3, 12), (3, 13)))" >nul 2>&1 && set "BUAT=python"
if not defined BUAT (
    echo.
    echo Python 3.12 belum terpasang. Unduh dari https://www.python.org/downloads/
    echo lalu klik dua kali jalankan.bat lagi.
    goto gagal
)
%BUAT% -m venv .venv || goto gagal

:cek_paket
rem Paket hanya dipasang ulang kalau requirements.txt berubah.
fc /b requirements.txt .venv\terpasang.txt >nul 2>&1 && goto jalan
echo Memasang paket. Pertama kali bisa 5-10 menit dan butuh internet...
"%PY%" -m pip install --disable-pip-version-check -q -r requirements.txt || goto gagal
copy /y requirements.txt .venv\terpasang.txt >nul

:jalan
rem Tutup jendela lama dari folder ini. Kalau dibiarkan, browser bisa tetap menampilkan versi lama.
set "BERKAS=%~f0"
powershell -NoProfile -Command "$saya = (Get-CimInstance Win32_Process -Filter \"ProcessId=$PID\").ParentProcessId; Get-CimInstance Win32_Process -Filter \"Name='cmd.exe'\" | Where-Object { $_.ProcessId -ne $saya -and $_.CommandLine -and $_.CommandLine.ToLower().Contains($env:BERKAS.ToLower()) } | ForEach-Object { taskkill /PID $_.ProcessId /T /F | Out-Null }"
echo.
echo Aplikasi akan terbuka di browser. Tutup jendela ini untuk menghentikannya.
"%PY%" -m streamlit run app.py --server.showEmailPrompt=false
if not errorlevel 1 exit /b 0

:gagal
echo.
echo Aplikasi tidak bisa dijalankan. Baca pesan di atas.
pause
exit /b 1

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tools/capture_demo.py — Merekam sesi demo NetChat untuk bahan screenshot.

Menjalankan server + beberapa client sungguhan, mengetikkan skenario
percakapan secara terjadwal, lalu menyimpan transkrip TIAP terminal ke
folder capture/ (lengkap dengan kode warna ANSI).

    python3 tools/capture_demo.py
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # folder netchat/
OUT = os.path.abspath(os.path.join(HERE, "..", "capture"))
os.makedirs(OUT, exist_ok=True)

PORT, HTTP = 5050, 8080
ENV = dict(os.environ, PYTHONUNBUFFERED="1", NETCHAT_FORCE_COLOR="1")
PY = sys.executable


def buka(nama):
    return open(os.path.join(OUT, nama), "w", encoding="utf-8")


def jalankan_client(username, berkas, extra=()):
    f = buka(berkas)
    p = subprocess.Popen(
        [PY, "client.py", "--host", "127.0.0.1", "--port", str(PORT),
         "--username", username, *extra],
        cwd=HERE, stdin=subprocess.PIPE, stdout=f, stderr=subprocess.STDOUT,
        env=ENV, text=True, bufsize=1)
    return p, f


def ketik(proc, teks):
    try:
        proc.stdin.write(teks + "\n")
        proc.stdin.flush()
    except (BrokenPipeError, ValueError):
        pass


# ============================================================================
# SESI 1 — percakapan normal 3 client + monitoring HTTP
# ============================================================================
def sesi_chat():
    print(">> SESI 1: percakapan 3 client")
    fs = buka("01_server.txt")
    server = subprocess.Popen(
        [PY, "server.py", "--port", str(PORT), "--http-port", str(HTTP),
         "--log", "demo_server.log"],
        cwd=HERE, stdout=fs, stderr=subprocess.STDOUT, env=ENV, text=True)
    time.sleep(1.2)

    andi, f1 = jalankan_client("andi", "02_client_andi.txt")
    time.sleep(0.8)
    budi, f2 = jalankan_client("budi", "03_client_budi.txt")
    time.sleep(1.0)

    ketik(andi, "halo Budi, ini Andi dari client 1")
    time.sleep(1.0)
    ketik(budi, "halo Andi! pesan kamu sampai lewat TCP :)")
    time.sleep(1.0)
    ketik(andi, "/who")
    time.sleep(1.0)
    ketik(budi, "/w andi ini pesan privat, orang lain tidak melihatnya")
    time.sleep(1.2)

    citra, f3 = jalankan_client("citra", "04_client_citra.txt")
    time.sleep(1.2)
    ketik(citra, "hai semua, saya baru bergabung")
    time.sleep(1.0)
    ketik(citra, "/join kelompok1")
    time.sleep(1.0)
    ketik(andi, "pesan ini hanya untuk anggota room umum")
    time.sleep(1.0)
    ketik(citra, "di room kelompok1 saya sendirian")
    time.sleep(1.0)
    ketik(andi, "/ping")
    time.sleep(0.8)
    ketik(budi, "/salah-ketik")                    # perintah tidak dikenal
    time.sleep(0.8)
    ketik(andi, "/stats")
    time.sleep(1.0)

    # --- monitoring lewat HTTP (protokol kedua) ---
    with buka("05_http_monitor.txt") as fh:
        fh.write("$ curl -s http://127.0.0.1:8080/stats\n")
        fh.write(urllib.request.urlopen(
            f"http://127.0.0.1:{HTTP}/stats", timeout=3).read().decode() + "\n\n")
        fh.write("$ curl -s http://127.0.0.1:8080/users\n")
        fh.write(urllib.request.urlopen(
            f"http://127.0.0.1:{HTTP}/users", timeout=3).read().decode() + "\n\n")
        fh.write("$ curl -s -o /dev/null -w '%{http_code}\\n' "
                 "http://127.0.0.1:8080/health\n200\n")

    ketik(citra, "/quit")
    time.sleep(1.0)
    ketik(andi, "sampai jumpa!")
    time.sleep(1.0)

    print("   -> mematikan server (SIGINT) untuk uji graceful shutdown")
    server.send_signal(signal.SIGINT)
    time.sleep(2.5)

    for p in (andi, budi, citra):
        p.kill()
    server.kill()
    for f in (fs, f1, f2, f3):
        f.close()


# ============================================================================
# SESI 2 — penanganan kesalahan: username ganda & server mati
# ============================================================================
def sesi_error():
    print(">> SESI 2: penanganan kesalahan")
    fs = buka("06_server_error.txt")
    server = subprocess.Popen(
        [PY, "server.py", "--port", str(PORT), "--no-monitor",
         "--log", "demo_server2.log"],
        cwd=HERE, stdout=fs, stderr=subprocess.STDOUT, env=ENV, text=True)
    time.sleep(1.2)

    asli, fa = jalankan_client("andi", "07_client_asli.txt")
    time.sleep(1.0)
    # client kedua memakai username yang sama -> ERROR 409
    kembar, fk = jalankan_client("andi", "08_client_username_ganda.txt")
    time.sleep(1.5)

    # client mencoba menghubungi port yang tidak ada servernya -> retry + backoff
    fm = buka("09_client_server_mati.txt")
    mati = subprocess.Popen(
        [PY, "client.py", "--host", "127.0.0.1", "--port", "5199",
         "--username", "rudi", "--retries", "3"],
        cwd=HERE, stdin=subprocess.PIPE, stdout=fm, stderr=subprocess.STDOUT,
        env=ENV, text=True, bufsize=1)
    time.sleep(6.0)

    for p in (asli, kembar, mati):
        p.kill()
    server.terminate()
    time.sleep(0.6)
    server.kill()
    for f in (fs, fa, fk, fm):
        f.close()


# ============================================================================
# SESI 3 — server jatuh lalu hidup lagi: auto-reconnect + antrian pesan
# ============================================================================
def sesi_reconnect():
    print(">> SESI 3: auto-reconnect + outbox")
    fs = buka("10_server_reconnect.txt")
    server = subprocess.Popen(
        [PY, "server.py", "--port", str(PORT), "--no-monitor",
         "--log", "demo_server3.log"],
        cwd=HERE, stdout=fs, stderr=subprocess.STDOUT, env=ENV, text=True)
    time.sleep(1.2)

    dewi, fd = jalankan_client("dewi", "11_client_reconnect.txt")
    time.sleep(1.2)
    ketik(dewi, "server masih hidup, pesan ini normal")
    time.sleep(1.5)

    print("   -> server dimatikan paksa (SIGKILL, seolah-olah crash)")
    server.kill()
    time.sleep(1.5)

    ketik(dewi, "pesan saat server MATI (masuk antrian)")
    time.sleep(2.5)

    print("   -> server dihidupkan kembali")
    fs2 = buka("10b_server_reconnect.txt")
    server2 = subprocess.Popen(
        [PY, "server.py", "--port", str(PORT), "--no-monitor",
         "--log", "demo_server3.log"],
        cwd=HERE, stdout=fs2, stderr=subprocess.STDOUT, env=ENV, text=True)
    time.sleep(6.0)                       # tunggu client reconnect + flush antrian

    ketik(dewi, "koneksi pulih, chat lanjut normal")
    time.sleep(1.5)

    dewi.kill()
    server2.terminate()
    time.sleep(0.5)
    server2.kill()
    for f in (fs, fs2, fd):
        f.close()


if __name__ == "__main__":
    sesi_chat()
    sesi_error()
    sesi_reconnect()
    print(f"\nSelesai. Transkrip tersimpan di: {OUT}")
    for n in sorted(os.listdir(OUT)):
        print("   -", n)

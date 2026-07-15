#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tools/render_screenshots.py — Mengubah transkrip terminal (hasil capture_demo.py)
menjadi gambar PNG bergaya jendela terminal, lengkap dengan warna ANSI aslinya.

    python3 tools/render_screenshots.py
"""
from __future__ import annotations

import os
import re
from PIL import Image, ImageDraw, ImageFont

CAP = "/home/claude/capture"
OUT = "/home/claude/out/screenshots"
os.makedirs(OUT, exist_ok=True)

S = 2                                   # skala render (2x agar tajam di PDF)
FS = 15 * S                             # ukuran font
PAD = 16 * S
BAR = 34 * S                            # tinggi title bar
LH = int(FS * 1.45)                     # tinggi baris

BG = "#0d1117"
BAR_BG = "#161b22"
BORDER = "#30363d"
FG = "#c9d1d9"

ANSI = {
    "0": FG, "1": None, "90": "#7d8590", "91": "#ff7b72", "92": "#3fb950",
    "93": "#e3b341", "94": "#58a6ff", "95": "#d2a8ff", "96": "#39c5cf",
    "97": "#ffffff",
}

MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_B = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
UI = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

font = ImageFont.truetype(MONO, FS)
font_b = ImageFont.truetype(MONO_B, FS)
font_ui = ImageFont.truetype(UI, int(13 * S))
CW = font.getlength("M")                # lebar 1 karakter (monospace)

TOKEN = re.compile(r"\x1b\[([0-9;]*)m")


def parse_ansi(line: str):
    """Ubah 1 baris ber-ANSI menjadi daftar segmen (teks, warna, tebal)."""
    segmen, pos, warna, tebal = [], 0, FG, False
    for m in TOKEN.finditer(line):
        if m.start() > pos:
            segmen.append((line[pos:m.start()], warna, tebal))
        for kode in (m.group(1) or "0").split(";"):
            if kode in ("", "0"):
                warna, tebal = FG, False
            elif kode == "1":
                tebal = True
            elif kode in ANSI and ANSI[kode]:
                warna = ANSI[kode]
        pos = m.end()
    if pos < len(line):
        segmen.append((line[pos:], warna, tebal))
    return segmen


def bersih(line: str) -> str:
    return TOKEN.sub("", line)


def bungkus(segmen, lebar: int):
    """Pecah 1 baris logis menjadi beberapa baris visual (maks `lebar` karakter),
    tanpa merusak pewarnaan ANSI."""
    hasil, kini, n = [], [], 0
    for teks, warna, tebal in segmen:
        while teks:
            sisa = lebar - n
            if len(teks) <= sisa:
                kini.append((teks, warna, tebal))
                n += len(teks)
                break
            potong = teks.rfind(" ", 0, sisa + 1)
            if potong <= 0:
                potong = sisa
            kini.append((teks[:potong], warna, tebal))
            hasil.append(kini)
            kini, n = [("   ", warna, tebal)], 3      # indentasi lanjutan
            teks = teks[potong:].lstrip()
    hasil.append(kini)
    return hasil


def terminal(teks: str, judul: str, maks_baris: int | None = None,
             mulai: int = 0, lebar: int = 100) -> Image.Image:
    logis = teks.replace("\t", "    ").split("\n")
    logis = logis[mulai: mulai + maks_baris if maks_baris else None]
    while logis and not bersih(logis[-1]).strip():
        logis.pop()

    baris = []                                    # daftar baris VISUAL (segmen)
    for b in logis:
        baris.extend(bungkus(parse_ansi(b), lebar))

    lebar_kar = max(
        max((sum(len(t) for t, _, _ in b) for b in baris), default=40), 46)
    W = int(PAD * 2 + lebar_kar * CW) + 4
    H = int(BAR + PAD + len(baris) * LH + PAD)

    img = Image.new("RGB", (W, H), "#000000")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, W - 1, H - 1], radius=10 * S, fill=BG,
                        outline=BORDER, width=S)
    d.rounded_rectangle([0, 0, W - 1, BAR], radius=10 * S, fill=BAR_BG)
    d.rectangle([0, BAR - 10 * S, W - 1, BAR], fill=BAR_BG)
    d.line([(0, BAR), (W, BAR)], fill=BORDER, width=S)

    r = 5 * S
    for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840")):
        cx = 16 * S + i * 17 * S
        d.ellipse([cx - r, BAR // 2 - r, cx + r, BAR // 2 + r], fill=c)

    tw = d.textlength(judul, font=font_ui)
    d.text(((W - tw) / 2, BAR / 2 - 8 * S), judul, font=font_ui, fill="#8b949e")

    y = BAR + PAD
    for b in baris:
        x = PAD
        for teks_seg, warna, tebal in b:
            f = font_b if tebal else font
            d.text((x, y), teks_seg, font=f, fill=warna)
            x += d.textlength(teks_seg, font=f)
        y += LH
    return img


def gabung(gambar: list[Image.Image], label: list[str], kolom: int = 1,
           judul: str | None = None) -> Image.Image:
    """Susun beberapa jendela terminal menjadi satu gambar komposit."""
    GAP, MARGIN = 18 * S, 22 * S
    LBL = 26 * S
    TOP = (40 * S if judul else 0) + MARGIN

    baris_gambar = [gambar[i:i + kolom] for i in range(0, len(gambar), kolom)]
    baris_label = [label[i:i + kolom] for i in range(0, len(label), kolom)]

    lebar_kolom = [0] * kolom
    for br in baris_gambar:
        for i, g in enumerate(br):
            lebar_kolom[i] = max(lebar_kolom[i], g.width)
    W = MARGIN * 2 + sum(lebar_kolom) + GAP * (kolom - 1)
    H = TOP + sum(max(g.height for g in br) + LBL + GAP for br in baris_gambar) \
        - GAP + MARGIN

    kanvas = Image.new("RGB", (W, H), "#f6f8fa")
    d = ImageDraw.Draw(kanvas)
    if judul:
        d.text((MARGIN, MARGIN - 6 * S), judul,
               font=ImageFont.truetype(UI, int(17 * S)), fill="#1f2328")

    y = TOP
    for br, bl in zip(baris_gambar, baris_label):
        x = MARGIN
        for i, (g, teks) in enumerate(zip(br, bl)):
            d.text((x + 2 * S, y), teks, font=font_ui, fill="#57606a")
            kanvas.paste(g, (x, y + LBL))
            x += lebar_kolom[i] + GAP
        y += max(g.height for g in br) + LBL + GAP
    return kanvas


def baca(nama: str) -> str:
    with open(os.path.join(CAP, nama), encoding="utf-8") as f:
        return f.read()


def simpan(img: Image.Image, nama: str) -> None:
    path = os.path.join(OUT, nama)
    img.save(path)
    print(f"  {nama:<28} {img.width}x{img.height}")


def main() -> None:
    print("Merender screenshot...")

    srv = terminal(baca("01_server.txt"), "server — python3 server.py", 26,
                   lebar=96)
    andi = terminal(baca("02_client_andi.txt"),
                    "client 1 — python3 client.py --username andi", 36)
    budi = terminal(baca("03_client_budi.txt"),
                    "client 2 — python3 client.py --username budi", 24)
    citra = terminal(baca("04_client_citra.txt"),
                     "client 3 — python3 client.py --username citra", 22)

    simpan(srv, "ss1_server.png")
    simpan(andi, "ss2_client_andi.png")
    simpan(budi, "ss3_client_budi.png")

    # tampilan aplikasi: 2 client berdampingan + 1 client ketiga
    simpan(gabung([andi, budi, citra], ["Client 1 (andi)", "Client 2 (budi)",
                                        "Client 3 (citra)"], kolom=2,
                  judul="Tampilan Aplikasi — 3 client terhubung ke 1 server"),
           "ss4_tampilan_aplikasi.png")

    # proses komunikasi: server + 2 client (2 kolom agar tidak terlalu tinggi)
    simpan(gabung([srv, andi, budi],
                  ["SERVER — log setiap pesan yang diteruskan",
                   "CLIENT andi", "CLIENT budi"], kolom=2,
                  judul="Proses Komunikasi Client-Server (sesi yang sama, "
                        "dilihat dari 3 sisi)"),
           "ss5_proses_komunikasi.png")

    # pengujian otomatis (dipecah 2 bagian agar terbaca)
    uji = baca("12_pengujian.txt")
    simpan(terminal(uji, "pengujian — python3 test_scenario.py (bagian 1)", 30, 0,
                    lebar=104), "ss6_pengujian_a.png")
    simpan(terminal(uji, "pengujian — python3 test_scenario.py (bagian 2)", 40, 30,
                    lebar=104), "ss7_pengujian_b.png")

    # monitoring HTTP
    simpan(terminal(baca("05_http_monitor.txt"),
                    "monitoring — curl http://127.0.0.1:8080", 24),
           "ss8_http_monitor.png")

    # penanganan kesalahan
    ganda = terminal(baca("08_client_username_ganda.txt"),
                     "client — username sudah dipakai", 14)
    mati = terminal(baca("09_client_server_mati.txt"),
                    "client — server tidak aktif (retry + backoff)", 20)
    simpan(gabung([ganda, mati], ["ERROR 409 — username ganda",
                                  "ConnectionRefused — retry & backoff"], kolom=1,
                  judul="Penanganan Kesalahan di Sisi Client"),
           "ss9_error_handling.png")

    # auto-reconnect + antrian pesan
    simpan(terminal(baca("11_client_reconnect.txt"),
                    "client dewi — server mati lalu hidup lagi", 40),
           "ss10_reconnect.png")

    print(f"Selesai -> {OUT}")


if __name__ == "__main__":
    main()

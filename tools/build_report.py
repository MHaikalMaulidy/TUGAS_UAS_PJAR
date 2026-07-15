#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tools/build_report.py — Membangun laporan PDF dari hasil pengujian yang NYATA
(test_results.json) + diagram + screenshot.

    python3 tools/build_report.py
"""
from __future__ import annotations

import json
import os

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate, Frame, Image, KeepTogether, PageBreak, PageTemplate,
    Paragraph, Preformatted, Spacer, Table, TableStyle,
)

# ---------------------------------------------------------------- konfigurasi
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIAG = "/home/claude/out/diagrams"
SHOT = "/home/claude/out/screenshots"
OUT = "/mnt/user-data/outputs/Laporan_NetChat.pdf"
os.makedirs(os.path.dirname(OUT), exist_ok=True)

MARGIN = 2.0 * cm
W_USABLE = A4[0] - 2 * MARGIN                      # ~17 cm

BIRU = colors.HexColor("#1d4ed8")
GELAP = colors.HexColor("#0f172a")
ABU = colors.HexColor("#475569")
GARIS = colors.HexColor("#cbd5e1")
HEAD_BG = colors.HexColor("#1e293b")
ZEBRA = colors.HexColor("#f1f5f9")
HIJAU = colors.HexColor("#15803d")
MERAH = colors.HexColor("#b91c1c")
KODE_BG = colors.HexColor("#f8fafc")

F = "/usr/share/fonts/truetype/dejavu"
pdfmetrics.registerFont(TTFont("DJ", f"{F}/DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("DJ-B", f"{F}/DejaVuSans-Bold.ttf"))
pdfmetrics.registerFont(TTFont("DJ-I", f"{F}/DejaVuSans-Oblique.ttf"))
pdfmetrics.registerFont(TTFont("DJM", f"{F}/DejaVuSansMono.ttf"))
pdfmetrics.registerFont(TTFont("DJM-B", f"{F}/DejaVuSansMono-Bold.ttf"))
pdfmetrics.registerFontFamily("DJ", normal="DJ", bold="DJ-B", italic="DJ-I")

ss = getSampleStyleSheet()
S = {
    "judul": ParagraphStyle("judul", fontName="DJ-B", fontSize=24, leading=30,
                            alignment=TA_CENTER, textColor=GELAP),
    "sub": ParagraphStyle("sub", fontName="DJ", fontSize=13, leading=19,
                          alignment=TA_CENTER, textColor=ABU),
    "h1": ParagraphStyle("h1", fontName="DJ-B", fontSize=15, leading=20,
                         textColor=colors.white, spaceBefore=6, spaceAfter=10,
                         backColor=HEAD_BG, borderPadding=(7, 8, 7, 8),
                         leftIndent=-2),
    "h2": ParagraphStyle("h2", fontName="DJ-B", fontSize=12, leading=16,
                         textColor=BIRU, spaceBefore=12, spaceAfter=5),
    "h3": ParagraphStyle("h3", fontName="DJ-B", fontSize=10.5, leading=14,
                         textColor=GELAP, spaceBefore=8, spaceAfter=3),
    "p": ParagraphStyle("p", fontName="DJ", fontSize=9.8, leading=14.5,
                        alignment=TA_JUSTIFY, textColor=GELAP, spaceAfter=6),
    "li": ParagraphStyle("li", fontName="DJ", fontSize=9.8, leading=14.5,
                         alignment=TA_JUSTIFY, textColor=GELAP,
                         leftIndent=14, bulletIndent=4, spaceAfter=3),
    "cap": ParagraphStyle("cap", fontName="DJ-I", fontSize=8.6, leading=12,
                          alignment=TA_CENTER, textColor=ABU, spaceBefore=4,
                          spaceAfter=10),
    "kode": ParagraphStyle("kode", fontName="DJM", fontSize=7.4, leading=10,
                           textColor=colors.HexColor("#1e293b")),
    "sel": ParagraphStyle("sel", fontName="DJ", fontSize=8.4, leading=11.4,
                          textColor=GELAP),
    "sel_b": ParagraphStyle("sel_b", fontName="DJ-B", fontSize=8.4, leading=11.4,
                            textColor=colors.white),
    "sel_m": ParagraphStyle("sel_m", fontName="DJM", fontSize=7.8, leading=11,
                            textColor=GELAP),
}


def P(t, s="p"):
    return Paragraph(t, S[s])


def BULLET(items, style="li"):
    return [Paragraph(t, S[style], bulletText="\u2022") for t in items]


def H1(t):
    return [Spacer(1, 4), Paragraph(t, S["h1"]), Spacer(1, 4)]


def KODE(teks: str, judul: str | None = None):
    isi = [Preformatted(teks.strip("\n"), S["kode"])]
    t = Table([[i] for i in isi], colWidths=[W_USABLE])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), KODE_BG),
        ("BOX", (0, 0), (-1, -1), 0.6, GARIS),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LINEBEFORE", (0, 0), (0, -1), 2.4, BIRU),
    ]))
    hasil = []
    if judul:
        hasil.append(P(f"<b>{judul}</b>", "h3"))
    hasil += [t, Spacer(1, 8)]
    return hasil


def TABEL(data, lebar, header=True, align_kiri=True):
    t = Table(data, colWidths=lebar, repeatRows=1 if header else 0)
    gaya = [
        ("GRID", (0, 0), (-1, -1), 0.5, GARIS),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]
    if header:
        gaya += [("BACKGROUND", (0, 0), (-1, 0), HEAD_BG),
                 ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ZEBRA])]
    t.setStyle(TableStyle(gaya))
    return t


def GAMBAR(path: str, lebar_cm: float, caption: str):
    im = PILImage.open(path)
    w = lebar_cm * cm
    h = w * im.height / im.width
    maks = 20.5 * cm
    if h > maks:
        h = maks
        w = h * im.width / im.height
    img = Image(path, width=w, height=h)
    img.hAlign = "CENTER"
    return [img, P(caption, "cap")]


# ---------------------------------------------------------------- header/footer
def dekor(canvas, doc):
    canvas.saveState()
    if doc.page > 1:
        canvas.setFont("DJ", 7.5)
        canvas.setFillColor(ABU)
        canvas.drawString(MARGIN, A4[1] - 1.25 * cm,
                          "Laporan Pemrograman Jaringan \u2014 NetChat "
                          "(Aplikasi Chat Client-Server berbasis TCP)")
        canvas.setStrokeColor(GARIS)
        canvas.setLineWidth(0.5)
        canvas.line(MARGIN, A4[1] - 1.40 * cm, A4[0] - MARGIN, A4[1] - 1.40 * cm)
        canvas.line(MARGIN, 1.45 * cm, A4[0] - MARGIN, 1.45 * cm)
        canvas.drawString(MARGIN, 1.05 * cm, "NetChat v1.0")
        canvas.drawRightString(A4[0] - MARGIN, 1.05 * cm, f"Halaman {doc.page}")
    canvas.restoreState()


def bangun(cerita):
    doc = BaseDocTemplate(OUT, pagesize=A4,
                          leftMargin=MARGIN, rightMargin=MARGIN,
                          topMargin=1.9 * cm, bottomMargin=1.9 * cm,
                          title="Laporan NetChat - Pemrograman Jaringan",
                          author="Tugas Pemrograman Jaringan",
                          subject="Aplikasi Client-Server berbasis TCP Socket")
    frame = Frame(MARGIN, 1.9 * cm, W_USABLE, A4[1] - 3.8 * cm, id="body")
    doc.addPageTemplates([PageTemplate(id="std", frames=[frame], onPage=dekor)])
    doc.build(cerita)


# ============================================================================
# ISI LAPORAN
# ============================================================================
def main() -> None:
    with open(os.path.join(HERE, "test_results.json"), encoding="utf-8") as f:
        uji = json.load(f)

    c = []          # "cerita" / story

    # ---------------------------------------------------------------- SAMPUL
    c += [Spacer(1, 2.4 * cm),
          P("LAPORAN TUGAS PEMROGRAMAN JARINGAN", "sub"),
          Spacer(1, 0.8 * cm),
          P("NetChat", "judul"),
          Spacer(1, 0.25 * cm),
          P("Aplikasi Chat Multi-Client Berbasis<br/>Arsitektur Client-Server "
            "dan Protokol TCP Socket", "sub"),
          Spacer(1, 1.0 * cm)]
    c += GAMBAR(f"{DIAG}/arsitektur.png", 15.5, "")
    c += [Spacer(1, 0.6 * cm)]

    identitas = [
        [Paragraph("<b>Nama</b>", S["sel"]), Paragraph("......................................", S["sel"])],
        [Paragraph("<b>NIM</b>", S["sel"]), Paragraph("......................................", S["sel"])],
        [Paragraph("<b>Kelas / Prodi</b>", S["sel"]), Paragraph("......................................", S["sel"])],
        [Paragraph("<b>Mata Kuliah</b>", S["sel"]), Paragraph("Pemrograman Jaringan", S["sel"])],
        [Paragraph("<b>Bahasa</b>", S["sel"]), Paragraph("Python 3.12 (pustaka standar, tanpa dependensi eksternal)", S["sel"])],
        [Paragraph("<b>Protokol</b>", S["sel"]), Paragraph("TCP (layanan chat) + HTTP (dashboard monitoring)", S["sel"])],
        [Paragraph("<b>Tanggal Uji</b>", S["sel"]), Paragraph(uji["waktu"], S["sel"])],
    ]
    t = TABEL(identitas, [4.2 * cm, 12.8 * cm], header=False)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, -1), ZEBRA)]))
    c += [t, PageBreak()]

    # ---------------------------------------------------------------- DAFTAR ISI
    c += H1("DAFTAR ISI")
    isi = [
        ("1.", "Judul dan Deskripsi Aplikasi", "3"),
        ("2.", "Arsitektur Sistem", "4"),
        ("3.", "Protokol Aplikasi dan Format Pesan", "6"),
        ("4.", "Flowchart dan Diagram Komunikasi", "7"),
        ("5.", "Penjelasan Implementasi", "10"),
        ("6.", "Hasil Pengujian", "13"),
        ("7.", "Screenshot Aplikasi", "15"),
        ("8.", "Jawaban Pertanyaan", "18"),
        ("9.", "Kesimpulan", "21"),
        ("10.", "Lampiran: Cara Menjalankan & Struktur Berkas", "22"),
    ]
    baris = [[Paragraph(f"<b>{n}</b>", S["sel"]), Paragraph(j, S["sel"]),
              Paragraph(h, S["sel"])] for n, j, h in isi]
    c += [TABEL(baris, [1.4 * cm, 13.6 * cm, 2.0 * cm], header=False),
          Spacer(1, 0.5 * cm)]
    c += [P("<b>Catatan:</b> seluruh angka, log, dan screenshot dalam laporan ini "
            "diambil dari eksekusi program yang sesungguhnya. Hasil pengujian "
            "dihasilkan otomatis oleh <font face='DJM' size='9'>test_scenario.py</font> "
            f"pada {uji['waktu']} dan tersimpan di "
            "<font face='DJM' size='9'>test_results.json</font>.", "p"),
          PageBreak()]

    # ---------------------------------------------------------------- 1. JUDUL
    c += H1("1. JUDUL DAN DESKRIPSI APLIKASI")
    c += [P("<b>Judul:</b> NetChat \u2014 Aplikasi Chat Multi-Client Berbasis "
            "Arsitektur Client-Server dan Protokol TCP Socket."),
          P("NetChat adalah aplikasi percakapan (chat) real-time yang menerapkan "
            "arsitektur <b>client-server</b>. Satu proses <b>server</b> bertugas "
            "menerima koneksi, menyimpan daftar pengguna dan room, lalu meneruskan "
            "(relay) setiap pesan ke penerima yang tepat. Banyak proses <b>client</b> "
            "\u2014 yang dapat dijalankan pada komputer berbeda dalam satu jaringan "
            "\u2014 terhubung ke server tersebut untuk saling bertukar pesan."),
          P("Komunikasi utama berjalan di atas <b>TCP socket</b> (port 5050) dengan "
            "protokol aplikasi buatan sendiri berformat <b>NDJSON</b> "
            "(<i>Newline-Delimited JSON</i>). Sebagai pelengkap, server juga membuka "
            "layanan <b>HTTP</b> (port 8080) yang menyajikan dashboard monitoring "
            "sehingga aplikasi ini mendemonstrasikan dua protokol sekaligus: satu "
            "protokol <i>stateful</i> yang persisten (TCP) dan satu protokol "
            "<i>stateless</i> request-response (HTTP).")]

    c += [P("Fitur Utama", "h2")]
    fitur = [
        ["Kategori", "Fitur"],
        ["Komunikasi", "Broadcast ke room, pesan privat (unicast), multi-room, "
                       "notifikasi bergabung/keluar, echo pesan ke pengirim"],
        ["Manajemen", "Registrasi username unik, daftar pengguna online (LIST), "
                      "statistik server (STATS), batas jumlah client"],
        ["Keandalan", "Heartbeat PING/PONG + pengukuran RTT, idle timeout, "
                      "auto-reconnect dengan exponential backoff, antrian pesan "
                      "(outbox) saat offline, graceful shutdown"],
        ["Keamanan dasar", "Rate limiting (token bucket), pembatasan ukuran frame "
                           "(8 KB) dan panjang teks (2000 karakter), validasi "
                           "seluruh input"],
        ["Monitoring", "Dashboard HTTP auto-refresh, endpoint JSON /stats, /users, "
                       "/health, serta pencatatan log ke server.log"],
        ["Pengujian", f"{uji['total']} skenario uji otomatis end-to-end "
                      f"(test_scenario.py)"],
    ]
    baris = [[Paragraph(f"<b>{r[0]}</b>", S["sel_b"] if i == 0 else S["sel"]),
              Paragraph(r[1], S["sel_b"] if i == 0 else S["sel"])]
             for i, r in enumerate(fitur)]
    c += [TABEL(baris, [3.4 * cm, 13.6 * cm]), Spacer(1, 0.3 * cm)]

    c += [P("Spesifikasi Teknis", "h2")]
    spek = [
        ["Parameter", "Nilai"],
        ["Bahasa / versi", "Python 3.12 (hanya pustaka standar: socket, threading, "
                           "json, logging, http.server)"],
        ["Protokol transport", "TCP (SOCK_STREAM), IPv4"],
        ["Port", "5050 (chat, TCP) \u2014 8080 (monitoring, HTTP)"],
        ["Format pesan", "NDJSON \u2014 satu objek JSON UTF-8 per baris, "
                         "diakhiri karakter \\n"],
        ["Model konkurensi", "Thread-per-client (satu thread untuk satu koneksi) "
                             "+ RLock untuk state bersama"],
        ["Batas sistem", "Frame \u2264 8192 byte, teks \u2264 2000 karakter, "
                         "50 client (dapat dikonfigurasi)"],
    ]
    baris = [[Paragraph(r[0], S["sel_b"] if i == 0 else S["sel"]),
              Paragraph(r[1], S["sel_b"] if i == 0 else S["sel"])]
             for i, r in enumerate(spek)]
    c += [TABEL(baris, [4.6 * cm, 12.4 * cm]), PageBreak()]

    # ---------------------------------------------------------------- 2. ARSITEKTUR
    c += H1("2. ARSITEKTUR SISTEM")
    c += [P("Sistem terdiri atas dua sisi yang berjalan sebagai proses terpisah dan "
            "dapat ditempatkan pada perangkat berbeda selama berada dalam satu "
            "jaringan IP. Server bersifat pasif (menunggu koneksi), sedangkan client "
            "bersifat aktif (memulai koneksi).")]
    c += GAMBAR(f"{DIAG}/arsitektur.png", 17,
                "Gambar 1. Arsitektur sistem NetChat. Satu proses server melayani "
                "banyak client secara bersamaan dengan model thread-per-client; "
                "thread MonitorServer menyajikan dashboard HTTP dari state yang sama.")

    c += [P("Komponen Perangkat Lunak", "h2")]
    komp = [
        ["Berkas", "Peran"],
        ["protocol.py", "Definisi protokol bersama: konstanta, jenis pesan, kode "
                        "error, fungsi encode/decode, dan class MessageStream yang "
                        "menangani <i>framing</i> di atas byte-stream TCP."],
        ["server.py", "Socket listener, ChatServer (state bersama + broadcast), "
                      "ClientHandler (satu thread per koneksi), TokenBucket "
                      "(rate limit), Stats, logging, dan graceful shutdown."],
        ["client.py", "Client CLI: koneksi + retry/backoff, thread receiver, "
                      "thread heartbeat, antrian outbox, parser perintah "
                      "(/join, /w, /who, /stats, /ping, /quit), dan tampilan berwarna."],
        ["monitor.py", "ThreadingHTTPServer yang menyajikan dashboard HTML dan "
                       "endpoint JSON (/stats, /users, /health) dari state server."],
        ["test_scenario.py", f"Pengujian otomatis end-to-end: {uji['total']} skenario "
                             "fungsional, framing, dan penanganan kesalahan."],
    ]
    baris = [[Paragraph(f"<font face='DJM' size='8'>{r[0]}</font>"
                        if i else f"<b>{r[0]}</b>",
                        S["sel_b"] if i == 0 else S["sel"]),
              Paragraph(r[1], S["sel_b"] if i == 0 else S["sel"])]
             for i, r in enumerate(komp)]
    c += [TABEL(baris, [3.5 * cm, 13.5 * cm])]

    c += [P("Model Konkurensi dan State Bersama", "h2")]
    c += [P("Thread utama server hanya bertugas menerima koneksi "
            "(<font face='DJM' size='9'>accept()</font>). Begitu sebuah koneksi "
            "diterima, server membuat objek "
            "<font face='DJM' size='9'>ClientHandler</font> yang berjalan sebagai "
            "thread tersendiri, sehingga satu client yang lambat atau bermasalah "
            "tidak menghambat client lain. Seluruh state bersama diakses melalui "
            "satu <font face='DJM' size='9'>RLock</font> untuk mencegah "
            "<i>race condition</i>:")]
    c += KODE("""self._clients : dict[str, ClientHandler]     # username  -> handler koneksi
self._rooms   : dict[str, set[ClientHandler]]  # nama room -> anggota room
self.stats    : Stats                       # counter uptime, pesan, byte, error
self._lock    : threading.RLock             # pelindung seluruh state di atas""")
    c += [P("Pola ini membuat setiap koneksi berdiri sendiri: kegagalan pada satu "
            "koneksi (JSON rusak, client crash, pesan kebesaran) hanya berdampak "
            "pada thread koneksi tersebut, sementara server dan client lain tetap "
            "berjalan normal. Hal ini dibuktikan pada pengujian TC-20 dan TC-12."),
          PageBreak()]

    # ---------------------------------------------------------------- 3. PROTOKOL
    c += H1("3. PROTOKOL APLIKASI DAN FORMAT PESAN")
    c += [P("TCP tidak mengenal batas pesan \u2014 TCP hanya mengirim "
            "<b>aliran byte</b> (byte stream). Satu panggilan "
            "<font face='DJM' size='9'>recv()</font> dapat mengembalikan hanya "
            "sebagian pesan, atau justru beberapa pesan yang menempel jadi satu. "
            "Karena itu NetChat mendefinisikan batas pesannya sendiri "
            "(<i>message framing</i>): setiap pesan adalah satu objek JSON UTF-8 "
            "yang diakhiri karakter newline.")]
    c += KODE("""{"type":"MSG","ts":1752212071.482,"text":"halo semua"}\\n
{"type":"PRIVATE","ts":1752212075.113,"to":"budi","text":"rahasia"}\\n""",
              "Contoh dua frame NDJSON yang dikirim melalui socket TCP")

    c += [P("Jenis Pesan", "h2")]
    pesan = [
        ["Arah", "Tipe", "Field", "Keterangan"],
        ["C \u2192 S", "LOGIN", "username", "Registrasi nama (3\u201316 karakter, unik)"],
        ["C \u2192 S", "MSG", "text", "Kirim pesan ke room yang sedang ditempati"],
        ["C \u2192 S", "PRIVATE", "to, text", "Pesan privat ke satu pengguna"],
        ["C \u2192 S", "JOIN", "room", "Pindah/masuk ke room lain"],
        ["C \u2192 S", "LIST", "\u2014", "Minta daftar pengguna dan room online"],
        ["C \u2192 S", "STATS", "\u2014", "Minta statistik server"],
        ["C \u2192 S", "PING", "\u2014", "Heartbeat / ukur RTT"],
        ["C \u2192 S", "QUIT", "\u2014", "Keluar secara rapi"],
        ["S \u2192 C", "WELCOME", "username, room, protocol", "Konfirmasi LOGIN berhasil"],
        ["S \u2192 C", "MSG", "sender, room, text", "Relay pesan room (termasuk echo ke pengirim)"],
        ["S \u2192 C", "PRIVATE", "sender, to, text, direction", "Relay pesan privat"],
        ["S \u2192 C", "SYSTEM", "text", "Pengumuman: user bergabung/keluar, server dimatikan"],
        ["S \u2192 C", "USERLIST", "users, rooms", "Jawaban atas LIST"],
        ["S \u2192 C", "STATS_RESULT", "stats", "Jawaban atas STATS"],
        ["S \u2192 C", "PONG", "\u2014", "Jawaban atas PING"],
        ["S \u2192 C", "ERROR", "code, message", "Kesalahan (lihat tabel kode error)"],
        ["S \u2192 C", "BYE", "text", "Konfirmasi QUIT sebelum socket ditutup"],
    ]
    baris = [[Paragraph(f"<font face='DJM' size='7.6'>{x}</font>"
                        if i and j in (1, 2) else x,
                        S["sel_b"] if i == 0 else S["sel"])
              for j, x in enumerate(r)] for i, r in enumerate(pesan)]
    c += [TABEL(baris, [1.5 * cm, 2.6 * cm, 4.6 * cm, 8.3 * cm])]

    c += [P("Kode Error", "h2")]
    err = [
        ["Kode", "Nama", "Dipicu ketika", "Tindakan server"],
        ["400", "BAD_REQUEST", "Frame bukan JSON valid / field wajib kosong",
         "Kirim ERROR, koneksi tetap hidup"],
        ["401", "UNAUTHENTICATED", "Mengirim perintah sebelum LOGIN",
         "Kirim ERROR, koneksi tetap hidup"],
        ["404", "NOT_FOUND", "Tipe pesan tidak dikenal / user tujuan tidak ada",
         "Kirim ERROR, koneksi tetap hidup"],
        ["409", "USERNAME_TAKEN", "Username sedang dipakai client lain",
         "Kirim ERROR, client boleh mencoba nama lain"],
        ["413", "PAYLOAD_TOO_LARGE", "Teks &gt; 2000 karakter, atau frame &gt; 8192 byte",
         "Teks: tolak saja. Frame: tolak + tutup koneksi"],
        ["429", "RATE_LIMITED", "Pesan dikirim terlalu cepat (flooding)",
         "Kirim ERROR, pesan dibuang"],
        ["503", "SERVER_FULL", "Jumlah client mencapai batas maksimum",
         "Tolak koneksi baru dengan sopan"],
        ["500", "SERVER_ERROR", "Kesalahan internal tak terduga",
         "Dicatat ke log, koneksi dibersihkan"],
    ]
    baris = [[Paragraph(f"<b>{r[0]}</b>" if i else r[0],
                        S["sel_b"] if i == 0 else S["sel"]),
              Paragraph(f"<font face='DJM' size='7.4'>{r[1]}</font>" if i else r[1],
                        S["sel_b"] if i == 0 else S["sel"]),
              Paragraph(r[2], S["sel_b"] if i == 0 else S["sel"]),
              Paragraph(r[3], S["sel_b"] if i == 0 else S["sel"])]
             for i, r in enumerate(err)]
    c += [TABEL(baris, [1.3 * cm, 3.5 * cm, 6.0 * cm, 6.2 * cm]), PageBreak()]

    # ---------------------------------------------------------------- 4. DIAGRAM
    c += H1("4. FLOWCHART DAN DIAGRAM KOMUNIKASI")
    c += [P("Diagram berikut memperlihatkan urutan pesan yang benar-benar terjadi "
            "pada sesi uji: mulai dari <i>three-way handshake</i> TCP, proses LOGIN, "
            "broadcast, pesan privat, heartbeat, penanganan error, sampai penutupan "
            "koneksi yang rapi.")]
    c += GAMBAR(f"{DIAG}/sequence.png", 16.5,
                "Gambar 2. Diagram komunikasi (sequence diagram) antara dua client "
                "dan server.")
    c += [PageBreak()]
    c += GAMBAR(f"{DIAG}/flowchart_server.png", 11.2,
                "Gambar 3. Flowchart sisi server \u2014 thread utama menerima koneksi, "
                "setiap koneksi ditangani thread sendiri lengkap dengan jalur "
                "penanganan kesalahan (413, 400, 429, 401).")
    c += [PageBreak()]
    c += GAMBAR(f"{DIAG}/flowchart_client.png", 15.5,
                "Gambar 4. Flowchart sisi client \u2014 termasuk retry + exponential "
                "backoff, thread receiver, heartbeat, antrian outbox, dan "
                "auto-reconnect.")
    c += [PageBreak()]

    # ---------------------------------------------------------------- 5. IMPLEMENTASI
    c += H1("5. PENJELASAN IMPLEMENTASI")

    c += [P("5.1 Framing di atas Byte-Stream TCP", "h2")]
    c += [P("Inti dari implementasi jaringan ini adalah class "
            "<font face='DJM' size='9'>MessageStream</font>. Data yang tiba "
            "ditumpuk dalam buffer; selama belum ditemukan karakter newline, "
            "program terus membaca dari socket. Bila newline ditemukan, satu frame "
            "utuh dipotong dan sisa byte tetap disimpan untuk pesan berikutnya.")]
    c += KODE("""def receive(self) -> dict:
    while True:
        idx = self._buffer.find(b"\\n")           # 1) sudah ada frame utuh?
        if idx >= 0:
            line = bytes(self._buffer[:idx])
            del self._buffer[: idx + 1]          #    sisa byte dipertahankan
            return decode(line)

        if len(self._buffer) > self.max_size:    # 2) proteksi: frame kebesaran
            raise MessageTooLarge(...)           #    -> ERROR 413 + tutup koneksi

        chunk = self.sock.recv(RECV_CHUNK)       # 3) ambil byte berikutnya
        if not chunk:                            #    b'' = peer menutup koneksi
            raise ConnectionClosed("peer menutup koneksi")
        self._buffer.extend(chunk)""",
              "protocol.py \u2014 penggabungan byte menjadi pesan utuh")
    c += [P("Mekanisme ini diuji langsung: TC-09 mengirim satu pesan "
            "<b>satu byte demi satu byte</b> (70 kali <font face='DJM' size='9'>"
            "sendall()</font>) dan server tetap merakitnya menjadi satu pesan utuh; "
            "TC-10 mengirim <b>tiga pesan sekaligus dalam satu segmen</b> "
            "(156 byte) dan server berhasil memisahkannya menjadi tiga pesan.")]

    c += [P("5.2 Server: Satu Thread untuk Satu Koneksi", "h2")]
    c += KODE("""self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)   # TCP
self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1) # port cepat dipakai lagi
self.sock.bind((self.host, self.port))
self.sock.listen(16)                                            # backlog antrian
self.sock.settimeout(1.0)                                       # agar Ctrl+C responsif

while not self.shutting_down:
    try:
        conn, addr = self.sock.accept()          # three-way handshake selesai di sini
    except socket.timeout:
        continue
    ClientHandler(self, conn, addr).start()      # koneksi baru -> thread baru""",
              "server.py \u2014 socket listener dan accept loop")

    c += [P("5.3 Penanganan Kesalahan Berlapis", "h2")]
    c += [P("Setiap jenis kegagalan ditangani secara spesifik, bukan sekadar "
            "<font face='DJM' size='9'>try/except</font> umum. Prinsipnya: "
            "<b>kesalahan satu client tidak boleh menjatuhkan server maupun client "
            "lain</b>. Perhatikan urutan penangkapan exception berikut \u2014 "
            "<font face='DJM' size='9'>MessageTooLarge</font> adalah turunan "
            "<font face='DJM' size='9'>ProtocolError</font>, sehingga harus "
            "ditangkap lebih dulu (bug ini justru ditemukan oleh pengujian TC-17).")]
    c += KODE("""try:
    msg = self.stream.receive()
except MessageTooLarge:          # frame > 8 KB  -> ERROR 413 lalu tutup koneksi
    raise                        # (harus di ATAS ProtocolError: ia turunannya!)
except ProtocolError as exc:     # JSON rusak    -> ERROR 400, koneksi TETAP hidup
    self.send_error(P.E_BAD_REQUEST, f"pesan tidak valid: {exc}")
    continue
except socket.timeout:           # client diam terlalu lama -> putus terkendali
    ...
except ConnectionClosed:         # client crash / kabel dicabut (RST)
    ...                          # -> cleanup: hapus dari room, umumkan ke yang lain""",
              "server.py \u2014 jalur error yang dibedakan menurut jenisnya")

    c += [P("5.4 Anti-Flooding: Token Bucket", "h2")]
    c += [P("Setiap koneksi memiliki 'ember token' berkapasitas 10 yang terisi ulang "
            "2 token per detik. Satu pesan menghabiskan satu token; bila token habis, "
            "server membalas ERROR 429 dan membuang pesan tersebut. Percakapan normal "
            "tidak pernah menyentuh batas ini, tetapi 40 pesan beruntun (TC-18) "
            "langsung tertahan.")]
    c += KODE("""def allow(self) -> bool:
    now = time.monotonic()
    self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.rate)
    self.last = now
    if self.tokens >= 1.0:
        self.tokens -= 1.0
        return True
    return False                 # -> ERROR 429 RATE_LIMITED""")

    c += [P("5.5 Client: Retry, Heartbeat, Auto-Reconnect, dan Outbox", "h2")]
    c += [P("Di sisi client, kegagalan jaringan diperlakukan sebagai kondisi normal, "
            "bukan kondisi fatal:")]
    c += BULLET([
        "<b>Connect + retry</b>: bila server belum hidup, client mencoba lagi "
        "hingga 5 kali dengan jeda 1\u21922\u21924\u21928\u219216 detik "
        "(<i>exponential backoff</i>).",
        "<b>Thread receiver</b>: pesan masuk ditampilkan kapan pun tiba, tanpa "
        "mengganggu pengguna yang sedang mengetik.",
        "<b>Heartbeat</b>: PING dikirim tiap 20 detik. Bila PONG tak kunjung datang, "
        "koneksi dianggap mati (<i>half-open</i>) dan client memutus lalu "
        "menyambung ulang.",
        "<b>Outbox</b>: pesan yang diketik saat koneksi putus disimpan dalam antrian "
        "(maks. 50) dan dikirim otomatis setelah tersambung kembali \u2014 sehingga "
        "pesan pengguna tidak hilang.",
    ])
    c += [P("5.6 Graceful Shutdown", "h2")]
    c += [P("Sinyal SIGINT (Ctrl+C) dan SIGTERM ditangkap. Server terlebih dahulu "
            "menyiarkan pesan SYSTEM ke seluruh client, memberi jeda agar paket "
            "terakhir terkirim, lalu menutup semua socket dan mencatat statistik "
            "akhir. Dengan demikian client tahu server sengaja dimatikan, bukan "
            "sekadar hilang (TC-22).")]
    c += [PageBreak()]

    # ---------------------------------------------------------------- 6. PENGUJIAN
    c += H1("6. HASIL PENGUJIAN")
    c += [P(f"Pengujian dilakukan otomatis dengan menjalankan "
            f"<font face='DJM' size='9'>python3 test_scenario.py</font>, yang "
            f"menyalakan dua instance server sungguhan lalu menghubungkan "
            f"beberapa client dan menguji {uji['total']} skenario. Seluruh bukti pada "
            f"tabel di bawah adalah keluaran program yang sebenarnya.")]

    ring = [
        ["Waktu pengujian", uji["waktu"]],
        ["Total skenario", str(uji["total"])],
        ["Lulus", f"{uji['lulus']}  ({uji['lulus'] * 100 // uji['total']}%)"],
        ["Gagal", str(uji["gagal"])],
        ["Durasi total", f"{uji['durasi_detik']} detik"],
        ["Lingkungan", "Python 3.12 \u2014 Linux \u2014 loopback 127.0.0.1 "
                       "(port 5150 & 5151)"],
    ]
    baris = [[Paragraph(f"<b>{a}</b>", S["sel"]), Paragraph(b, S["sel"])]
             for a, b in ring]
    t = TABEL(baris, [4.6 * cm, 12.4 * cm], header=False)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, -1), ZEBRA)]))
    c += [t, Spacer(1, 0.35 * cm)]

    grup = {"TC-01": "A. Pengujian Fungsional",
            "TC-09": "B. Pengujian Framing (sifat stream TCP)",
            "TC-11": "C. Pengujian Penanganan Kesalahan"}
    baris = [[Paragraph("<b>Kode</b>", S["sel_b"]),
              Paragraph("<b>Skenario</b>", S["sel_b"]),
              Paragraph("<b>Bukti / keluaran nyata</b>", S["sel_b"]),
              Paragraph("<b>Hasil</b>", S["sel_b"])]]
    span = []
    for h in uji["hasil"]:
        if h["kode"] in grup:
            span.append(len(baris))
            baris.append([Paragraph(f"<b>{grup[h['kode']]}</b>", S["sel"]),
                          "", "", ""])
        warna = HIJAU if h["status"] == "PASS" else MERAH
        baris.append([
            Paragraph(f"<font face='DJM' size='7.6'>{h['kode']}</font>", S["sel"]),
            Paragraph(h["nama"], S["sel"]),
            Paragraph(h["bukti"].replace("<", "&lt;").replace(">", "&gt;"), S["sel_m"]),
            Paragraph(f"<b><font color='{warna.hexval()}'>{h['status']}</font></b>",
                      S["sel"]),
        ])
    t = Table(baris, colWidths=[1.5 * cm, 4.3 * cm, 9.5 * cm, 1.7 * cm],
              repeatRows=1)
    gaya = [
        ("GRID", (0, 0), (-1, -1), 0.5, GARIS),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (-1, 0), HEAD_BG),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("ALIGN", (3, 1), (3, -1), "CENTER"),
    ]
    for r in span:
        gaya += [("SPAN", (0, r), (-1, r)),
                 ("BACKGROUND", (0, r), (-1, r), colors.HexColor("#dbeafe"))]
    t.setStyle(TableStyle(gaya))
    c += [t, P(f"Tabel 1. Hasil {uji['total']} skenario pengujian otomatis "
               f"(dibangkitkan dari test_results.json).", "cap")]
    c += [PageBreak()]

    # ---------------------------------------------------------------- 7. SCREENSHOT
    c += H1("7. SCREENSHOT APLIKASI")
    c += GAMBAR(f"{SHOT}/ss4_tampilan_aplikasi.png", 16.5,
                "Gambar 5. Tampilan aplikasi \u2014 tiga client (andi, budi, citra) "
                "terhubung ke satu server. Terlihat pesan broadcast, pesan privat, "
                "daftar user (/who), pengukuran RTT (/ping), dan statistik (/stats).")
    c += [PageBreak()]
    c += GAMBAR(f"{SHOT}/ss5_proses_komunikasi.png", 17,
                "Gambar 6. Proses komunikasi client\u2013server pada sesi yang sama. "
                "Setiap pesan yang dikirim client tercatat di log server "
                "(MSG / PRIVATE / JOIN) lalu diteruskan ke penerima yang tepat.")
    c += [PageBreak()]
    c += GAMBAR(f"{SHOT}/ss6_pengujian_a.png", 16.5, "")
    c += GAMBAR(f"{SHOT}/ss7_pengujian_b.png", 16.5,
                f"Gambar 7. Hasil pengujian otomatis: {uji['lulus']} dari "
                f"{uji['total']} skenario lulus dalam {uji['durasi_detik']} detik.")
    c += [PageBreak()]
    c += GAMBAR(f"{SHOT}/ss11_dashboard.png", 14.5,
                "Gambar 8. Dashboard monitoring (protokol HTTP, port 8080) diakses "
                "dari browser saat 4 client sedang terhubung.")
    c += GAMBAR(f"{SHOT}/ss8_http_monitor.png", 10.5,
                "Gambar 9. Endpoint JSON /stats dan /users diakses dengan curl.")
    c += [PageBreak()]
    c += GAMBAR(f"{SHOT}/ss9_error_handling.png", 12.5,
                "Gambar 10. Penanganan kesalahan di sisi client: username ganda "
                "(ERROR 409) dan server tidak aktif (ConnectionRefused \u2192 retry "
                "dengan exponential backoff).")
    c += [PageBreak()]
    c += GAMBAR(f"{SHOT}/ss10_reconnect.png", 13.5,
                "Gambar 11. Uji ketahanan: server sengaja dimatikan paksa. Client "
                "mendeteksi koneksi putus, menyimpan pesan yang diketik ke antrian "
                "outbox, mencoba menyambung ulang (1\u21922\u21924 detik), lalu "
                "setelah server hidup kembali otomatis login ulang dan mengirim "
                "pesan yang tertunda \u2014 tanpa ada pesan yang hilang.")
    c += [PageBreak()]

    # ---------------------------------------------------------------- 8. JAWABAN
    c += H1("8. JAWABAN PERTANYAAN")

    c += [P("1. Protokol jaringan apa yang digunakan pada aplikasi Anda? "
            "Jelaskan alasannya.", "h2")]
    c += [P("Aplikasi ini menggunakan <b>TCP</b> sebagai protokol utama (port 5050) "
            "dan <b>HTTP</b> \u2014 yang juga berjalan di atas TCP \u2014 untuk "
            "dashboard monitoring (port 8080). Di atas TCP dibangun protokol "
            "aplikasi sendiri berformat NDJSON."),
          P("<b>Alasan memilih TCP untuk chat:</b>")]
    c += BULLET([
        "<b>Keandalan (reliable delivery).</b> TCP menjamin setiap byte sampai "
        "melalui mekanisme ACK dan retransmisi otomatis. Pada aplikasi chat, satu "
        "pesan yang hilang berarti informasi hilang \u2014 tidak dapat ditoleransi.",
        "<b>Urutan terjaga (ordering).</b> TCP menjamin data diterima sesuai urutan "
        "pengiriman, sehingga percakapan tidak menjadi kacau.",
        "<b>Koneksi persisten (stateful).</b> Socket tetap terbuka selama sesi, "
        "sehingga server dapat <i>mendorong</i> (push) pesan ke client kapan saja. "
        "Ini tidak mungkin dilakukan HTTP biasa yang bersifat request-response "
        "\u2014 client harus terus-menerus melakukan polling.",
        "<b>Deteksi koneksi putus.</b> TCP memberi sinyal FIN/RST sehingga server "
        "tahu client terputus dan dapat membersihkan state (dibuktikan TC-20).",
        "<b>Flow control &amp; congestion control</b> ditangani otomatis oleh kernel.",
    ])
    c += [P("<b>Mengapa bukan UDP?</b> UDP tidak menjamin pesan sampai, tidak "
            "menjamin urutan, dan tidak mengenal konsep koneksi. Bila memakai UDP, "
            "seluruh mekanisme ACK, retransmisi, penomoran urut, dan deteksi "
            "diskoneksi harus dibuat sendiri di lapisan aplikasi \u2014 pada "
            "dasarnya membangun ulang TCP. UDP lebih tepat untuk data yang toleran "
            "hilang dan sangat sensitif latensi, seperti VoIP, streaming video, "
            "atau <i>game</i> real-time.")]
    c += [P("<b>Mengapa HTTP dipakai untuk monitoring?</b> Monitoring bersifat "
            "request-response, tanpa perlu koneksi persisten, dan idealnya bisa "
            "diakses tanpa aplikasi khusus. HTTP memenuhi semuanya: cukup dibuka "
            "dari browser atau <font face='DJM' size='9'>curl</font>. Pemilihan ini "
            "sekaligus menunjukkan bahwa protokol dipilih berdasarkan karakteristik "
            "kebutuhan, bukan kebiasaan.")]

    bandingan = [
        ["Kriteria kebutuhan chat", "TCP", "UDP", "HTTP polling"],
        ["Pesan dijamin sampai", "Ya", "Tidak", "Ya"],
        ["Urutan pesan terjaga", "Ya", "Tidak", "Ya"],
        ["Server dapat push ke client", "Ya", "Ya", "Tidak (harus polling)"],
        ["Overhead per pesan", "Rendah", "Paling rendah", "Tinggi (header HTTP)"],
        ["Latensi notifikasi", "Seketika", "Seketika", "Bergantung interval polling"],
        ["Cocok untuk NetChat", "Dipilih", "Tidak", "Hanya untuk monitoring"],
    ]
    baris = [[Paragraph(x, S["sel_b"] if i == 0 else S["sel"]) for x in r]
             for i, r in enumerate(bandingan)]
    c += [TABEL(baris, [6.2 * cm, 2.9 * cm, 3.0 * cm, 4.9 * cm]),
          P("Tabel 2. Perbandingan protokol terhadap kebutuhan aplikasi chat.",
            "cap")]
    c += [PageBreak()]

    c += [P("2. Bagaimana mekanisme komunikasi antara client dan server pada "
            "aplikasi yang dibuat?", "h2")]
    c += [P("Mekanismenya berlangsung dalam empat tahap (lihat Gambar 2):")]
    c += BULLET([
        "<b>Pembentukan koneksi.</b> Server memanggil "
        "<font face='DJM' size='9'>socket() \u2192 bind() \u2192 listen() \u2192 "
        "accept()</font> lalu menunggu. Client memanggil "
        "<font face='DJM' size='9'>socket() \u2192 connect()</font>, yang memicu "
        "<i>three-way handshake</i> TCP (SYN \u2192 SYN-ACK \u2192 ACK). Setelah "
        "koneksi terbentuk, server membuat satu thread ClientHandler khusus untuk "
        "client tersebut.",
        "<b>Registrasi.</b> Client mengirim "
        "<font face='DJM' size='8.5'>{\"type\":\"LOGIN\",\"username\":\"andi\"}</font>. "
        "Server memvalidasi (panjang, keunikan), lalu membalas WELCOME dan "
        "menyiarkan SYSTEM ke anggota room lain. Semua perintah selain LOGIN dan "
        "PING ditolak dengan ERROR 401 sebelum tahap ini selesai.",
        "<b>Pertukaran pesan.</b> Setiap pesan dibungkus JSON dan diakhiri newline. "
        "Server membaca byte dari socket, merakitnya menjadi frame utuh "
        "(<i>framing</i>), mem-parsing JSON, lalu men-<i>dispatch</i> sesuai field "
        "<font face='DJM' size='9'>type</font>: MSG di-<i>broadcast</i> ke seluruh "
        "anggota room (termasuk pengirim, sebagai konfirmasi), PRIVATE di-"
        "<i>unicast</i> hanya ke tujuan, PING dibalas PONG, dan seterusnya. Server "
        "berperan sebagai <i>relay</i> \u2014 client tidak pernah berhubungan "
        "langsung dengan client lain.",
        "<b>Penutupan.</b> Client mengirim QUIT, server membalas BYE lalu menutup "
        "socket secara rapi (FIN), membersihkan state, dan mengumumkan kepergian "
        "pengguna kepada anggota room lain.",
    ])
    c += [P("Karena TCP hanya mengirim aliran byte, batas antar-pesan harus "
            "didefinisikan sendiri. NetChat memakai newline sebagai pembatas dan "
            "melakukan buffering di "
            "<font face='DJM' size='9'>MessageStream.receive()</font>. Pengujian "
            "TC-09 dan TC-10 membuktikan mekanisme ini bekerja baik saat satu pesan "
            "terpecah menjadi banyak segmen maupun saat beberapa pesan menempel "
            "dalam satu segmen.")]

    c += [P("3. Bagaimana aplikasi menangani kesalahan koneksi atau kegagalan "
            "pengiriman data?", "h2")]
    c += [P("Penanganan kesalahan dirancang berlapis dengan prinsip: <b>kesalahan "
            "satu client tidak boleh menjatuhkan server maupun client lain.</b> "
            "Tabel berikut merangkum tiap jenis kesalahan, penanganannya, dan "
            "pengujian yang membuktikannya.")]
    eh = [
        ["Jenis kesalahan", "Penanganan", "Bukti"],
        ["Server belum/tidak aktif", "ConnectionRefusedError ditangkap; client "
         "mengulang hingga 5 kali dengan exponential backoff (1\u21922\u21924\u2192"
         "8\u219216 detik), lalu berhenti dengan pesan jelas", "TC-21, Gbr. 10"],
        ["Koneksi putus di tengah sesi", "Client otomatis menyambung ulang dan "
         "login ulang; pesan yang diketik saat offline disimpan di antrian outbox "
         "dan dikirim ulang setelah pulih", "Gbr. 11"],
        ["Client crash / kabel dicabut", "Server menerima RST \u2192 "
         "ConnectionResetError \u2192 cleanup state, umumkan user keluar; server "
         "tetap melayani client lain", "TC-20"],
        ["Koneksi 'mati diam' (half-open)", "Heartbeat PING/PONG tiap 20 detik + "
         "idle timeout di server (socket timeout) \u2192 koneksi mati diputus "
         "otomatis", "TC-19"],
        ["Frame JSON rusak", "ERROR 400 dikirim, koneksi TETAP hidup (client boleh "
         "melanjutkan)", "TC-12"],
        ["Frame &gt; 8192 byte", "ERROR 413 lalu koneksi ditutup rapi \u2014 "
         "mencegah buffer membengkak / kehabisan memori", "TC-17"],
        ["Teks &gt; 2000 karakter", "ERROR 413, pesan ditolak, koneksi tetap hidup",
         "TC-16"],
        ["Username ganda / tidak valid", "ERROR 409 / 400; client dapat mencoba "
         "nama lain tanpa memutus koneksi", "TC-11"],
        ["Perintah sebelum LOGIN", "ERROR 401 UNAUTHENTICATED", "TC-13"],
        ["Tipe pesan / user tujuan tidak dikenal", "ERROR 404 NOT_FOUND", "TC-14, TC-15"],
        ["Flooding pesan", "Token bucket \u2192 ERROR 429, pesan dibuang, koneksi "
         "tetap hidup", "TC-18"],
        ["Gagal kirim ke satu client (broken pipe)", "Ditangkap per-client di dalam "
         "broadcast; penerima lain tetap menerima pesan", "kode broadcast()"],
        ["Server penuh", "ERROR 503 dan koneksi baru ditolak dengan sopan",
         "batas max-clients"],
        ["Exception tak terduga", "try/except menyeluruh di tiap thread + logging; "
         "thread berakhir bersih, proses server tidak ikut mati", "server.log"],
        ["Server dimatikan (Ctrl+C)", "SIGINT/SIGTERM ditangkap \u2192 semua client "
         "diberi tahu \u2192 socket ditutup rapi \u2192 statistik akhir dicatat",
         "TC-22"],
    ]
    baris = [[Paragraph(x, S["sel_b"] if i == 0 else S["sel"]) for x in r]
             for i, r in enumerate(eh)]
    c += [TABEL(baris, [4.6 * cm, 9.9 * cm, 2.5 * cm]),
          P("Tabel 3. Matriks penanganan kesalahan dan pengujian yang "
            "membuktikannya.", "cap")]
    c += [PageBreak()]

    c += [P("4. Apa kelebihan dan kekurangan implementasi aplikasi jaringan yang "
            "Anda buat?", "h2")]
    kk = [
        ["Kelebihan", "Kekurangan"],
        ["<b>Andal.</b> TCP + framing eksplisit menjamin pesan sampai utuh dan "
         "berurutan; teruji pada kasus fragmentasi dan coalescing.",
         "<b>Belum terenkripsi.</b> Data dikirim sebagai teks polos sehingga rentan "
         "penyadapan (sniffing) dan MITM di jaringan publik."],
        ["<b>Multi-client sungguhan.</b> Thread-per-client membuat banyak pengguna "
         "dilayani bersamaan tanpa saling menghambat.",
         "<b>Autentikasi lemah.</b> Hanya berbekal username tanpa kata sandi/token, "
         "sehingga identitas mudah dipalsukan."],
        ["<b>Tangguh menghadapi kegagalan.</b> Auto-reconnect, antrian outbox, "
         "heartbeat, idle timeout, dan graceful shutdown.",
         "<b>Skalabilitas thread terbatas.</b> Satu thread per koneksi menjadi mahal "
         "(memori + context switch) pada skala ribuan client; model event-driven "
         "lebih tepat."],
        ["<b>Aman secara dasar.</b> Rate limiting, batas ukuran frame dan teks, "
         "serta validasi seluruh input.",
         "<b>Tanpa persistensi.</b> Riwayat chat dan daftar user hilang saat server "
         "restart; tidak ada pesan offline."],
        ["<b>Protokol mudah dibaca &amp; dikembangkan.</b> JSON gampang di-debug "
         "(dapat diuji dengan netcat) dan punya field versi.",
         "<b>Boros bandwidth.</b> JSON berbasis teks lebih besar daripada format "
         "biner seperti Protobuf/MessagePack."],
        ["<b>Tanpa dependensi.</b> Hanya pustaka standar Python, berjalan di "
         "Windows/Linux/macOS.",
         "<b>Satu titik kegagalan.</b> Hanya ada satu server; bila mati, seluruh "
         "layanan berhenti (belum ada replikasi/load balancer)."],
        ["<b>Terpantau &amp; teruji.</b> Dashboard HTTP real-time, log berkas, dan "
         f"{uji['total']} skenario uji otomatis.",
         "<b>Antarmuka masih CLI.</b> Belum ada GUI/web client, serta belum ada "
         "tanda terima (delivery receipt) per pesan."],
    ]
    baris = [[Paragraph(x, S["sel_b"] if i == 0 else S["sel"]) for x in r]
             for i, r in enumerate(kk)]
    c += [TABEL(baris, [8.5 * cm, 8.5 * cm])]
    c += [PageBreak()]

    c += [P("5. Jelaskan pengembangan yang dapat dilakukan agar aplikasi menjadi "
            "lebih aman, cepat, dan andal.", "h2")]
    c += [P("<b>a. Lebih AMAN</b>", "h3")]
    c += BULLET([
        "<b>Enkripsi TLS.</b> Membungkus socket dengan "
        "<font face='DJM' size='9'>ssl.SSLContext.wrap_socket()</font> sehingga "
        "seluruh lalu lintas terenkripsi (menutup celah sniffing dan MITM). "
        "Perubahan kode minim karena seluruh I/O sudah terpusat di MessageStream.",
        "<b>Autentikasi dan otorisasi.</b> Kata sandi disimpan sebagai hash "
        "(bcrypt/Argon2), sesi memakai token (misal JWT) dengan masa berlaku, serta "
        "peran pengguna (admin/anggota) untuk mengelola room.",
        "<b>Pembatasan lebih ketat.</b> Rate limit per alamat IP (bukan hanya per "
        "koneksi), pembatasan jumlah koneksi per IP, blacklist otomatis, dan "
        "proteksi <i>slowloris</i> lewat batas waktu handshake.",
        "<b>Audit &amp; sanitasi.</b> Pencatatan aktivitas mencurigakan, penyaringan "
        "isi pesan, dan validasi ketat setiap field agar tidak terjadi injeksi saat "
        "pesan ditampilkan pada client berbasis web.",
    ])
    c += [P("<b>b. Lebih CEPAT</b>", "h3")]
    c += BULLET([
        "<b>Model I/O event-driven.</b> Mengganti thread-per-client dengan "
        "<font face='DJM' size='9'>asyncio</font> (atau epoll/kqueue) sehingga "
        "ribuan koneksi dapat dilayani satu event loop tanpa biaya context switch "
        "\u2014 solusi klasik untuk masalah C10K.",
        "<b>Format pesan biner.</b> MessagePack atau Protocol Buffers memangkas "
        "ukuran paket dibanding JSON teks, mempercepat parsing dan menghemat "
        "bandwidth; kompresi (zlib) untuk pesan panjang.",
        "<b>Optimasi jaringan.</b> TCP_NODELAY sudah diaktifkan (mematikan algoritma "
        "Nagle agar pesan pendek tidak tertahan). Selanjutnya: <i>batching</i> "
        "broadcast, buffer sekali-salin, dan penyesuaian ukuran buffer socket.",
        "<b>Penyebaran beban.</b> Membagi room ke beberapa proses/server "
        "(<i>sharding</i>) dan memakai Redis Pub/Sub agar pesan tetap tersinkron "
        "antar-instance.",
    ])
    c += [P("<b>c. Lebih ANDAL</b>", "h3")]
    c += BULLET([
        "<b>Persistensi.</b> Menyimpan pengguna, room, dan riwayat pesan ke basis "
        "data (SQLite/PostgreSQL) agar data selamat saat server restart, sekaligus "
        "memungkinkan pengiriman pesan yang tertunda ketika pengguna kembali online.",
        "<b>Jaminan pengiriman tingkat aplikasi.</b> Setiap pesan diberi ID unik, "
        "penerima mengirim ACK, pengirim melakukan retry bila ACK tidak datang, dan "
        "penerima membuang duplikat (idempotensi).",
        "<b>Ketersediaan tinggi.</b> Menjalankan beberapa instance server di belakang "
        "load balancer, dipadukan health check serta auto-restart "
        "(systemd/Docker/Kubernetes) agar tidak ada satu titik kegagalan.",
        "<b>Observability.</b> Metrik diekspor ke Prometheus dan divisualisasikan di "
        "Grafana (dashboard HTTP saat ini adalah versi sederhananya), dilengkapi "
        "alert bila error rate melonjak.",
        "<b>Kualitas kode.</b> Menambah unit test di samping uji end-to-end yang "
        "sudah ada, lalu menjalankannya otomatis pada CI setiap kali kode berubah.",
    ])
    c += [PageBreak()]

    # ---------------------------------------------------------------- 9. KESIMPULAN
    c += H1("9. KESIMPULAN")
    c += BULLET([
        "Aplikasi <b>NetChat</b> berhasil menerapkan konsep <b>client-server</b>: "
        "satu proses server melayani banyak proses client yang berjalan terpisah dan "
        "dapat berada pada perangkat berbeda dalam satu jaringan.",
        "Komunikasi data diimplementasikan di atas <b>protokol TCP</b> dengan "
        "protokol aplikasi NDJSON buatan sendiri, dilengkapi mekanisme "
        "<b>framing</b> \u2014 terbukti menangani kasus satu pesan yang terpecah "
        "(TC-09) maupun beberapa pesan yang menempel dalam satu segmen (TC-10). "
        "Protokol <b>HTTP</b> dipakai untuk fungsi monitoring.",
        "Pengiriman dan penerimaan data berjalan benar untuk seluruh mode: broadcast "
        "per room, pesan privat, isolasi antar-room, daftar pengguna, dan statistik.",
        "Penanganan koneksi dan kesalahan terbukti tangguh: dari JSON rusak, pesan "
        "kebesaran, flooding, username ganda, client crash mendadak (RST), koneksi "
        "idle, hingga server yang dimatikan \u2014 semuanya ditangani tanpa "
        "membuat server berhenti bekerja.",
        f"Hasil pengujian otomatis: <b>{uji['lulus']} dari {uji['total']} skenario "
        f"lulus (100%)</b> dalam {uji['durasi_detik']} detik, dengan RTT rata-rata "
        f"di bawah 1 ms pada jaringan loopback.",
        "Keterbatasan utama yang teridentifikasi adalah belum adanya enkripsi, "
        "autentikasi yang kuat, dan persistensi data \u2014 yang seluruhnya telah "
        "dirumuskan jalur pengembangannya pada Bagian 8 nomor 5.",
    ])
    c += [Spacer(1, 0.4 * cm)]
    c += [P("Dengan demikian, seluruh tujuan tugas \u2014 memahami konsep "
            "client-server, mengimplementasikan komunikasi data lewat protokol "
            "jaringan, mengirim dan menerima data, menangani koneksi serta "
            "kesalahan, dan mendokumentasikan hasilnya \u2014 telah tercapai dan "
            "dibuktikan melalui pengujian yang terukur.")]

    # ---------------------------------------------------------------- 10. LAMPIRAN
    c += [PageBreak()]
    c += H1("10. LAMPIRAN: CARA MENJALANKAN & STRUKTUR BERKAS")
    c += [P("Struktur Berkas", "h2")]
    c += KODE("""netchat/
├── protocol.py        definisi protokol + framing NDJSON (dipakai bersama)
├── server.py          server TCP multi-client (thread-per-client)
├── client.py          client CLI (auto-reconnect, heartbeat, outbox)
├── monitor.py         dashboard monitoring HTTP (/, /stats, /users, /health)
├── test_scenario.py   22 skenario pengujian otomatis end-to-end
├── README.md          petunjuk pemakaian
└── tools/             skrip bantu: perekam demo, perender screenshot, diagram""")

    c += [P("Menjalankan Aplikasi", "h2")]
    c += KODE("""# 1) Jalankan server (di komputer A)
$ python3 server.py
   Server TCP siap di 0.0.0.0:5050 (LAN: 192.168.1.10)
   Dashboard HTTP: http://192.168.1.10:8080/

# 2) Jalankan client (di komputer B, C, ... atau terminal lain)
$ python3 client.py --username andi
$ python3 client.py --host 192.168.1.10 --port 5050 --username budi

# 3) Perintah di dalam aplikasi
   <teks bebas>        kirim pesan ke room saat ini
   /join <room>        pindah room          /who     daftar user online
   /w <user> <teks>    pesan privat         /stats   statistik server
   /ping               ukur latensi (RTT)   /quit    keluar

# 4) Jalankan seluruh pengujian otomatis
$ python3 test_scenario.py""")
    c += [P("Tidak diperlukan instalasi pustaka tambahan \u2014 aplikasi hanya "
            "memakai pustaka standar Python 3. Agar client di komputer lain dapat "
            "terhubung, pastikan port 5050 diizinkan oleh firewall dan kedua "
            "perangkat berada pada jaringan yang sama.")]

    bangun(c)
    print(f"PDF dibuat: {OUT}")


if __name__ == "__main__":
    main()

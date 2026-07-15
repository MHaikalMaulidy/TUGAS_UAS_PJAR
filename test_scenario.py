#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_scenario.py — Pengujian Otomatis End-to-End NetChat
========================================================
Menjalankan:
    python3 test_scenario.py

Skrip ini:
  1. Menyalakan 2 instance server (server utama + server ber-idle-timeout pendek)
  2. Membuat "bot client" yang berbicara langsung memakai protocol.py
  3. Menjalankan 22 skenario uji: fungsional, framing TCP, dan error handling
  4. Mencetak tabel hasil + menyimpan test_results.json

Kode keluar (exit code) = jumlah pengujian yang GAGAL (0 = semua lulus).
"""

from __future__ import annotations

import json
import os
import queue
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

import protocol as P
from protocol import MessageStream, encode, make_message

HOST = "127.0.0.1"
PORT = 5150            # server utama untuk pengujian
PORT_IDLE = 5151       # server dengan idle-timeout 2 detik
PORT_MATI = 5199       # port yang sengaja TIDAK ada servernya
HTTP_PORT = 8180

FORCE = os.environ.get("NETCHAT_FORCE_COLOR") == "1"
_C = sys.stdout.isatty() or FORCE
G = "\033[92m" if _C else ""      # hijau
R = "\033[91m" if _C else ""      # merah
Y = "\033[93m" if _C else ""      # kuning
B = "\033[1m" if _C else ""       # tebal
D = "\033[90m" if _C else ""      # abu-abu
X = "\033[0m" if _C else ""

HASIL: list[dict] = []
_T_TERAKHIR = time.time()


# ----------------------------------------------------------------------------
# BOT CLIENT — client minimalis untuk pengujian
# ----------------------------------------------------------------------------
class Bot:
    def __init__(self, port: int = PORT):
        sock = socket.create_connection((HOST, port), timeout=5)
        sock.settimeout(None)
        self.sock = sock
        self.stream = MessageStream(sock)
        self.inbox: queue.Queue = queue.Queue()
        self.closed = False
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self) -> None:
        try:
            while True:
                self.inbox.put(self.stream.receive())
        except Exception as exc:                       # koneksi ditutup/putus
            self.closed = True
            self.inbox.put({"type": "__CLOSED__", "reason": str(exc)})

    # ---- pengiriman ----
    def send(self, msg: dict) -> None:
        self.stream.send(msg)

    def raw(self, data: bytes) -> None:
        """Kirim byte mentah (untuk uji JSON rusak / fragmentasi)."""
        self.sock.sendall(data)

    def login(self, username: str) -> dict | None:
        self.send(make_message(P.T_LOGIN, username=username))
        return self.wait(P.T_WELCOME)

    # ---- penerimaan ----
    def wait(self, mtype: str | None = None, timeout: float = 3.0,
             cocok=None) -> dict | None:
        batas = time.time() + timeout
        while True:
            sisa = batas - time.time()
            if sisa <= 0:
                return None
            try:
                msg = self.inbox.get(timeout=sisa)
            except queue.Empty:
                return None
            if mtype and msg.get("type") != mtype:
                continue
            if cocok and not cocok(msg):
                continue
            return msg

    def tidak_menerima(self, mtype: str, timeout: float = 1.0) -> bool:
        return self.wait(mtype, timeout=timeout) is None

    # ---- penutupan ----
    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


# ----------------------------------------------------------------------------
# UTILITAS PENGUJIAN
# ----------------------------------------------------------------------------
def catat(kode: str, nama: str, lulus: bool, bukti: str) -> None:
    global _T_TERAKHIR
    durasi = time.time() - _T_TERAKHIR
    _T_TERAKHIR = time.time()
    HASIL.append({"kode": kode, "nama": nama,
                  "status": "PASS" if lulus else "FAIL", "bukti": bukti,
                  "durasi": round(durasi, 2)})
    status = f"{G}PASS{X}" if lulus else f"{R}FAIL{X}"
    titik = "." * max(3, 44 - len(nama))
    print(f"  [{kode}] {nama} {D}{titik}{X} {status}")
    print(f"         {D}> {bukti}{X}")


def tunggu_port(port: int, timeout: float = 8.0) -> bool:
    batas = time.time() + timeout
    while time.time() < batas:
        try:
            with socket.create_connection((HOST, port), timeout=0.4):
                return True
        except OSError:
            time.sleep(0.15)
    return False


def judul(teks: str) -> None:
    print(f"\n{B}{Y}--- {teks} ---{X}")


# ============================================================================
# BAGIAN A — PENGUJIAN FUNGSIONAL
# ============================================================================
def uji_fungsional() -> None:
    judul("A. PENGUJIAN FUNGSIONAL")

    # TC-01 koneksi + login
    a = Bot()
    w = a.login("andi")
    catat("TC-01", "Koneksi TCP (3-way handshake) + LOGIN", 
          w is not None and w.get("username") == "andi",
          f"WELCOME diterima: room={w.get('room')}, protokol v{w.get('protocol')}"
          if w else "tidak ada balasan WELCOME")

    # TC-02 broadcast
    b = Bot()
    b.login("budi")
    a.wait(P.T_SYSTEM, 2)                       # notifikasi 'budi bergabung'
    a.send(make_message(P.T_MSG, text="halo semua"))
    m_b = b.wait(P.T_MSG, 2)
    m_a = a.wait(P.T_MSG, 2)                    # echo ke pengirim sendiri
    catat("TC-02", "Broadcast pesan ke seluruh anggota room",
          bool(m_b and m_a and m_b["text"] == "halo semua"),
          f"budi menerima: sender={m_b.get('sender')} text='{m_b.get('text')}'"
          if m_b else "budi tidak menerima pesan")

    # TC-03 pesan privat + kerahasiaannya
    c = Bot()
    c.login("cinta")
    a.wait(P.T_SYSTEM, 2)
    b.wait(P.T_SYSTEM, 2)
    a.send(make_message(P.T_PRIVATE, to="budi", text="rahasia ya"))
    p_b = b.wait(P.T_PRIVATE, 2)
    c_tidak_tahu = c.tidak_menerima(P.T_PRIVATE, 1.0)
    catat("TC-03", "Pesan privat hanya sampai ke tujuan",
          bool(p_b and p_b["text"] == "rahasia ya" and c_tidak_tahu),
          f"budi menerima privat dari {p_b.get('sender')}; "
          f"cinta TIDAK menerima (terisolasi)" if p_b else "privat gagal")

    # TC-04 isolasi antar room
    c.send(make_message(P.T_JOIN, room="kelompok1"))
    c.wait(P.T_SYSTEM, 2)
    a.send(make_message(P.T_MSG, text="pesan room umum"))
    c_terisolasi = c.tidak_menerima(P.T_MSG, 1.0)
    b_dapat = b.wait(P.T_MSG, 2)
    catat("TC-04", "Isolasi antar-room (JOIN)",
          bool(c_terisolasi and b_dapat),
          "cinta di room 'kelompok1' tidak menerima pesan room 'umum'; "
          "budi (room sama) menerima")

    # TC-05 daftar user
    a.send(make_message(P.T_LIST))
    ul = a.wait(P.T_USERLIST, 2)
    ok = bool(ul and len(ul.get("users", [])) == 3)
    catat("TC-05", "Daftar user & room online (LIST)", ok,
          f"users={[u['username'] for u in ul['users']]} rooms={ul['rooms']}"
          if ul else "USERLIST tidak diterima")

    # TC-06 heartbeat PING/PONG
    t0 = time.time()
    a.send(make_message(P.T_PING))
    pong = a.wait(P.T_PONG, 2)
    rtt = (time.time() - t0) * 1000
    catat("TC-06", "Heartbeat PING/PONG + ukur RTT", pong is not None,
          f"PONG diterima, RTT = {rtt:.2f} ms")

    # TC-07 statistik
    a.send(make_message(P.T_STATS))
    st = a.wait(P.T_STATS_RESULT, 2)
    s = st.get("stats", {}) if st else {}
    catat("TC-07", "Permintaan statistik server (STATS)", bool(s),
          f"active_clients={s.get('active_clients')}, "
          f"messages_relayed={s.get('messages_relayed')}, "
          f"bytes_in={s.get('bytes_in')}")

    # TC-08 dashboard HTTP
    try:
        with urllib.request.urlopen(f"http://{HOST}:{HTTP_PORT}/stats", timeout=3) as r:
            stats_http = json.loads(r.read())
            code_stats = r.status
        with urllib.request.urlopen(f"http://{HOST}:{HTTP_PORT}/", timeout=3) as r:
            html = r.read().decode()
            code_html = r.status
        with urllib.request.urlopen(f"http://{HOST}:{HTTP_PORT}/health", timeout=3) as r:
            code_health = r.status
        try:
            urllib.request.urlopen(f"http://{HOST}:{HTTP_PORT}/tidakada", timeout=3)
            code_404 = 0
        except urllib.error.HTTPError as e:
            code_404 = e.code
        ok = (code_stats == 200 and code_health == 200 and code_404 == 404
              and code_html == 200 and "NetChat Server Monitor" in html)
        bukti = (f"GET / -> 200 (dashboard HTML {len(html)} byte), "
                 f"GET /stats -> 200 (active={stats_http['active_clients']}), "
                 f"GET /health -> 200, GET /tidakada -> 404")
    except Exception as exc:
        ok, bukti = False, f"dashboard HTTP gagal: {exc}"
    catat("TC-08", "Dashboard monitoring via HTTP", ok, bukti)

    for bot in (a, b, c):
        bot.close()


# ============================================================================
# BAGIAN B — PENGUJIAN FRAMING (sifat stream TCP)
# ============================================================================
def uji_framing() -> None:
    judul("B. PENGUJIAN FRAMING / SIFAT STREAM TCP")

    # TC-09 fragmentasi: 1 pesan dipecah byte-per-byte
    a = Bot()
    a.login("frag_user")
    data = encode(make_message(P.T_MSG, text="pesan-terpecah-1234567890"))
    for bt in data:                                  # kirim 1 byte per iterasi
        a.raw(bytes([bt]))
        time.sleep(0.002)
    m = a.wait(P.T_MSG, 3)
    catat("TC-09", "Fragmentasi: pesan dikirim byte-per-byte",
          bool(m and m["text"] == "pesan-terpecah-1234567890"),
          f"{len(data)} byte terpisah dirakit ulang jadi 1 pesan utuh: "
          f"'{m['text']}'" if m else "server gagal merakit pesan")

    # TC-10 coalescing: 3 pesan dalam 1 segmen TCP
    gabungan = b"".join(encode(make_message(P.T_MSG, text=f"gabung-{i}"))
                        for i in range(1, 4))
    a.raw(gabungan)                                  # sekali sendall()
    diterima = []
    for _ in range(3):
        m = a.wait(P.T_MSG, 2)
        if m:
            diterima.append(m["text"])
    catat("TC-10", "Coalescing: 3 pesan menempel dalam 1 segmen",
          diterima == ["gabung-1", "gabung-2", "gabung-3"],
          f"{len(gabungan)} byte -> server memisahkan menjadi {len(diterima)} "
          f"pesan: {diterima}")
    a.close()


# ============================================================================
# BAGIAN C — PENGUJIAN ERROR HANDLING
# ============================================================================
def uji_error_handling(proc_idle: subprocess.Popen) -> None:
    judul("C. PENGUJIAN PENANGANAN KESALAHAN (ERROR HANDLING)")

    # TC-11 username duplikat
    a = Bot()
    a.login("dewi")
    b = Bot()
    b.send(make_message(P.T_LOGIN, username="dewi"))
    err = b.wait(P.T_ERROR, 2)
    catat("TC-11", "Username duplikat ditolak",
          bool(err and err["code"] == P.E_USERNAME_TAKEN),
          f"ERROR {err['code']}: {err['message']}" if err else "tidak ada ERROR")

    # TC-12 JSON rusak
    b.raw(b'{ini bukan json valid}\n')
    err = b.wait(P.T_ERROR, 2)
    b.send(make_message(P.T_PING))                   # koneksi harus tetap hidup
    hidup = b.wait(P.T_PONG, 2) is not None
    catat("TC-12", "JSON rusak ditolak, koneksi tetap hidup",
          bool(err and err["code"] == P.E_BAD_REQUEST and hidup),
          f"ERROR {err['code']}: {err['message'][:42]}... lalu PING->PONG sukses"
          if err else "server tidak merespons")

    # TC-13 perintah sebelum LOGIN
    b.send(make_message(P.T_MSG, text="saya belum login"))
    err = b.wait(P.T_ERROR, 2)
    catat("TC-13", "Perintah sebelum LOGIN ditolak",
          bool(err and err["code"] == P.E_UNAUTHENTICATED),
          f"ERROR {err['code']}: {err['message']}" if err else "tidak ada ERROR")

    # TC-14 tipe pesan tidak dikenal
    a.send(make_message("TERBANG"))
    err = a.wait(P.T_ERROR, 2)
    catat("TC-14", "Tipe pesan tidak dikenal ditolak",
          bool(err and err["code"] == P.E_NOT_FOUND),
          f"ERROR {err['code']}: {err['message']}" if err else "tidak ada ERROR")

    # TC-15 target pesan privat tidak ada
    a.send(make_message(P.T_PRIVATE, to="hantu", text="halo?"))
    err = a.wait(P.T_ERROR, 2)
    catat("TC-15", "Pesan privat ke user tidak dikenal",
          bool(err and err["code"] == P.E_NOT_FOUND),
          f"ERROR {err['code']}: {err['message']}" if err else "tidak ada ERROR")

    # TC-16 teks melebihi batas aplikasi (2000 karakter)
    a.send(make_message(P.T_MSG, text="A" * 3000))
    err = a.wait(P.T_ERROR, 2)
    a.send(make_message(P.T_PING))
    hidup = a.wait(P.T_PONG, 2) is not None
    catat("TC-16", "Teks > 2000 karakter ditolak",
          bool(err and err["code"] == P.E_PAYLOAD_TOO_LARGE and hidup),
          f"ERROR {err['code']}: {err['message']}; koneksi tetap normal"
          if err else "tidak ada ERROR")
    b.close()

    # TC-17 frame > MAX_FRAME_SIZE (8192 byte) -> koneksi diputus
    c = Bot()
    c.login("flooder")
    c.raw(encode(make_message(P.T_MSG, text="B" * 20000)))   # ~20 KB
    err = c.wait(P.T_ERROR, 3)
    tutup = c.wait("__CLOSED__", 3)
    catat("TC-17", "Frame > 8 KB ditolak, koneksi ditutup",
          bool(err and err["code"] == P.E_PAYLOAD_TOO_LARGE and tutup),
          f"ERROR {err['code']} lalu server menutup koneksi (proteksi memori)"
          if err else "server tidak menolak frame besar")
    c.close()

    # TC-18 flooding -> rate limit
    d = Bot()
    d.login("spammer")
    for i in range(40):
        d.send(make_message(P.T_MSG, text=f"spam-{i}"))
    err = d.wait(P.T_ERROR, 3, cocok=lambda m: m.get("code") == P.E_RATE_LIMITED)
    catat("TC-18", "Flooding dibatasi rate limiter",
          err is not None,
          f"40 pesan beruntun -> ERROR {err['code']}: {err['message']}"
          if err else "rate limit tidak aktif")
    d.close()

    # TC-19 idle timeout (server ke-2, idle-timeout = 2 detik)
    e = Bot(PORT_IDLE)
    e.login("pendiam")
    t0 = time.time()
    sys_msg = e.wait(P.T_SYSTEM, 6,
                     cocok=lambda m: "tidak ada aktivitas" in m.get("text", ""))
    lama = time.time() - t0
    catat("TC-19", "Idle timeout: client mati diputus",
          sys_msg is not None,
          f"tanpa aktivitas {lama:.1f}s -> server memutus: \"{sys_msg['text']}\""
          if sys_msg else "server tidak memutus client idle")
    e.close()

    # TC-20 putus mendadak (TCP RST) -> server tetap sehat
    # Catatan: socket "korban" sengaja TIDAK diberi reader thread. Di Linux,
    # close() tidak akan benar-benar memutus koneksi selama ada thread lain
    # yang masih blocking di recv() pada fd yang sama.
    g = Bot()
    g.login("saksi")
    korban = socket.create_connection((HOST, PORT), timeout=5)
    ks = MessageStream(korban)
    ks.send(make_message(P.T_LOGIN, username="korban"))
    ks.receive()                                      # WELCOME
    g.wait(P.T_SYSTEM, 2)                             # buang notif 'korban bergabung'
    korban.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER,
                      struct.pack("ii", 1, 0))        # linger=0 -> close() kirim RST
    korban.close()                                    # simulasi crash / kabel dicabut
    notif = g.wait(P.T_SYSTEM, 5,
                   cocok=lambda m: "korban keluar" in m.get("text", ""))
    g.send(make_message(P.T_PING))
    sehat = g.wait(P.T_PONG, 2) is not None
    catat("TC-20", "Putus mendadak (TCP RST) ditangani",
          bool(notif and sehat),
          f"ConnectionReset terdeteksi, server menyiarkan: \"{notif['text']}\" "
          f"dan tetap melayani client lain" if notif else "tidak terdeteksi")
    g.close()

    # TC-21 server mati -> connection refused + retry di sisi client
    t0 = time.time()
    try:
        socket.create_connection((HOST, PORT_MATI), timeout=2)
        ok, bukti = False, "koneksi malah berhasil (?)"
    except ConnectionRefusedError as exc:
        ok = True
        bukti = (f"ConnectionRefusedError ditangkap ({exc.errno}) dalam "
                 f"{(time.time()-t0)*1000:.0f} ms -> client masuk mode retry")
    except OSError as exc:
        ok, bukti = False, f"error lain: {exc}"
    catat("TC-21", "Server offline: ConnectionRefused", ok, bukti)

    # TC-22 graceful shutdown -> client diberi tahu lebih dulu
    h = Bot(PORT_IDLE)
    h.login("terakhir")
    proc_idle.terminate()                             # kirim SIGTERM ke server
    bye = h.wait(P.T_SYSTEM, 5,
                 cocok=lambda m: "dimatikan" in m.get("text", ""))
    catat("TC-22", "Graceful shutdown diberitahukan",
          bye is not None,
          f"server mengirim: \"{bye['text']}\" sebelum socket ditutup"
          if bye else "client tidak diberi tahu")
    h.close()
    a.close()


# ============================================================================
# MAIN
# ============================================================================
def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    env = dict(os.environ, PYTHONUNBUFFERED="1")

    print("=" * 72)
    print(f"{B}  NETCHAT — PENGUJIAN OTOMATIS END-TO-END{X}")
    print(f"  Server uji : {HOST}:{PORT}  (HTTP monitor :{HTTP_PORT})")
    print(f"  Server idle: {HOST}:{PORT_IDLE} (idle-timeout 2 detik)")
    print(f"  Waktu      : {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 72)

    log_utama = open(os.path.join(here, "test_server.log"), "w")
    p1 = subprocess.Popen(
        [sys.executable, "server.py", "--port", str(PORT),
         "--http-port", str(HTTP_PORT), "--log", "test_server.log"],
        cwd=here, stdout=log_utama, stderr=subprocess.STDOUT, env=env)
    p2 = subprocess.Popen(
        [sys.executable, "server.py", "--port", str(PORT_IDLE),
         "--idle-timeout", "2", "--no-monitor", "--log", "test_server_idle.log"],
        cwd=here, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, env=env)

    if not (tunggu_port(PORT) and tunggu_port(PORT_IDLE)):
        print(f"{R}Server gagal dijalankan.{X}")
        p1.kill(); p2.kill()
        return 99

    mulai = time.time()
    try:
        uji_fungsional()
        uji_framing()
        uji_error_handling(p2)
    finally:
        p1.terminate()
        try:
            p1.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p1.kill()
        try:
            p2.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p2.kill()
        log_utama.close()

    durasi = time.time() - mulai
    gagal = sum(1 for h in HASIL if h["status"] == "FAIL")
    lulus = len(HASIL) - gagal

    print("\n" + "=" * 72)
    print(f"{B}  RINGKASAN{X}")
    print("-" * 72)
    print(f"  Total pengujian : {len(HASIL)}")
    print(f"  Lulus           : {G}{lulus}{X}")
    print(f"  Gagal           : {(R if gagal else G)}{gagal}{X}")
    print(f"  Durasi          : {durasi:.1f} detik")
    print(f"  Kesimpulan      : "
          f"{G}SEMUA SKENARIO LULUS{X}" if gagal == 0 else f"{R}ADA YANG GAGAL{X}")
    print("=" * 72)

    with open(os.path.join(here, "test_results.json"), "w", encoding="utf-8") as fh:
        json.dump({"waktu": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "durasi_detik": round(durasi, 1),
                   "total": len(HASIL), "lulus": lulus, "gagal": gagal,
                   "hasil": HASIL}, fh, ensure_ascii=False, indent=2)
    print(f"{D}Hasil rinci disimpan di test_results.json{X}")
    return gagal


if __name__ == "__main__":
    sys.exit(main())

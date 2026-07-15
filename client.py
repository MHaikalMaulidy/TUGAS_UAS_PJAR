#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
client.py — NetChat Client (CLI)
================================
Menjalankan:
    python3 client.py --username andi
    python3 client.py --host 192.168.1.10 --port 5050 --username budi

Perintah di dalam aplikasi:
    <teks bebas>          kirim pesan ke room saat ini
    /join <room>          pindah/masuk room
    /w <user> <teks>      pesan privat (whisper)
    /who                  daftar user & room online
    /stats                statistik server
    /ping                 ukur latensi (RTT) ke server
    /help                 bantuan
    /quit                 keluar

Ketahanan (reliability):
    * connect dengan retry + exponential backoff
    * auto-reconnect bila koneksi putus di tengah jalan
    * heartbeat PING/PONG untuk mendeteksi koneksi "setengah mati" (half-open)
    * outbox: pesan yang gagal terkirim diantrikan, dikirim ulang setelah reconnect
"""

from __future__ import annotations

import argparse
import os
import queue
import socket
import sys
import threading
import time

import protocol as P
from protocol import (
    ConnectionClosed,
    MessageStream,
    ProtocolError,
    make_message,
)

# ----------------------------------------------------------------------------
# Warna ANSI (otomatis mati bila output dialihkan ke file/pipe)
# ----------------------------------------------------------------------------
_COLOR = sys.stdout.isatty() or os.environ.get("NETCHAT_FORCE_COLOR") == "1"


def _c(code: str) -> str:
    return code if _COLOR else ""


RESET = _c("\033[0m")
BOLD = _c("\033[1m")
GRAY = _c("\033[90m")
RED = _c("\033[91m")
GREEN = _c("\033[92m")
YELLOW = _c("\033[93m")
BLUE = _c("\033[94m")
MAGENTA = _c("\033[95m")
CYAN = _c("\033[96m")

BANNER = f"""{CYAN}
+----------------------------------------------------+
|            N e t C h a t   C l i e n t             |
|      TCP Socket + NDJSON  |  ketik /help           |
+----------------------------------------------------+{RESET}"""


def out(line: str = "") -> None:
    """Cetak ke layar dengan flush (penting saat stdout berupa pipe)."""
    print(line, flush=True)


class ChatClient:
    def __init__(self, host: str, port: int, username: str,
                 retries: int = 5, auto_reconnect: bool = True):
        self.host = host
        self.port = port
        self.username = username
        self.retries = retries
        self.auto_reconnect = auto_reconnect

        self.stream: MessageStream | None = None
        self.connected = threading.Event()
        self.stopping = threading.Event()
        self.room = P.DEFAULT_ROOM
        self.outbox: queue.Queue = queue.Queue(maxsize=50)   # pesan tertunda
        self.ping_sent_at: float | None = None
        self.last_pong = time.time()

    # =====================================================================
    # 1. KONEKSI  (dengan retry + exponential backoff)
    # =====================================================================
    def _connect_once(self) -> MessageStream:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5.0)                      # batas waktu handshake TCP
        sock.connect((self.host, self.port))      # three-way handshake
        sock.settimeout(None)                     # setelah connect: blocking
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return MessageStream(sock)

    def _connect_with_retry(self) -> bool:
        delay = 1.0
        for attempt in range(1, self.retries + 1):
            if self.stopping.is_set():
                return False
            try:
                out(f"{GRAY}[net] menghubungi {self.host}:{self.port} "
                    f"(percobaan {attempt}/{self.retries})...{RESET}")
                self.stream = self._connect_once()
                out(f"{GREEN}[net] koneksi TCP berhasil.{RESET}")
                return True
            except ConnectionRefusedError:
                out(f"{RED}[net] koneksi ditolak — server belum hidup?{RESET}")
            except socket.gaierror:
                out(f"{RED}[net] host '{self.host}' tidak dapat diresolusi.{RESET}")
                return False                       # percuma diulang
            except (socket.timeout, TimeoutError):
                out(f"{RED}[net] timeout saat menghubungi server.{RESET}")
            except OSError as exc:
                out(f"{RED}[net] gagal konek: {exc}{RESET}")

            if attempt < self.retries:
                out(f"{YELLOW}[net] mencoba lagi dalam {delay:.0f} detik...{RESET}")
                time.sleep(delay)
                delay = min(delay * 2, 16)         # exponential backoff
        return False

    # =====================================================================
    # 2. THREAD JARINGAN: connect -> login -> receive loop -> reconnect
    # =====================================================================
    def _network_loop(self) -> None:
        first = True
        while not self.stopping.is_set():
            if not self._connect_with_retry():
                out(f"{RED}[net] menyerah setelah {self.retries} percobaan.{RESET}")
                self.stopping.set()
                break

            try:
                self.stream.send(make_message(P.T_LOGIN, username=self.username))
            except ConnectionClosed as exc:
                out(f"{RED}[net] gagal login: {exc}{RESET}")
                continue

            self.connected.set()
            self.last_pong = time.time()
            if not first:
                out(f"{GREEN}[net] tersambung kembali. Mengirim ulang pesan "
                    f"tertunda...{RESET}")
                self._flush_outbox()
            first = False

            self._receive_loop()                   # blocking sampai putus

            self.connected.clear()
            if self.stopping.is_set():
                break
            if not self.auto_reconnect:
                out(f"{RED}[net] koneksi terputus.{RESET}")
                self.stopping.set()
                break
            out(f"{YELLOW}[net] koneksi terputus — mencoba reconnect...{RESET}")
            time.sleep(1.0)

    def _receive_loop(self) -> None:
        while not self.stopping.is_set():
            try:
                msg = self.stream.receive()
            except ProtocolError as exc:           # frame rusak dari server
                out(f"{RED}[!] pesan server tidak valid: {exc}{RESET}")
                continue
            except ConnectionClosed:
                return
            except OSError:
                return
            self._render(msg)

    # =====================================================================
    # 3. MENAMPILKAN PESAN MASUK
    # =====================================================================
    def _render(self, msg: dict) -> None:
        t = msg.get("type")
        jam = f"{GRAY}[{P.fmt_time(msg.get('ts', time.time()))}]{RESET}"

        if t == P.T_WELCOME:
            self.room = msg.get("room", self.room)
            out(f"{jam} {GREEN}{msg.get('text')}{RESET}")
            out(f"{GRAY}       protokol v{msg.get('protocol')} | "
                f"waktu server {msg.get('server_time')}{RESET}")

        elif t == P.T_MSG:
            pengirim = msg.get("sender")
            warna = CYAN if pengirim == self.username else MAGENTA
            nama = "anda" if pengirim == self.username else pengirim
            out(f"{jam} {warna}{BOLD}{nama}{RESET}"
                f"{GRAY}@{msg.get('room')}{RESET}: {msg.get('text')}")

        elif t == P.T_PRIVATE:
            if msg.get("direction") == "out":
                out(f"{jam} {BLUE}(privat -> {msg.get('to')}){RESET} {msg.get('text')}")
            else:
                out(f"{jam} {BLUE}{BOLD}(privat dari {msg.get('sender')}){RESET} "
                    f"{msg.get('text')}")

        elif t == P.T_SYSTEM:
            out(f"{jam} {YELLOW}* {msg.get('text')}{RESET}")

        elif t == P.T_USERLIST:
            users = msg.get("users", [])
            rooms = msg.get("rooms", {})
            out(f"{jam} {BOLD}Pengguna online ({len(users)}):{RESET}")
            for u in users:
                tag = " (anda)" if u["username"] == self.username else ""
                out(f"   - {u['username']:<16} room={u['room']:<12} "
                    f"online={u['online_sec']}s{tag}")
            ringkas = ", ".join(f"{r}({n})" for r, n in rooms.items())
            out(f"   {GRAY}room aktif: {ringkas}{RESET}")

        elif t == P.T_STATS_RESULT:
            s = msg.get("stats", {})
            out(f"{jam} {BOLD}Statistik server:{RESET}")
            for k, v in s.items():
                out(f"   {k:<20}: {v}")

        elif t == P.T_PONG:
            if self.ping_sent_at:
                rtt = (time.time() - self.ping_sent_at) * 1000
                out(f"{jam} {GREEN}PONG diterima — RTT {rtt:.2f} ms{RESET}")
                self.ping_sent_at = None
            self.last_pong = time.time()

        elif t == P.T_ERROR:
            out(f"{jam} {RED}[ERROR {msg.get('code')}] {msg.get('message')}{RESET}")

        elif t == P.T_BYE:
            out(f"{jam} {GREEN}{msg.get('text')}{RESET}")
            self.stopping.set()

        else:
            out(f"{jam} {GRAY}(pesan tak dikenal: {t}){RESET}")

    # =====================================================================
    # 4. PENGIRIMAN (dengan outbox bila sedang offline)
    # =====================================================================
    def send(self, msg: dict) -> None:
        if not self.connected.is_set():
            self._queue(msg)
            return
        try:
            self.stream.send(msg)
        except ConnectionClosed as exc:
            out(f"{RED}[net] gagal mengirim ({exc}) — pesan diantrikan.{RESET}")
            self._queue(msg)
            self.connected.clear()

    def _queue(self, msg: dict) -> None:
        try:
            self.outbox.put_nowait(msg)
            out(f"{YELLOW}[net] offline — pesan disimpan di antrian "
                f"({self.outbox.qsize()}).{RESET}")
        except queue.Full:
            out(f"{RED}[net] antrian penuh, pesan dibuang.{RESET}")

    def _flush_outbox(self) -> None:
        while not self.outbox.empty():
            try:
                self.stream.send(self.outbox.get_nowait())
            except (queue.Empty, ConnectionClosed):
                break

    # =====================================================================
    # 5. HEARTBEAT — deteksi koneksi mati diam-diam
    # =====================================================================
    def _heartbeat_loop(self) -> None:
        while not self.stopping.wait(P.PING_INTERVAL):
            if not self.connected.is_set():
                continue
            self.send(make_message(P.T_PING))
            if time.time() - self.last_pong > P.PING_INTERVAL * 2.5:
                out(f"{RED}[net] server tidak merespons heartbeat — "
                    f"memutus & reconnect.{RESET}")
                try:
                    self.stream.sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    # =====================================================================
    # 6. INPUT PENGGUNA (thread utama)
    # =====================================================================
    def _handle_command(self, line: str) -> None:
        parts = line.split(" ", 2)
        cmd = parts[0].lower()

        if cmd in ("/quit", "/exit"):
            self.send(make_message(P.T_QUIT))
            time.sleep(0.3)
            self.stopping.set()

        elif cmd == "/help":
            out(f"{BOLD}Perintah:{RESET}\n"
                f"  {CYAN}<teks>{RESET}              kirim ke room saat ini\n"
                f"  {CYAN}/join <room>{RESET}        pindah room\n"
                f"  {CYAN}/w <user> <teks>{RESET}    pesan privat\n"
                f"  {CYAN}/who{RESET}                daftar user online\n"
                f"  {CYAN}/stats{RESET}              statistik server\n"
                f"  {CYAN}/ping{RESET}               ukur latensi (RTT)\n"
                f"  {CYAN}/quit{RESET}               keluar")

        elif cmd == "/join":
            if len(parts) < 2:
                out(f"{RED}pemakaian: /join <room>{RESET}")
                return
            self.room = parts[1].lower()
            self.send(make_message(P.T_JOIN, room=self.room))

        elif cmd in ("/w", "/msg"):
            if len(parts) < 3:
                out(f"{RED}pemakaian: /w <user> <teks>{RESET}")
                return
            self.send(make_message(P.T_PRIVATE, to=parts[1], text=parts[2]))

        elif cmd == "/who":
            self.send(make_message(P.T_LIST))

        elif cmd == "/stats":
            self.send(make_message(P.T_STATS))

        elif cmd == "/ping":
            self.ping_sent_at = time.time()
            self.send(make_message(P.T_PING))

        else:
            out(f"{RED}perintah '{cmd}' tidak dikenal — ketik /help{RESET}")

    def _input_loop(self) -> None:
        while not self.stopping.is_set():
            try:
                line = input()
            except (EOFError, KeyboardInterrupt):
                out(f"\n{GRAY}[net] keluar...{RESET}")
                self.send(make_message(P.T_QUIT))
                time.sleep(0.3)
                self.stopping.set()
                break

            line = line.strip()
            if not line:
                continue
            if not sys.stdin.isatty():
                # input berasal dari pipa/skrip: tampilkan gema lokal agar
                # transkrip sesi tetap terbaca (di terminal asli, teks yang
                # diketik sudah otomatis tampil).
                out(f"{GRAY}{BOLD}> {line}{RESET}")
            if line.startswith("/"):
                self._handle_command(line)
            else:
                self.send(make_message(P.T_MSG, text=line))

    # =====================================================================
    # 7. START
    # =====================================================================
    def start(self) -> None:
        out(BANNER)
        out(f"{GRAY}user: {BOLD}{self.username}{RESET}{GRAY} | server: "
            f"{self.host}:{self.port}{RESET}\n")

        threading.Thread(target=self._network_loop, daemon=True).start()
        threading.Thread(target=self._heartbeat_loop, daemon=True).start()

        if not self.connected.wait(timeout=60):
            out(f"{RED}[net] tidak dapat terhubung ke server.{RESET}")
            return

        self._input_loop()
        if self.stream:
            self.stream.close()
        out(f"{GRAY}[net] socket ditutup. Selesai.{RESET}")


def main() -> None:
    ap = argparse.ArgumentParser(description="NetChat Client (TCP)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=P.DEFAULT_PORT)
    ap.add_argument("--username", required=True)
    ap.add_argument("--retries", type=int, default=5)
    ap.add_argument("--no-reconnect", action="store_true")
    args = ap.parse_args()

    client = ChatClient(args.host, args.port, args.username,
                        retries=args.retries,
                        auto_reconnect=not args.no_reconnect)
    try:
        client.start()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
server.py — NetChat Server (TCP, multi-client, multi-thread)
============================================================
Menjalankan:
    python3 server.py                      # port default 5050
    python3 server.py --port 6000 --max-clients 20
    python3 server.py --no-monitor         # tanpa dashboard HTTP

Arsitektur:
    [Main Thread]  socket() -> bind() -> listen() -> accept() (loop)
          |
          +--> setiap koneksi baru dibungkus ClientHandler (Thread sendiri)
          +--> ThreadingHTTPServer (monitor.py) di thread terpisah

Fitur:
    * Broadcast per-room, private message, daftar user, statistik
    * Rate limiting (token bucket) -> anti flooding
    * Idle timeout + heartbeat PING/PONG -> deteksi client "mati"
    * Error handling lengkap (JSON rusak, pesan kebesaran, username ganda, dll)
    * Graceful shutdown (Ctrl+C) -> semua client diberi tahu sebelum ditutup
"""

from __future__ import annotations

import argparse
import logging
import signal
import socket
import sys
import threading
import time

import protocol as P
from protocol import (
    ConnectionClosed,
    MessageStream,
    MessageTooLarge,
    ProtocolError,
    error_message,
    make_message,
)
from monitor import MonitorServer

# ----------------------------------------------------------------------------
# LOGGING: tampil di layar sekaligus tersimpan di server.log
# ----------------------------------------------------------------------------
logger = logging.getLogger("netchat.server")


def setup_logging(logfile: str = "server.log") -> None:
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("[%(asctime)s] %(levelname)-5s %(message)s", "%H:%M:%S")
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(fmt)
    logger.addHandler(stream)
    try:
        fh = logging.FileHandler(logfile, encoding="utf-8")
        fh.setFormatter(logging.Formatter(
            "[%(asctime)s] %(levelname)-5s %(message)s", "%Y-%m-%d %H:%M:%S"))
        logger.addHandler(fh)
    except OSError as exc:               # mis. direktori read-only
        print(f"(!) tidak bisa menulis {logfile}: {exc}")


# ----------------------------------------------------------------------------
# RATE LIMITER — algoritma Token Bucket
# ----------------------------------------------------------------------------
class TokenBucket:
    """Izinkan burst `capacity` pesan, lalu isi ulang `rate` token/detik."""

    def __init__(self, capacity: int = 10, rate: float = 2.0):
        self.capacity = capacity
        self.rate = rate
        self.tokens = float(capacity)
        self.last = time.monotonic()

    def allow(self) -> bool:
        now = time.monotonic()
        self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.rate)
        self.last = now
        if self.tokens >= 1.0:
            self.tokens -= 1.0
            return True
        return False


# ----------------------------------------------------------------------------
# STATISTIK SERVER (dipakai juga oleh dashboard HTTP)
# ----------------------------------------------------------------------------
class Stats:
    def __init__(self):
        self.lock = threading.Lock()
        self.started_at = time.time()
        self.total_connections = 0
        self.active_clients = 0
        self.messages_relayed = 0
        self.private_messages = 0
        self.bytes_in = 0
        self.bytes_out = 0
        self.errors = 0

    def bump(self, field: str, n: int = 1) -> None:
        with self.lock:
            setattr(self, field, getattr(self, field) + n)

    def snapshot(self) -> dict:
        with self.lock:
            uptime = time.time() - self.started_at
            return {
                "uptime_seconds": round(uptime, 1),
                "started_at": time.strftime("%Y-%m-%d %H:%M:%S",
                                            time.localtime(self.started_at)),
                "total_connections": self.total_connections,
                "active_clients": self.active_clients,
                "messages_relayed": self.messages_relayed,
                "private_messages": self.private_messages,
                "bytes_in": self.bytes_in,
                "bytes_out": self.bytes_out,
                "errors": self.errors,
            }


# ----------------------------------------------------------------------------
# CLIENT HANDLER — satu thread untuk satu koneksi TCP
# ----------------------------------------------------------------------------
class ClientHandler(threading.Thread):
    def __init__(self, server: "ChatServer", sock: socket.socket, addr):
        super().__init__(daemon=True)
        self.server = server
        self.addr = addr                        # (ip, port) milik client
        self.stream = MessageStream(sock)
        self.username: str | None = None        # terisi setelah LOGIN sukses
        self.room = P.DEFAULT_ROOM
        self.bucket = TokenBucket()
        self.alive = True
        self.connected_at = time.time()
        sock.settimeout(server.idle_timeout)    # deteksi client "hilang"
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)  # matikan Nagle

    # -------------------- util --------------------
    @property
    def label(self) -> str:
        who = self.username or "anon"
        return f"{who}@{self.addr[0]}:{self.addr[1]}"

    def send(self, message: dict) -> bool:
        """Kirim pesan; return False bila koneksi sudah putus."""
        try:
            n = self.stream.send(message)
            self.server.stats.bump("bytes_out", n)
            return True
        except ConnectionClosed as exc:
            logger.warning("gagal kirim ke %s: %s", self.label, exc)
            self.alive = False
            return False

    def send_error(self, code: int, text: str) -> None:
        self.server.stats.bump("errors")
        logger.info("ERROR %s -> %s : %s", code, self.label, text)
        self.send(error_message(code, text))

    # -------------------- siklus hidup --------------------
    def run(self) -> None:
        logger.info("koneksi baru dari %s:%s", *self.addr)
        try:
            self._loop()
        except (socket.timeout, TimeoutError):
            logger.info("idle timeout: %s diputus", self.label)
            self.send(make_message(P.T_SYSTEM,
                                   text="Koneksi diputus: tidak ada aktivitas."))
        except MessageTooLarge as exc:
            self.send_error(P.E_PAYLOAD_TOO_LARGE, str(exc))
        except ConnectionClosed as exc:
            logger.info("koneksi putus (%s): %s", self.label, exc)
        except Exception as exc:                       # jaring pengaman terakhir
            self.server.stats.bump("errors")
            logger.exception("kesalahan tak terduga pada %s: %s", self.label, exc)
            self.send_error(P.E_SERVER_ERROR, "kesalahan internal server")
        finally:
            self._cleanup()

    def _loop(self) -> None:
        while self.alive and not self.server.shutting_down:
            try:
                msg = self.stream.receive()
            except MessageTooLarge:
                # PENTING: MessageTooLarge adalah turunan ProtocolError, jadi
                # harus ditangkap LEBIH DULU. Dilempar ulang ke run() -> ERROR
                # 413 + koneksi ditutup (proteksi habisnya memori server).
                raise
            except ProtocolError as exc:
                # JSON rusak: JANGAN putuskan koneksi, cukup beri tahu client
                self.send_error(P.E_BAD_REQUEST, f"pesan tidak valid: {exc}")
                continue

            self.server.stats.bump("bytes_in", self.stream.bytes_received)
            self.stream.bytes_received = 0

            if not self.bucket.allow():                # anti-flood
                self.send_error(P.E_RATE_LIMITED,
                                "terlalu banyak pesan, mohon melambat")
                continue

            self._dispatch(msg)

    def _dispatch(self, msg: dict) -> None:
        mtype = msg.get("type")

        if mtype == P.T_LOGIN:
            self._handle_login(msg)
            return
        if mtype == P.T_PING:                          # heartbeat
            self.send(make_message(P.T_PONG))
            return

        if self.username is None:                      # semua perintah lain wajib LOGIN
            self.send_error(P.E_UNAUTHENTICATED, "silakan LOGIN terlebih dahulu")
            return

        handlers = {
            P.T_MSG: self._handle_msg,
            P.T_PRIVATE: self._handle_private,
            P.T_JOIN: self._handle_join,
            P.T_LIST: self._handle_list,
            P.T_STATS: self._handle_stats,
            P.T_QUIT: self._handle_quit,
        }
        handler = handlers.get(mtype)
        if handler is None:
            self.send_error(P.E_NOT_FOUND, f"tipe pesan '{mtype}' tidak dikenal")
            return
        handler(msg)

    # -------------------- handler tiap perintah --------------------
    def _handle_login(self, msg: dict) -> None:
        if self.username is not None:
            self.send_error(P.E_BAD_REQUEST, "anda sudah login")
            return

        username = str(msg.get("username", "")).strip()
        if not (3 <= len(username) <= 16) or not username.replace("_", "").isalnum():
            self.send_error(P.E_BAD_REQUEST,
                            "username 3-16 karakter, hanya huruf/angka/underscore")
            return

        if not self.server.register(username, self):   # cek tabrakan nama
            self.send_error(P.E_USERNAME_TAKEN,
                            f"username '{username}' sedang dipakai")
            return

        self.username = username
        self.server.join_room(self, P.DEFAULT_ROOM)
        logger.info("LOGIN sukses: %s", self.label)

        self.send(make_message(
            P.T_WELCOME,
            username=username,
            room=self.room,
            protocol=P.PROTOCOL_VERSION,
            server_time=time.strftime("%Y-%m-%d %H:%M:%S"),
            text=f"Selamat datang, {username}! Anda berada di room '{self.room}'.",
        ))
        self.server.broadcast(
            self.room,
            make_message(P.T_SYSTEM, text=f"{username} bergabung ke room."),
            exclude=self,
        )

    def _handle_msg(self, msg: dict) -> None:
        text = str(msg.get("text", "")).strip()
        if not text:
            self.send_error(P.E_BAD_REQUEST, "field 'text' kosong")
            return
        if len(text) > P.MAX_TEXT_LENGTH:
            self.send_error(P.E_PAYLOAD_TOO_LARGE,
                            f"teks maksimal {P.MAX_TEXT_LENGTH} karakter")
            return

        out = make_message(P.T_MSG, sender=self.username, room=self.room, text=text)
        n = self.server.broadcast(self.room, out)      # termasuk pengirim (echo)
        self.server.stats.bump("messages_relayed", n)
        logger.info("MSG [%s] %s: %s", self.room, self.username, text[:60])

    def _handle_private(self, msg: dict) -> None:
        target = str(msg.get("to", "")).strip()
        text = str(msg.get("text", "")).strip()
        if not target or not text:
            self.send_error(P.E_BAD_REQUEST, "field 'to' dan 'text' wajib diisi")
            return

        dest = self.server.find(target)
        if dest is None:
            self.send_error(P.E_NOT_FOUND, f"user '{target}' tidak ditemukan/offline")
            return

        dest.send(make_message(P.T_PRIVATE, sender=self.username,
                               to=target, text=text, direction="in"))
        self.send(make_message(P.T_PRIVATE, sender=self.username,
                               to=target, text=text, direction="out"))
        self.server.stats.bump("private_messages")
        logger.info("PRIVATE %s -> %s", self.username, target)

    def _handle_join(self, msg: dict) -> None:
        room = str(msg.get("room", "")).strip().lower()
        if not room or len(room) > 20:
            self.send_error(P.E_BAD_REQUEST, "nama room 1-20 karakter")
            return
        if room == self.room:
            self.send(make_message(P.T_SYSTEM, text=f"Anda sudah di room '{room}'."))
            return

        old = self.room
        self.server.broadcast(
            old, make_message(P.T_SYSTEM,
                              text=f"{self.username} pindah ke room '{room}'."),
            exclude=self)
        self.server.join_room(self, room)
        self.send(make_message(P.T_SYSTEM, text=f"Anda masuk ke room '{room}'."))
        self.server.broadcast(
            room, make_message(P.T_SYSTEM,
                               text=f"{self.username} bergabung ke room."),
            exclude=self)
        logger.info("JOIN %s: %s -> %s", self.username, old, room)

    def _handle_list(self, _msg: dict) -> None:
        users, rooms = self.server.directory()
        self.send(make_message(P.T_USERLIST, users=users, rooms=rooms,
                               your_room=self.room))

    def _handle_stats(self, _msg: dict) -> None:
        self.send(make_message(P.T_STATS_RESULT, stats=self.server.stats.snapshot()))

    def _handle_quit(self, _msg: dict) -> None:
        self.send(make_message(P.T_BYE, text="Sampai jumpa!"))
        self.alive = False

    # -------------------- pembersihan --------------------
    def _cleanup(self) -> None:
        self.alive = False
        self.stream.close()
        if self.username:
            self.server.unregister(self)
            self.server.broadcast(
                self.room,
                make_message(P.T_SYSTEM, text=f"{self.username} keluar dari chat."),
            )
        self.server.stats.bump("active_clients", -1)
        durasi = time.time() - self.connected_at
        logger.info("koneksi ditutup: %s (durasi %.1fs)", self.label, durasi)


# ----------------------------------------------------------------------------
# CHAT SERVER — mengelola socket listener + state bersama
# ----------------------------------------------------------------------------
class ChatServer:
    def __init__(self, host: str, port: int, max_clients: int = 50,
                 idle_timeout: int = P.IDLE_TIMEOUT):
        self.host = host
        self.port = port
        self.max_clients = max_clients
        self.idle_timeout = idle_timeout

        self.sock: socket.socket | None = None
        self.shutting_down = False
        self.stats = Stats()

        self._lock = threading.RLock()              # melindungi state bersama
        self._clients: dict[str, ClientHandler] = {}      # username -> handler
        self._rooms: dict[str, set[ClientHandler]] = {}   # room -> {handler}

    # -------------------- state bersama (thread-safe) --------------------
    def register(self, username: str, handler: ClientHandler) -> bool:
        with self._lock:
            if username.lower() in {u.lower() for u in self._clients}:
                return False
            self._clients[username] = handler
            return True

    def unregister(self, handler: ClientHandler) -> None:
        with self._lock:
            self._clients.pop(handler.username, None)
            for members in self._rooms.values():
                members.discard(handler)
            for room in [r for r, m in self._rooms.items() if not m]:
                del self._rooms[room]

    def join_room(self, handler: ClientHandler, room: str) -> None:
        with self._lock:
            for members in self._rooms.values():
                members.discard(handler)
            self._rooms.setdefault(room, set()).add(handler)
            handler.room = room

    def find(self, username: str) -> ClientHandler | None:
        with self._lock:
            for name, h in self._clients.items():
                if name.lower() == username.lower():
                    return h
        return None

    def directory(self) -> tuple[list, dict]:
        with self._lock:
            users = sorted(
                [{"username": h.username, "room": h.room,
                  "online_sec": round(time.time() - h.connected_at)}
                 for h in self._clients.values()],
                key=lambda u: u["username"])
            rooms = {r: len(m) for r, m in sorted(self._rooms.items())}
        return users, rooms

    def broadcast(self, room: str, message: dict,
                  exclude: ClientHandler | None = None) -> int:
        """Kirim satu pesan ke semua anggota room. Return jumlah penerima."""
        with self._lock:
            targets = [h for h in self._rooms.get(room, set())
                       if h is not exclude and h.alive and h.username]
        terkirim = 0
        for h in targets:
            if h.send(message):        # kegagalan 1 client tidak menjatuhkan yang lain
                terkirim += 1
        return terkirim

    def broadcast_all(self, message: dict) -> None:
        with self._lock:
            targets = list(self._clients.values())
        for h in targets:
            h.send(message)

    # -------------------- loop utama --------------------
    def serve_forever(self) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # SO_REUSEADDR: port bisa langsung dipakai lagi setelah restart (TIME_WAIT)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.sock.bind((self.host, self.port))
        except OSError as exc:
            logger.error("gagal bind ke %s:%s -> %s", self.host, self.port, exc)
            raise SystemExit(1)

        self.sock.listen(16)              # backlog antrian koneksi
        self.sock.settimeout(1.0)         # agar Ctrl+C tetap responsif

        logger.info("Server TCP siap di %s:%s (LAN: %s)",
                    self.host, self.port, P.local_ip())
        logger.info("Batas client: %s | idle timeout: %ss",
                    self.max_clients, self.idle_timeout)

        while not self.shutting_down:
            try:
                conn, addr = self.sock.accept()
            except (socket.timeout, TimeoutError):
                continue                                    # cek shutting_down lagi
            except OSError as exc:
                if not self.shutting_down:
                    logger.error("accept() gagal: %s", exc)
                break

            with self._lock:
                penuh = len(self._clients) >= self.max_clients
            if penuh:
                logger.warning("server penuh, tolak %s:%s", *addr)
                try:
                    MessageStream(conn).send(
                        error_message(P.E_SERVER_FULL, "server penuh, coba lagi nanti"))
                finally:
                    conn.close()
                self.stats.bump("errors")
                continue

            self.stats.bump("total_connections")
            self.stats.bump("active_clients")
            ClientHandler(self, conn, addr).start()

    def shutdown(self) -> None:
        if self.shutting_down:
            return
        self.shutting_down = True
        logger.info("Shutdown diminta -> memberi tahu semua client...")
        self.broadcast_all(make_message(
            P.T_SYSTEM, text="Server akan dimatikan. Koneksi ditutup."))
        time.sleep(0.2)                       # beri waktu paket terakhir terkirim
        with self._lock:
            handlers = list(self._clients.values())
        for h in handlers:
            h.alive = False
            h.stream.close()
        if self.sock:
            self.sock.close()
        logger.info("Server berhenti. Statistik akhir: %s", self.stats.snapshot())


# ----------------------------------------------------------------------------
# ENTRY POINT
# ----------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description="NetChat Server (TCP)")
    ap.add_argument("--host", default=P.DEFAULT_HOST)
    ap.add_argument("--port", type=int, default=P.DEFAULT_PORT)
    ap.add_argument("--max-clients", type=int, default=50)
    ap.add_argument("--idle-timeout", type=int, default=P.IDLE_TIMEOUT)
    ap.add_argument("--http-port", type=int, default=P.DEFAULT_HTTP_PORT)
    ap.add_argument("--no-monitor", action="store_true",
                    help="jangan jalankan dashboard HTTP")
    ap.add_argument("--log", default="server.log")
    args = ap.parse_args()

    setup_logging(args.log)
    print("=" * 62)
    print("  NetChat Server  |  protokol TCP  |  versi", P.PROTOCOL_VERSION)
    print("=" * 62)

    server = ChatServer(args.host, args.port, args.max_clients, args.idle_timeout)

    monitor = None
    if not args.no_monitor:
        monitor = MonitorServer(server, args.http_port)
        if monitor.start():
            logger.info("Dashboard HTTP: http://%s:%s/", P.local_ip(), args.http_port)

    def on_signal(_sig, _frm):
        print()
        server.shutdown()
        if monitor:
            monitor.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, on_signal)      # Ctrl+C
    signal.signal(signal.SIGTERM, on_signal)     # kill

    try:
        server.serve_forever()
    finally:
        server.shutdown()
        if monitor:
            monitor.stop()


if __name__ == "__main__":
    main()

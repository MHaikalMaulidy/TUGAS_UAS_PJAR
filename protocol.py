#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
protocol.py — Definisi Protokol Aplikasi "NetChat"
===================================================
Modul ini dipakai bersama (shared) oleh server.py dan client.py.

FORMAT PESAN: NDJSON (Newline-Delimited JSON) di atas TCP
    <objek JSON UTF-8>\n

MENGAPA PERLU "FRAMING"?
    TCP adalah protokol *stream of bytes*, bukan message-oriented. Satu kali
    pemanggilan socket.recv() bisa menghasilkan:
        (a) hanya SEBAGIAN pesan  -> partial read
        (b) BEBERAPA pesan sekaligus menempel -> message coalescing
    Karena itu batas antar pesan harus kita definisikan sendiri. NetChat
    memakai karakter newline ('\n') sebagai delimiter, dan class MessageStream
    melakukan buffering sampai satu frame utuh terkumpul.

Author : (nama mahasiswa)
Mata Kuliah : Pemrograman Jaringan
"""

from __future__ import annotations

import json
import socket
import threading
import time

# ----------------------------------------------------------------------------
# KONSTANTA PROTOKOL
# ----------------------------------------------------------------------------
PROTOCOL_VERSION = "1.0"
ENCODING = "utf-8"

DEFAULT_HOST = "0.0.0.0"      # server mendengarkan di semua interface
DEFAULT_PORT = 5050           # port TCP untuk layanan chat
DEFAULT_HTTP_PORT = 8080      # port HTTP untuk dashboard monitoring

MAX_FRAME_SIZE = 8192         # ukuran maksimum 1 pesan (byte) -> proteksi memori
MAX_TEXT_LENGTH = 2000        # panjang maksimum teks chat (karakter)
RECV_CHUNK = 4096             # ukuran buffer sekali recv()

PING_INTERVAL = 20            # detik: client mengirim PING tiap 20 detik
IDLE_TIMEOUT = 90             # detik: server memutus client yang tidak bersuara
DEFAULT_ROOM = "umum"

# ----------------------------------------------------------------------------
# JENIS PESAN (message type)
# ----------------------------------------------------------------------------
# Client -> Server
T_LOGIN = "LOGIN"          # {"type":"LOGIN","username":"andi"}
T_MSG = "MSG"              # {"type":"MSG","text":"halo"}          (broadcast ke room)
T_PRIVATE = "PRIVATE"      # {"type":"PRIVATE","to":"budi","text":"hai"}
T_JOIN = "JOIN"            # {"type":"JOIN","room":"kelompok1"}
T_LIST = "LIST"            # {"type":"LIST"}
T_STATS = "STATS"          # {"type":"STATS"}
T_PING = "PING"            # {"type":"PING"}
T_QUIT = "QUIT"            # {"type":"QUIT"}

# Server -> Client
T_WELCOME = "WELCOME"
T_SYSTEM = "SYSTEM"
T_USERLIST = "USERLIST"
T_STATS_RESULT = "STATS_RESULT"
T_PONG = "PONG"
T_ERROR = "ERROR"
T_BYE = "BYE"

# ----------------------------------------------------------------------------
# KODE ERROR (mirip HTTP status code agar mudah dibaca)
# ----------------------------------------------------------------------------
E_BAD_REQUEST = 400        # JSON tidak valid / field wajib tidak ada
E_UNAUTHENTICATED = 401    # mengirim perintah sebelum LOGIN
E_NOT_FOUND = 404          # user/tipe pesan tidak dikenal
E_USERNAME_TAKEN = 409     # username sudah dipakai
E_PAYLOAD_TOO_LARGE = 413  # pesan melebihi MAX_FRAME_SIZE
E_RATE_LIMITED = 429       # terlalu banyak pesan (anti-spam / anti-flood)
E_SERVER_ERROR = 500       # kesalahan internal server
E_SERVER_FULL = 503        # jumlah client sudah mencapai batas


# ----------------------------------------------------------------------------
# EXCEPTION KHUSUS
# ----------------------------------------------------------------------------
class ProtocolError(Exception):
    """Frame diterima tetapi isinya tidak sesuai aturan protokol."""


class MessageTooLarge(ProtocolError):
    """Frame melebihi MAX_FRAME_SIZE (indikasi serangan/bug)."""


class ConnectionClosed(Exception):
    """Koneksi TCP ditutup oleh lawan bicara atau putus di tengah jalan."""


# ----------------------------------------------------------------------------
# ENCODE / DECODE
# ----------------------------------------------------------------------------
def make_message(msg_type: str, **fields) -> dict:
    """Membuat dict pesan lengkap dengan timestamp server/client."""
    msg = {"type": msg_type, "ts": round(time.time(), 3)}
    msg.update(fields)
    return msg


def encode(message: dict) -> bytes:
    """dict -> bytes siap kirim (JSON + newline)."""
    raw = json.dumps(message, ensure_ascii=False, separators=(",", ":"))
    return raw.encode(ENCODING) + b"\n"


def decode(line: bytes) -> dict:
    """bytes satu frame -> dict. Melempar ProtocolError bila tidak valid."""
    try:
        obj = json.loads(line.decode(ENCODING))
    except UnicodeDecodeError as exc:
        raise ProtocolError(f"encoding bukan UTF-8: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ProtocolError(f"JSON tidak valid: {exc.msg}") from exc

    if not isinstance(obj, dict):
        raise ProtocolError("frame harus berupa objek JSON")
    if "type" not in obj:
        raise ProtocolError("field 'type' wajib ada")
    return obj


def error_message(code: int, text: str) -> dict:
    """Shortcut membuat pesan ERROR."""
    return make_message(T_ERROR, code=code, message=text)


def fmt_time(ts: float) -> str:
    """Timestamp epoch -> HH:MM:SS untuk ditampilkan di layar."""
    return time.strftime("%H:%M:%S", time.localtime(ts))


# ----------------------------------------------------------------------------
# MESSAGE STREAM — inti dari framing TCP
# ----------------------------------------------------------------------------
class MessageStream:
    """
    Membungkus socket TCP agar bisa mengirim/menerima *pesan* (bukan byte).

    - send(dict)    : serialisasi + sendall() (thread-safe, dilindungi Lock)
    - receive()     : mengumpulkan byte sampai ketemu '\n', lalu parse JSON
    - Statistik byte masuk/keluar dicatat untuk kebutuhan monitoring.
    """

    def __init__(self, sock: socket.socket, max_size: int = MAX_FRAME_SIZE):
        self.sock = sock
        self.max_size = max_size
        self._buffer = bytearray()
        self._send_lock = threading.Lock()
        self.bytes_sent = 0
        self.bytes_received = 0

    # ---------------- pengiriman ----------------
    def send(self, message: dict) -> int:
        data = encode(message)
        with self._send_lock:              # cegah 2 thread menulis bersamaan
            try:
                self.sock.sendall(data)    # sendall = jamin semua byte terkirim
            except OSError as exc:         # BrokenPipe, ConnectionReset, dll
                raise ConnectionClosed(f"gagal mengirim: {exc}") from exc
        self.bytes_sent += len(data)
        return len(data)

    # ---------------- penerimaan ----------------
    def receive(self) -> dict:
        """
        Mengembalikan SATU pesan utuh.
        Melempar: ConnectionClosed, MessageTooLarge, ProtocolError, TimeoutError
        """
        while True:
            # 1) apakah di buffer sudah ada frame utuh (ditandai '\n')?
            idx = self._buffer.find(b"\n")
            if idx >= 0:
                line = bytes(self._buffer[:idx])
                del self._buffer[: idx + 1]     # sisa byte dipertahankan
                return decode(line)

            # 2) proteksi: buffer membengkak tanpa newline -> tolak
            if len(self._buffer) > self.max_size:
                raise MessageTooLarge(
                    f"frame melebihi {self.max_size} byte tanpa delimiter"
                )

            # 3) ambil byte berikutnya dari jaringan
            try:
                chunk = self.sock.recv(RECV_CHUNK)
            except (socket.timeout, TimeoutError):
                raise                                   # ditangani pemanggil
            except OSError as exc:
                raise ConnectionClosed(f"koneksi terputus: {exc}") from exc

            if not chunk:                               # recv() b'' = FIN diterima
                raise ConnectionClosed("peer menutup koneksi")

            self.bytes_received += len(chunk)
            self._buffer.extend(chunk)

    # ---------------- penutupan ----------------
    def close(self) -> None:
        """
        Graceful close (four-way handshake TCP):
        kirim FIN dulu, kuras sisa data masuk, baru tutup socket.
        Tujuannya agar pesan terakhir (mis. ERROR 413) tetap sampai ke peer
        dan tidak hilang karena TCP RST.
        """
        try:
            self.sock.shutdown(socket.SHUT_WR)
            self.sock.settimeout(0.5)
            while self.sock.recv(RECV_CHUNK):
                pass
        except OSError:
            pass
        finally:
            try:
                self.sock.close()
            except OSError:
                pass


def local_ip() -> str:
    """Menebak alamat IP LAN mesin ini (untuk info koneksi antar-perangkat)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))          # tidak mengirim paket apa pun
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
webgateway.py — Jembatan WebSocket <-> TCP untuk NetChat
=========================================================
Browser TIDAK BISA membuka socket TCP mentah; ia hanya bisa HTTP dan WebSocket.
Agar frontend web dapat berkomunikasi dengan server chat (TCP port 5050),
dibutuhkan sebuah "gateway" yang menerjemahkan dua protokol:

    Browser  <--WebSocket-->  webgateway.py  <--TCP + NDJSON-->  server.py
    (index.html)               (file ini)                        (tak diubah)

Untuk tiap koneksi WebSocket dari browser, gateway membuka SATU koneksi TCP
baru ke server chat, lalu menyalurkan pesan dua arah:
    - pesan JSON dari browser  -> dikirim sebagai satu baris NDJSON ke server
    - baris NDJSON dari server  -> dikirim sebagai frame teks WebSocket ke browser

Karena isi pesan pada kedua sisi sama-sama JSON, gateway hanya perlu
menambah/melepas "framing" (newline untuk TCP, frame WebSocket untuk browser)
tanpa mengubah isi pesan. Protokol WebSocket (RFC 6455) di sini
diimplementasikan memakai PUSTAKA STANDAR saja (tanpa dependensi eksternal).

Selain WebSocket, gateway juga melayani berkas statis frontend (index.html)
lewat HTTP biasa, sehingga cukup satu perintah untuk menyalakannya.

Cara pakai:
    python3 server.py            # terminal 1: server chat (TCP 5050)
    python3 webgateway.py        # terminal 2: gateway (HTTP + WS di 8000)
    lalu buka  http://localhost:8000  di browser.

Mata Kuliah : Pemrograman Jaringan
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import socket
import struct
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import protocol as P
from protocol import MessageStream

# ---------------------------------------------------------------------------
# Konfigurasi (diisi dari argumen baris perintah di main())
# ---------------------------------------------------------------------------
CHAT_HOST = "127.0.0.1"     # alamat server chat TCP
CHAT_PORT = P.DEFAULT_PORT  # 5050
HTML_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "web", "index.html")

# GUID standar WebSocket (RFC 6455 pasal 4.2.2) untuk menghitung kunci balasan.
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

# Opcode frame WebSocket
OP_TEXT = 0x1
OP_BINARY = 0x2
OP_CLOSE = 0x8
OP_PING = 0x9
OP_PONG = 0xA


def ws_accept_key(client_key: str) -> str:
    """Hitung nilai header Sec-WebSocket-Accept dari Sec-WebSocket-Key client."""
    digest = hashlib.sha1((client_key + WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


# ---------------------------------------------------------------------------
# Endpoint WebSocket sisi server — pembacaan & penulisan frame (RFC 6455)
# ---------------------------------------------------------------------------
class WSEndpoint:
    """Membungkus satu koneksi WebSocket di atas rfile/wfile milik handler HTTP.

    Frame dari client SELALU ter-mask (wajib per spec); frame dari server ke
    client TIDAK boleh di-mask. Penulisan dilindungi lock karena ada dua thread
    (thread pembaca TCP dan thread utama) yang dapat menulis ke socket yang sama.
    """

    def __init__(self, handler: BaseHTTPRequestHandler):
        self.rfile = handler.rfile
        self.wfile = handler.wfile
        self.conn = handler.connection
        self._wlock = threading.Lock()

    # ---- baca ----
    def _read_exact(self, n: int) -> bytes:
        if n == 0:
            return b""
        data = self.rfile.read(n)
        if not data or len(data) < n:
            raise ConnectionError("koneksi WebSocket ditutup di tengah frame")
        return data

    def _read_frame(self):
        """Baca satu frame mentah. Return (fin, opcode, payload_bytes)."""
        b0, b1 = self._read_exact(2)
        fin = bool(b0 & 0x80)
        opcode = b0 & 0x0F
        masked = bool(b1 & 0x80)
        length = b1 & 0x7F

        if length == 126:
            length = struct.unpack(">H", self._read_exact(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", self._read_exact(8))[0]

        # Batasi ukuran agar sejalan dengan proteksi memori server (8 KB).
        if length > P.MAX_FRAME_SIZE:
            raise ConnectionError(f"frame WebSocket terlalu besar ({length} byte)")

        mask = self._read_exact(4) if masked else None
        payload = bytearray(self._read_exact(length))
        if mask:
            for i in range(len(payload)):
                payload[i] ^= mask[i % 4]
        return fin, opcode, bytes(payload)

    def read_message(self):
        """Baca satu pesan lengkap (menggabungkan frame terfragmentasi).

        Frame kontrol (ping/pong/close) ditangani transparan di sini.
        Return (opcode, data_bytes); untuk penutupan return (OP_CLOSE, b"").
        """
        fragments = bytearray()
        msg_opcode = None
        while True:
            fin, opcode, payload = self._read_frame()
            if opcode == OP_CLOSE:
                return OP_CLOSE, b""
            if opcode == OP_PING:
                self.send(payload, OP_PONG)   # balas ping dengan pong
                continue
            if opcode == OP_PONG:
                continue
            if opcode == 0x0:                 # continuation
                fragments += payload
            else:                             # awal pesan data baru
                msg_opcode = opcode
                fragments += payload
            if fin:
                return msg_opcode, bytes(fragments)

    # ---- tulis ----
    def send(self, data, opcode: int = OP_TEXT) -> None:
        if isinstance(data, str):
            data = data.encode("utf-8")
        header = bytearray()
        header.append(0x80 | opcode)          # FIN=1 + opcode
        n = len(data)
        if n < 126:
            header.append(n)                  # tanpa mask (bit mask = 0)
        elif n < 65536:
            header.append(126)
            header += struct.pack(">H", n)
        else:
            header.append(127)
            header += struct.pack(">Q", n)
        frame = bytes(header) + data
        with self._wlock:
            self.wfile.write(frame)
            self.wfile.flush()

    def send_text(self, text: str) -> None:
        self.send(text, OP_TEXT)

    def close(self) -> None:
        try:
            self.send(b"", OP_CLOSE)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Inti jembatan: satu WebSocket <-> satu koneksi TCP ke server chat
# ---------------------------------------------------------------------------
def bridge(ws: WSEndpoint, peer: str) -> None:
    # 1) Buka koneksi TCP ke server chat.
    try:
        tcp = socket.create_connection((CHAT_HOST, CHAT_PORT), timeout=10)
        tcp.settimeout(None)
    except OSError as exc:
        # Beri tahu browser dengan bahasa yang jelas, lalu tutup.
        ws.send_text(json.dumps({
            "type": P.T_ERROR,
            "code": P.E_SERVER_FULL,
            "message": (f"Gateway tidak bisa terhubung ke server chat "
                        f"{CHAT_HOST}:{CHAT_PORT}. Pastikan server.py sudah "
                        f"berjalan. ({exc})"),
        }, ensure_ascii=False))
        ws.close()
        return

    stream = MessageStream(tcp)
    stop = threading.Event()

    # Thread: server chat (TCP) -> browser (WebSocket)
    def pump_tcp_to_ws():
        try:
            while not stop.is_set():
                msg = stream.receive()                       # dict
                ws.send_text(json.dumps(msg, ensure_ascii=False))
        except Exception:
            pass
        finally:
            stop.set()
            try:
                ws.conn.shutdown(socket.SHUT_RDWR)           # bangunkan thread baca WS
            except Exception:
                pass

    reader = threading.Thread(target=pump_tcp_to_ws,
                              name=f"tcp->ws {peer}", daemon=True)
    reader.start()

    # Thread utama koneksi ini: browser (WebSocket) -> server chat (TCP)
    try:
        while not stop.is_set():
            opcode, data = ws.read_message()
            if opcode == OP_CLOSE:
                break
            if opcode != OP_TEXT:                            # abaikan biner
                continue
            text = data.decode("utf-8", "replace").strip()
            if not text:
                continue
            try:
                obj = json.loads(text)
            except json.JSONDecodeError:
                ws.send_text(json.dumps({
                    "type": P.T_ERROR, "code": P.E_BAD_REQUEST,
                    "message": "pesan dari browser bukan JSON yang valid",
                }, ensure_ascii=False))
                continue
            stream.send(obj)                                 # teruskan apa adanya
    except Exception:
        pass
    finally:
        stop.set()
        try:
            stream.close()
        except Exception:
            pass
        try:
            tcp.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# HTTP handler: melayani frontend + upgrade WebSocket
# ---------------------------------------------------------------------------
class GatewayHandler(BaseHTTPRequestHandler):
    server_version = "NetChatGateway/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        # Log ringkas ke stderr.
        sys.stderr.write("[gateway] %s - %s\n" % (self.address_string(), fmt % args))

    def _send_bytes(self, body: bytes, content_type: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?", 1)[0]

        # --- Upgrade ke WebSocket ---
        if path == "/ws":
            key = self.headers.get("Sec-WebSocket-Key")
            upgrade = (self.headers.get("Upgrade") or "").lower()
            if not key or upgrade != "websocket":
                self._send_bytes(b"Expected WebSocket upgrade",
                                 "text/plain; charset=utf-8", 400)
                return
            # Kirim handshake 101 Switching Protocols.
            self.send_response(101, "Switching Protocols")
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.send_header("Sec-WebSocket-Accept", ws_accept_key(key))
            self.end_headers()
            self.wfile.flush()
            # Alihkan koneksi ini menjadi jembatan (memblokir sampai putus).
            ws = WSEndpoint(self)
            self.close_connection = True
            bridge(ws, self.address_string())
            return

        # --- Endpoint kesehatan sederhana ---
        if path == "/health":
            body = json.dumps({
                "status": "ok",
                "chat_target": f"{CHAT_HOST}:{CHAT_PORT}",
            }).encode("utf-8")
            self._send_bytes(body, "application/json; charset=utf-8")
            return

        # --- Berkas statis frontend ---
        if path in ("/", "/index.html"):
            try:
                with open(HTML_PATH, "rb") as fh:
                    body = fh.read()
            except FileNotFoundError:
                self._send_bytes(
                    f"index.html tidak ditemukan di {HTML_PATH}".encode("utf-8"),
                    "text/plain; charset=utf-8", 404)
                return
            self._send_bytes(body, "text/html; charset=utf-8")
            return

        self._send_bytes(b"404 Not Found", "text/plain; charset=utf-8", 404)


def main():
    global CHAT_HOST, CHAT_PORT

    ap = argparse.ArgumentParser(
        description="Gateway WebSocket<->TCP untuk frontend NetChat.")
    ap.add_argument("--host", default="0.0.0.0",
                    help="alamat bind gateway (default: semua interface)")
    ap.add_argument("--port", type=int, default=8000,
                    help="port HTTP+WebSocket gateway (default: 8000)")
    ap.add_argument("--chat-host", default="127.0.0.1",
                    help="alamat server chat TCP (default: 127.0.0.1)")
    ap.add_argument("--chat-port", type=int, default=P.DEFAULT_PORT,
                    help=f"port server chat TCP (default: {P.DEFAULT_PORT})")
    args = ap.parse_args()

    CHAT_HOST = args.chat_host
    CHAT_PORT = args.chat_port

    httpd = ThreadingHTTPServer((args.host, args.port), GatewayHandler)
    shown = "localhost" if args.host in ("0.0.0.0", "") else args.host
    print("=" * 62)
    print("  NetChat Web Gateway")
    print("=" * 62)
    print(f"  Frontend    : http://{shown}:{args.port}")
    print(f"  WebSocket   : ws://{shown}:{args.port}/ws")
    print(f"  Server chat : {CHAT_HOST}:{CHAT_PORT} (TCP)")
    print(f"  index.html  : {HTML_PATH}")
    print("-" * 62)
    print("  Tekan Ctrl+C untuk berhenti.")
    print("=" * 62)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[gateway] dimatikan.")
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()

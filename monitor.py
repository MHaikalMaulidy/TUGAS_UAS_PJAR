#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
monitor.py — Dashboard Monitoring berbasis HTTP
===============================================
Modul tambahan yang berjalan di thread terpisah di dalam proses server.
Membuktikan bahwa aplikasi memakai DUA protokol sekaligus:

    * TCP socket mentah  -> untuk layanan chat (real-time, stateful)
    * HTTP (di atas TCP) -> untuk monitoring (request-response, stateless)

Endpoint:
    GET /         -> halaman HTML dashboard (auto-refresh 3 detik)
    GET /stats    -> statistik server dalam format JSON
    GET /users    -> daftar user & room dalam format JSON
    GET /health   -> health check sederhana {"status":"ok"}
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HTML_PAGE = """<!doctype html>
<html lang="id"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="3">
<title>NetChat Monitor</title>
<style>
 body{font-family:system-ui,Segoe UI,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:32px}
 h1{margin:0 0 4px;font-size:22px} p.sub{color:#94a3b8;margin:0 0 24px;font-size:13px}
 .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:14px;margin-bottom:26px}
 .card{background:#1e293b;border:1px solid #334155;border-radius:10px;padding:14px 16px}
 .card b{display:block;font-size:26px;color:#38bdf8} .card span{font-size:12px;color:#94a3b8}
 table{width:100%;border-collapse:collapse;background:#1e293b;border-radius:10px;overflow:hidden}
 th,td{padding:9px 14px;text-align:left;font-size:13px;border-bottom:1px solid #334155}
 th{background:#334155;color:#cbd5e1} .ok{color:#4ade80}
</style></head><body>
<h1>NetChat Server Monitor</h1>
<p class="sub">Protokol chat: TCP &middot; Protokol dashboard: HTTP &middot; auto-refresh 3 detik</p>
<div class="grid">
  <div class="card"><b>{{active_clients}}</b><span>Client aktif</span></div>
  <div class="card"><b>{{total_connections}}</b><span>Total koneksi</span></div>
  <div class="card"><b>{{messages_relayed}}</b><span>Pesan diteruskan</span></div>
  <div class="card"><b>{{private_messages}}</b><span>Pesan privat</span></div>
  <div class="card"><b>{{errors}}</b><span>Error tertangani</span></div>
  <div class="card"><b>{{uptime_seconds}}s</b><span>Uptime</span></div>
</div>
<table>
 <tr><th>Username</th><th>Room</th><th>Online (detik)</th><th>Status</th></tr>
 {{rows}}
</table>
</body></html>"""


def render_page(stats: dict, rows: str) -> str:
    """Isi template HTML.

    CATATAN: sengaja TIDAK memakai str.format() karena blok CSS mengandung
    kurung kurawal '{' '}' yang akan dianggap placeholder dan memicu
    KeyError -> request '/' gagal. Bug ini ditemukan saat pengujian.
    """
    halaman = HTML_PAGE
    for kunci, nilai in stats.items():
        halaman = halaman.replace("{{" + kunci + "}}", str(nilai))
    return halaman.replace("{{rows}}", rows)


class _Handler(BaseHTTPRequestHandler):
    server_version = "NetChatMonitor/1.0"
    chat_server = None                     # di-inject saat MonitorServer dibuat

    def _reply(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:                              # noqa: N802
        cs = self.chat_server
        path = self.path.split("?")[0]

        if path == "/health":
            self._reply(200, b'{"status":"ok"}', "application/json")

        elif path == "/stats":
            body = json.dumps(cs.stats.snapshot(), indent=2).encode()
            self._reply(200, body, "application/json")

        elif path == "/users":
            users, rooms = cs.directory()
            body = json.dumps({"users": users, "rooms": rooms},
                              indent=2).encode()
            self._reply(200, body, "application/json")

        elif path == "/":
            stats = cs.stats.snapshot()
            users, _ = cs.directory()
            rows = "".join(
                f"<tr><td>{u['username']}</td><td>{u['room']}</td>"
                f"<td>{u['online_sec']}</td><td class='ok'>online</td></tr>"
                for u in users
            ) or "<tr><td colspan=4>belum ada client terhubung</td></tr>"
            page = render_page(stats, rows)
            self._reply(200, page.encode("utf-8"), "text/html; charset=utf-8")

        else:
            self._reply(404, b'{"error":"not found"}', "application/json")

    # matikan log bawaan http.server agar tidak mengotori layar chat
    def log_message(self, *_args) -> None:
        pass


class MonitorServer:
    """Membungkus ThreadingHTTPServer agar mudah start/stop dari server chat."""

    def __init__(self, chat_server, port: int):
        self.port = port
        self.httpd: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        _Handler.chat_server = chat_server

    def start(self) -> bool:
        try:
            self.httpd = ThreadingHTTPServer(("0.0.0.0", self.port), _Handler)
        except OSError as exc:                 # mis. port sudah dipakai
            print(f"(!) dashboard HTTP tidak aktif (port {self.port}): {exc}")
            return False
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return True

    def stop(self) -> None:
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None

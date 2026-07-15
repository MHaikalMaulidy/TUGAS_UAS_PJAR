#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tools/make_diagrams.py — Membuat diagram untuk laporan:
    1. arsitektur.png        — arsitektur sistem client-server
    2. flowchart_server.png  — alur kerja server
    3. flowchart_client.png  — alur kerja client
    4. sequence.png          — diagram komunikasi (urutan pesan)
"""
from __future__ import annotations

import os
import subprocess
import textwrap

OUT = "/home/claude/out/diagrams"
os.makedirs(OUT, exist_ok=True)

FONT = "DejaVu Sans"

# ============================================================================
# 1. ARSITEKTUR SISTEM (graphviz)
# ============================================================================
ARSITEKTUR = f"""
digraph arsitektur {{
  graph [rankdir=TB, fontname="{FONT}", splines=spline, nodesep=0.45,
         ranksep=0.55, bgcolor="white", pad=0.3];
  node  [fontname="{FONT}", fontsize=11, shape=box, style="rounded,filled",
         color="#94a3b8", penwidth=1.1, margin="0.14,0.09"];
  edge  [fontname="{FONT}", fontsize=9, color="#64748b", penwidth=1.1];

  subgraph cluster_client {{
    label="SISI CLIENT  —  proses/perangkat terpisah";
    fontsize=12; fontcolor="#1e293b"; color="#cbd5e1";
    style="rounded,filled"; fillcolor="#f8fafc"; margin=12;

    c1 [label="Client 1  (andi)\\nclient.py\\n\\u2022 thread input\\n\\u2022 thread receiver\\n\\u2022 thread heartbeat",
        fillcolor="#dbeafe"];
    c2 [label="Client 2  (budi)\\nclient.py", fillcolor="#dbeafe"];
    c3 [label="Client 3  (citra)\\nclient.py", fillcolor="#dbeafe"];
    br [label="Browser / curl\\n(monitoring)", fillcolor="#fef3c7"];
  }}

  net [label="J A R I N G A N   T C P / I P\\nchat: TCP port 5050  (NDJSON)      \\u2502      monitor: HTTP port 8080",
       shape=box, style="filled", fillcolor="#e2e8f0", color="#94a3b8",
       fontsize=11, height=0.55];

  subgraph cluster_server {{
    label="SISI SERVER  —  satu proses, banyak thread";
    fontsize=12; fontcolor="#1e293b"; color="#cbd5e1";
    style="rounded,filled"; fillcolor="#f8fafc"; margin=12;

    acc [label="MAIN THREAD\\nsocket() \\u2192 bind() \\u2192 listen() \\u2192 accept()",
         fillcolor="#dcfce7"];
    h1  [label="ClientHandler\\nthread #1", fillcolor="#bbf7d0"];
    h2  [label="ClientHandler\\nthread #2", fillcolor="#bbf7d0"];
    h3  [label="ClientHandler\\nthread #3", fillcolor="#bbf7d0"];
    st  [label="STATE BERSAMA  (dilindungi RLock)\\nclients{{}}  \\u2022  rooms{{}}  \\u2022  Stats",
         shape=box, style="filled", fillcolor="#fde68a", color="#d97706"];
    mon [label="MonitorServer thread\\nThreadingHTTPServer", fillcolor="#fed7aa"];
    log [label="server.log", shape=note, fillcolor="#f1f5f9", fontsize=10];
  }}

  c1 -> net [label="  TCP"];
  c2 -> net;
  c3 -> net;
  br -> net [label="  HTTP GET", style=dashed];

  net -> acc [label="  koneksi masuk"];
  net -> mon [label="  request", style=dashed];

  acc -> h1 [label=" spawn"];
  acc -> h2 [label=" spawn"];
  acc -> h3 [label=" spawn"];

  h1 -> st [dir=both];
  h2 -> st [dir=both, label=" baca/tulis"];
  h3 -> st [dir=both];
  mon -> st [dir=both, style=dashed, label=" baca"];
  h2 -> log [style=dotted, label=" catat"];

  {{rank=same; h1; h2; h3;}}
}}
"""

# ============================================================================
# 2. FLOWCHART SERVER (graphviz)
# ============================================================================
FLOW_SERVER = f"""
digraph flow_server {{
  graph [rankdir=TB, fontname="{FONT}", nodesep=0.35, ranksep=0.32,
         bgcolor="white", pad=0.25, splines=ortho];
  node  [fontname="{FONT}", fontsize=10.5, shape=box, style=filled,
         fillcolor="#e0f2fe", color="#0284c7", penwidth=1.1,
         margin="0.16,0.08"];
  edge  [fontname="{FONT}", fontsize=9, color="#475569"];

  mulai   [label="MULAI", shape=ellipse, fillcolor="#bbf7d0", color="#16a34a"];
  sock    [label="socket(AF_INET, SOCK_STREAM)\\nsetsockopt(SO_REUSEADDR)"];
  bind    [label="bind((host, 5050))\\nlisten(backlog=16)"];
  monitor [label="jalankan thread MonitorServer (HTTP :8080)",
           fillcolor="#fef3c7", color="#d97706"];
  accept  [label="accept()  \\u2014  menunggu koneksi", shape=parallelogram,
           fillcolor="#dbeafe"];
  penuh   [label="jumlah client\\n\\u2265 batas ?", shape=diamond,
           fillcolor="#fef9c3", color="#ca8a04", height=0.9];
  tolak   [label="kirim ERROR 503\\ntutup socket", fillcolor="#fee2e2",
           color="#dc2626"];
  thread  [label="buat ClientHandler (thread baru)", fillcolor="#dcfce7",
           color="#16a34a"];

  recv    [label="recv() \\u2192 buffer\\nrakit frame sampai '\\\\n'", shape=parallelogram,
           fillcolor="#dbeafe"];
  besar   [label="frame >\\n8192 byte ?", shape=diamond, fillcolor="#fef9c3",
           color="#ca8a04", height=0.9];
  e413    [label="ERROR 413\\ntutup koneksi", fillcolor="#fee2e2", color="#dc2626"];
  json    [label="JSON valid ?", shape=diamond, fillcolor="#fef9c3",
           color="#ca8a04", height=0.85];
  e400    [label="ERROR 400\\n(koneksi tetap hidup)", fillcolor="#fee2e2",
           color="#dc2626"];
  rate    [label="lolos rate\\nlimit ?", shape=diamond, fillcolor="#fef9c3",
           color="#ca8a04", height=0.85];
  e429    [label="ERROR 429", fillcolor="#fee2e2", color="#dc2626"];
  login   [label="sudah LOGIN ?", shape=diamond, fillcolor="#fef9c3",
           color="#ca8a04", height=0.85];
  e401    [label="ERROR 401", fillcolor="#fee2e2", color="#dc2626"];
  dispatch[label="dispatch: LOGIN / MSG / PRIVATE /\\nJOIN / LIST / STATS / PING / QUIT"];
  kirim   [label="broadcast ke room\\natau kirim ke tujuan", shape=parallelogram,
           fillcolor="#dbeafe"];
  putus   [label="koneksi\\nputus ?", shape=diamond, fillcolor="#fef9c3",
           color="#ca8a04", height=0.85];
  bersih  [label="cleanup: hapus dari clients{{}} & rooms{{}},\\numumkan user keluar, tutup socket",
           fillcolor="#f1f5f9", color="#64748b"];
  selesai [label="SELESAI\\n(thread berakhir)", shape=ellipse, fillcolor="#e2e8f0",
           color="#64748b"];

  mulai -> sock -> bind -> monitor -> accept;
  accept -> penuh;
  penuh -> tolak [label=" ya"];
  tolak -> accept;
  penuh -> thread [label=" tidak"];
  thread -> accept [label=" kembali menunggu", style=dashed, constraint=false];
  thread -> recv [label=" thread anak"];
  recv -> besar;
  besar -> e413 [label=" ya"];
  e413 -> bersih;
  besar -> json [label=" tidak"];
  json -> e400 [label=" tidak"];
  e400 -> recv [style=dashed, constraint=false];
  json -> rate [label=" ya"];
  rate -> e429 [label=" tidak"];
  e429 -> recv [style=dashed, constraint=false];
  rate -> login [label=" ya"];
  login -> e401 [label=" tidak"];
  e401 -> recv [style=dashed, constraint=false];
  login -> dispatch [label=" ya"];
  dispatch -> kirim -> putus;
  putus -> recv [label=" tidak", style=dashed, constraint=false];
  putus -> bersih [label=" ya"];
  bersih -> selesai;
}}
"""

# ============================================================================
# 3. FLOWCHART CLIENT (graphviz)
# ============================================================================
FLOW_CLIENT = f"""
digraph flow_client {{
  graph [rankdir=TB, fontname="{FONT}", nodesep=0.35, ranksep=0.32,
         bgcolor="white", pad=0.25, splines=ortho];
  node  [fontname="{FONT}", fontsize=10.5, shape=box, style=filled,
         fillcolor="#ede9fe", color="#7c3aed", penwidth=1.1,
         margin="0.16,0.08"];
  edge  [fontname="{FONT}", fontsize=9, color="#475569"];

  mulai  [label="MULAI", shape=ellipse, fillcolor="#bbf7d0", color="#16a34a"];
  conn   [label="socket() \\u2192 connect(host, 5050)\\n(three-way handshake)"];
  ok     [label="koneksi\\nberhasil ?", shape=diamond, fillcolor="#fef9c3",
          color="#ca8a04", height=0.9];
  retry  [label="tunggu 1\\u21922\\u21924\\u21928 detik\\n(exponential backoff)",
          fillcolor="#fee2e2", color="#dc2626"];
  habis  [label="percobaan\\nhabis ?", shape=diamond, fillcolor="#fef9c3",
          color="#ca8a04", height=0.9];
  keluar [label="tampilkan error\\nkeluar program", shape=ellipse,
          fillcolor="#fecaca", color="#dc2626"];
  login  [label="kirim LOGIN {{username}}"];
  thr    [label="jalankan thread receiver + thread heartbeat (PING tiap 20 dtk)",
          fillcolor="#dcfce7", color="#16a34a"];
  flush  [label="kirim ulang pesan\\ndi antrian (outbox)", fillcolor="#fef3c7",
          color="#d97706"];
  input  [label="baca input pengguna", shape=parallelogram,
          fillcolor="#dbeafe"];
  cmd    [label="diawali '/' ?", shape=diamond, fillcolor="#fef9c3",
          color="#ca8a04", height=0.85];
  parse  [label="parse perintah:\\n/join /w /who /stats /ping /quit"];
  msg    [label="bungkus jadi JSON: {{type:MSG, text:...}}"];
  online [label="masih\\nterhubung ?", shape=diamond, fillcolor="#fef9c3",
          color="#ca8a04", height=0.85];
  antri  [label="simpan ke antrian outbox\\n(maks 50 pesan)", fillcolor="#fef3c7",
          color="#d97706"];
  send   [label="sendall() ke server", shape=parallelogram, fillcolor="#dbeafe"];
  quit   [label="perintah\\n/quit ?", shape=diamond, fillcolor="#fef9c3",
          color="#ca8a04", height=0.85];
  tutup  [label="kirim QUIT, tutup socket", fillcolor="#f1f5f9", color="#64748b"];
  selesai[label="SELESAI", shape=ellipse, fillcolor="#e2e8f0", color="#64748b"];

  recv   [label="THREAD RECEIVER\\nreceive() \\u2192 tampilkan pesan\\n(MSG / PRIVATE / SYSTEM / ERROR)",
          fillcolor="#dcfce7", color="#16a34a"];
  drop   [label="koneksi\\nterputus ?", shape=diamond, fillcolor="#fef9c3",
          color="#ca8a04", height=0.9];

  mulai -> conn -> ok;
  ok -> habis [label=" tidak"];
  habis -> keluar [label=" ya"];
  habis -> retry [label=" tidak"];
  retry -> conn;
  ok -> login [label=" ya"];
  login -> thr -> flush -> input;
  input -> cmd;
  cmd -> parse [label=" ya"];
  cmd -> msg [label=" tidak"];
  parse -> online;
  msg -> online;
  online -> antri [label=" tidak"];
  antri -> input [style=dashed, constraint=false];
  online -> send [label=" ya"];
  send -> quit;
  quit -> input [label=" tidak", style=dashed, constraint=false];
  quit -> tutup [label=" ya"];
  tutup -> selesai;

  thr -> recv [style=dotted, label=" paralel"];
  recv -> drop;
  drop -> recv [label=" tidak", style=dashed, constraint=false];
  drop -> conn [label=" ya \\u2192 auto-reconnect", style=dashed,
                color="#dc2626", fontcolor="#dc2626", constraint=false];
}}
"""


def dot(nama: str, isi: str) -> None:
    src = os.path.join(OUT, nama + ".dot")
    png = os.path.join(OUT, nama + ".png")
    with open(src, "w", encoding="utf-8") as f:
        f.write(textwrap.dedent(isi))
    subprocess.run(["dot", "-Tpng", "-Gdpi=170", src, "-o", png], check=True)
    os.remove(src)
    print("  ", nama + ".png")


# ============================================================================
# 4. SEQUENCE DIAGRAM (matplotlib)
# ============================================================================
def sequence() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyArrowPatch, Rectangle

    plt.rcParams["font.family"] = "DejaVu Sans"

    aktor = ["CLIENT A\n(andi)", "SERVER\n(chat :5050)", "CLIENT B\n(budi)"]
    X = [1.0, 5.0, 9.0]
    warna_kotak = ["#dbeafe", "#dcfce7", "#dbeafe"]

    # (dari, ke, teks, gaya)   gaya: 'solid' | 'dashed' | 'error'
    langkah = [
        (0, 1, "SYN / SYN-ACK / ACK  (three-way handshake TCP)", "hs"),
        (0, 1, '{"type":"LOGIN","username":"andi"}', "solid"),
        (1, 0, '{"type":"WELCOME","room":"umum", ...}', "dashed"),
        (2, 1, '{"type":"LOGIN","username":"budi"}', "solid"),
        (1, 2, '{"type":"WELCOME", ...}', "dashed"),
        (1, 0, '{"type":"SYSTEM","text":"budi bergabung ke room."}', "dashed"),
        (0, 1, '{"type":"MSG","text":"halo Budi"}', "solid"),
        (1, 0, '{"type":"MSG","sender":"andi", ...}   (echo)', "dashed"),
        (1, 2, '{"type":"MSG","sender":"andi", ...}   (broadcast)', "dashed"),
        (2, 1, '{"type":"PRIVATE","to":"andi","text":"..."}', "solid"),
        (1, 0, '{"type":"PRIVATE","sender":"budi", ...}  \u2190 hanya ke andi', "dashed"),
        (0, 1, '{"type":"PING"}   (heartbeat tiap 20 detik)', "solid"),
        (1, 0, '{"type":"PONG"}   \u2192 RTT diukur client', "dashed"),
        (0, 1, '{"type":"TERBANG"}   (tipe tidak dikenal)', "error"),
        (1, 0, '{"type":"ERROR","code":404, ...}', "error"),
        (0, 1, '{"type":"QUIT"}  +  FIN', "solid"),
        (1, 0, '{"type":"BYE"}  +  FIN/ACK  (koneksi ditutup rapi)', "dashed"),
        (1, 2, '{"type":"SYSTEM","text":"andi keluar dari chat."}', "dashed"),
    ]

    n = len(langkah)
    tinggi = 1.05
    H = n * tinggi + 2.6
    fig, ax = plt.subplots(figsize=(11.6, H * 0.62), dpi=170)
    ax.set_xlim(0, 10.4)
    ax.set_ylim(0, H)
    ax.axis("off")

    # kepala aktor + garis hidup (lifeline)
    for i, (nm, x) in enumerate(zip(aktor, X)):
        ax.add_patch(Rectangle((x - 1.05, H - 1.15), 2.1, 0.85, ec="#334155",
                               fc=warna_kotak[i], lw=1.2, zorder=3,
                               joinstyle="round"))
        ax.text(x, H - 0.72, nm, ha="center", va="center", fontsize=9.5,
                fontweight="bold", color="#0f172a", zorder=4)
        ax.plot([x, x], [0.55, H - 1.15], color="#94a3b8", ls=(0, (4, 3)),
                lw=1.0, zorder=1)

    warna = {"solid": "#1d4ed8", "dashed": "#16a34a", "error": "#dc2626",
             "hs": "#7c3aed"}
    for k, (a, b, teks, gaya) in enumerate(langkah):
        y = H - 1.6 - k * tinggi
        x1, x2 = X[a], X[b]
        ls = "-" if gaya in ("solid", "error", "hs") else (0, (5, 3))
        panah = FancyArrowPatch((x1, y), (x2, y), arrowstyle="-|>",
                                mutation_scale=13, lw=1.4, ls=ls,
                                color=warna[gaya], zorder=5,
                                shrinkA=0, shrinkB=0)
        ax.add_patch(panah)
        xm = (x1 + x2) / 2
        ax.text(xm, y + 0.17, teks, ha="center", va="bottom", fontsize=8.2,
                color="#0f172a", zorder=6,
                family="DejaVu Sans Mono" if teks.startswith("{") else "DejaVu Sans",
                bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="none",
                          alpha=0.92))

    legenda = [("#7c3aed", "-", "handshake TCP"),
               ("#1d4ed8", "-", "request client \u2192 server"),
               ("#16a34a", (0, (5, 3)), "response/relay server \u2192 client"),
               ("#dc2626", "-", "jalur error")]
    xl = 0.35
    for c, ls, teks in legenda:
        ax.plot([xl, xl + 0.55], [0.22, 0.22], color=c, ls=ls, lw=1.6)
        ax.text(xl + 0.65, 0.22, teks, fontsize=8.2, color="#334155",
                va="center", ha="left")
        xl += 0.75 + len(teks) * 0.083
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "sequence.png"), dpi=170,
                facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print("   sequence.png")


if __name__ == "__main__":
    print("Membuat diagram...")
    dot("arsitektur", ARSITEKTUR)
    dot("flowchart_server", FLOW_SERVER)
    dot("flowchart_client", FLOW_CLIENT)
    sequence()
    print(f"Selesai -> {OUT}")

# NetChat — Aplikasi Chat Client-Server

Tugas Pemrograman Jaringan. Aplikasi chat multi-client berbasis **TCP socket**
(protokol pesan NDJSON) dengan **dashboard monitoring HTTP**.

Ditulis dengan **Python 3.12**, hanya memakai **pustaka standar** — tidak ada
dependensi eksternal, tidak perlu `pip install` apa pun.

---

## 1. Isi Folder

| File | Keterangan |
|------|------------|
| `protocol.py` | Definisi protokol bersama: konstanta, jenis pesan, kode error, dan kelas `MessageStream` (framing NDJSON di atas TCP). |
| `server.py` | Server chat: menerima koneksi, satu thread per client, broadcast per room, rate limiting, statistik, logging. |
| `client.py` | Client CLI: koneksi + retry, heartbeat, auto-reconnect, antrian pesan offline, tampilan berwarna. |
| `monitor.py` | Server HTTP untuk dashboard monitoring (`/`, `/stats`, `/users`, `/health`). |
| `webgateway.py` | Jembatan **WebSocket ↔ TCP** (pustaka standar) agar chat bisa diakses lewat browser. Juga menyajikan `web/index.html`. |
| `web/index.html` | **Frontend web** chat (HTML+CSS+JS) — antarmuka grafis untuk berkomunikasi lewat browser. |
| `test_scenario.py` | 22 skenario pengujian otomatis (fungsional, framing, error handling). |
| `test_results.json` | Hasil pengujian terakhir (22/22 LULUS). |
| `tools/` | Skrip bantu untuk membuat aset laporan (perekam demo, perender screenshot, pembuat diagram, pembangun PDF). |

---

## 2. Kebutuhan

- Python **3.10 atau lebih baru** (dikembangkan & diuji di Python 3.12.3)
- Sistem operasi: Linux, macOS, atau Windows
- Terminal yang mendukung warna ANSI (opsional, hanya untuk tampilan)

Cek versi Python:

```bash
python3 --version
```

---

## 3. Cara Menjalankan

### Langkah 1 — Jalankan server

Buka satu terminal:

```bash
python3 server.py
```

Server akan mendengarkan di:

- **TCP port 5050** → koneksi chat dari client
- **HTTP port 8080** → dashboard monitoring

### Langkah 2 — Jalankan client

Buka terminal **baru** untuk setiap pengguna:

```bash
python3 client.py --username andi
```

```bash
python3 client.py --username budi
```

Ketik pesan lalu tekan Enter untuk mengirim ke semua orang di room.

### Langkah 3 — Buka dashboard monitoring

Buka browser ke:

```
http://localhost:8080
```

Halaman menampilkan jumlah client, daftar pengguna, room aktif, jumlah pesan,
dan byte terkirim/diterima. Halaman menyegarkan diri setiap 3 detik.

### Langkah 4 (opsional) — Chat lewat browser (frontend web)

Browser tidak bisa membuka koneksi TCP mentah, hanya HTTP/WebSocket. Karena itu
disediakan **gateway** yang menerjemahkan WebSocket ⇄ TCP. Alurnya:

```
Browser (index.html)  ⇄  WebSocket  ⇄  webgateway.py  ⇄  TCP+NDJSON  ⇄  server.py
```

Server chat **tidak diubah** — gateway hanya menambah lapisan penerjemah.

Pastikan `server.py` sudah berjalan (Langkah 1), lalu buka terminal **baru**:

```bash
python3 webgateway.py
```

Gateway berjalan di **port 8000** (HTTP + WebSocket). Buka browser ke:

```
http://localhost:8000
```

Masukkan nama pengguna → **Gabung ke chat**. Kini bisa mengobrol dari browser,
dan pesan tetap nyambung dengan client CLI yang sama. Perintah `/join`, `/w`,
`/who`, `/stats`, `/ping` juga tersedia di kotak input, atau lewat tombol di
sidebar. Pratinjau: `web/screenshot-login.png` dan `web/screenshot-chat.png`.

---

## 4. Perintah di Dalam Client

| Perintah | Fungsi |
|----------|--------|
| *(teks biasa)* | Kirim pesan ke semua orang di room saat ini |
| `/join <room>` | Pindah ke room lain (dibuat otomatis bila belum ada) |
| `/w <user> <pesan>` | Kirim pesan pribadi (whisper) ke satu pengguna |
| `/who` | Tampilkan daftar pengguna yang sedang online |
| `/stats` | Tampilkan statistik server (uptime, jumlah pesan, byte) |
| `/ping` | Ukur waktu bolak-balik (round-trip time) ke server |
| `/help` | Tampilkan bantuan |
| `/quit` | Keluar dengan rapi (mengirim QUIT ke server) |

---

## 5. Opsi Baris Perintah

### Server

```bash
python3 server.py [OPSI]
```

| Opsi | Bawaan | Keterangan |
|------|--------|------------|
| `--host` | `0.0.0.0` | Alamat bind |
| `--port` | `5050` | Port TCP chat |
| `--max-clients` | `50` | Batas jumlah client (lebih dari ini → ERROR 503) |
| `--idle-timeout` | `90` | Detik tanpa aktivitas sebelum client diputus |
| `--http-port` | `8080` | Port dashboard monitoring |
| `--no-monitor` | – | Matikan dashboard HTTP |
| `--log` | `server.log` | Berkas log |

### Client

```bash
python3 client.py --username NAMA [OPSI]
```

| Opsi | Bawaan | Keterangan |
|------|--------|------------|
| `--username` | *(wajib)* | Nama pengguna |
| `--host` | `127.0.0.1` | Alamat server |
| `--port` | `5050` | Port server |
| `--retries` | `5` | Jumlah percobaan koneksi ulang |
| `--no-reconnect` | – | Matikan auto-reconnect |

### Web Gateway (`webgateway.py`)

| Opsi | Bawaan | Keterangan |
|------|--------|------------|
| `--host` | `0.0.0.0` | Alamat bind gateway |
| `--port` | `8000` | Port HTTP + WebSocket gateway |
| `--chat-host` | `127.0.0.1` | Alamat server chat TCP tujuan |
| `--chat-port` | `5050` | Port server chat TCP tujuan |

---

## 6. Menjalankan di Dua Komputer (LAN)

1. Di komputer **server**, jalankan `python3 server.py`. Catat alamat IP lokal
   yang ditampilkan saat server start (mis. `192.168.1.10`).
2. Pastikan firewall mengizinkan port 5050.
3. Di komputer **client**:

```bash
python3 client.py --host 192.168.1.10 --username andi
```

---

## 7. Menjalankan Pengujian

```bash
python3 test_scenario.py
```

Skrip ini menyalakan server sungguhan, menghubungkan bot client, lalu
menjalankan **22 skenario**: 8 fungsional, 2 framing (fragmentasi &
penggabungan paket TCP), dan 12 penanganan kesalahan. Hasil ditulis ke
`test_results.json`. Exit code = jumlah skenario yang gagal (0 = semua lulus).

Hasil terakhir: **22/22 LULUS** dalam ~4,6 detik.

---

## 8. Catatan Protokol Singkat

Setiap pesan adalah **satu objek JSON UTF-8 dalam satu baris**, diakhiri `\n`
(format NDJSON). Contoh:

```json
{"type": "LOGIN", "username": "andi"}
{"type": "MSG", "text": "halo semua"}
{"type": "SYSTEM", "text": "budi bergabung ke room umum"}
{"type": "ERROR", "code": 409, "reason": "USERNAME_TAKEN"}
```

Karena TCP adalah *stream* (tidak mengenal batas pesan), karakter newline
dipakai sebagai **penanda batas frame**. Kelas `MessageStream` menyangga byte
yang masuk sampai menemukan `\n`, sehingga pesan yang terpecah menjadi banyak
paket tetap dirakit utuh, dan beberapa pesan yang menempel dalam satu paket
tetap terpisah dengan benar.

Batas ukuran satu frame: **8192 byte** (lebih dari itu → ERROR 413).
Rate limit: **10 pesan** dengan pengisian ulang **2 pesan/detik** (lebih dari
itu → ERROR 429).

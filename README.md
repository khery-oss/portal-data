# IE IndoEcon Explorer

Portal data publik untuk riset ekonomi dan kelembagaan Indonesia, dibangun dengan [Streamlit](https://streamlit.io).
Data diambil langsung dari API lembaga resmi, atau dari arsip lokal untuk dataset besar, lalu ditampilkan
sebagai grafik, tabel, sitasi APA/BibTeX, dan dapat diunduh (CSV/Excel) atau dikumpulkan di Keranjang Data.

## Modul

| Modul | Sumber | Cara ambil data |
|---|---|---|
| World Bank (WDI) | World Development Indicators API | API langsung |
| FRED | Federal Reserve Bank of St. Louis | API, butuh `FRED_API_KEY` |
| UN SDG | UN Statistics Division SDG API | API langsung |
| BPS | Badan Pusat Statistik Web API (nasional, provinsi, kabupaten/kota, dan seluruh kab/kota sekaligus) | API, butuh `BPS_API_KEY` |
| WHO | Global Health Observatory (GHO) OData API | API langsung |
| V-Dem | Varieties of Democracy | Berkas lokal `vdem_data_IDN.csv` + `vdem_codebook.csv` |
| Digital Society & Economy | Global Findex, DSP | API World Bank (Findex) + berkas lokal `data/DSP_CY_IDN.csv` (DSP) |
| Comtrade | UN Comtrade API | API langsung |
| Keranjang Data | Gabungan seri dari modul mana pun | Disimpan per sesi pengguna |

## Menjalankan di komputer sendiri

Butuh Python 3.11 atau lebih baru.

```bash
pip install -r requirements.txt
streamlit run app.py
```

Aplikasi terbuka di http://localhost:8501.

### Kunci API (secrets)

Buat berkas `.streamlit/secrets.toml` (jangan di-commit) atau isi **Secrets** di Streamlit Cloud:

```toml
FRED_API_KEY = "..."   # gratis: https://fred.stlouisfed.org/docs/api/api_key.html
BPS_API_KEY = "..."    # https://webapi.bps.go.id
GMAIL_APP_PASSWORD = "..."  # disarankan: formulir kontak dikirim lewat Gmail (App Password 16 huruf)
GMAIL_ALAMAT = "..."        # opsional: akun Gmail pengirim; bawaan = alamat email di app.py
FORMSUBMIT_ID = "..."       # hanya dipakai bila GMAIL_APP_PASSWORD kosong
```

Tanpa `FRED_API_KEY`/`BPS_API_KEY`, modul FRED dan BPS menampilkan pesan cara mengisinya; modul lain tetap jalan.

**Formulir kontak.** Bila `GMAIL_APP_PASSWORD` diisi, pesan dikirim sebagai email lewat Gmail pengembang
(SMTP `smtp.gmail.com:465`), dengan email pengunjung sebagai Reply-To. App Password dibuat di
https://myaccount.google.com/apppasswords (butuh Verifikasi 2 Langkah aktif). Bila kosong, formulir memakai
FormSubmit. Per Desember 2026 FormSubmit tidak menjawab dari Streamlit Cloud (galat `[Timeout]`).

### Website tertidur

Streamlit Community Cloud menidurkan aplikasi yang lama tidak dikunjungi. Workflow
`.github/workflows/bangunkan-app.yml` membuka website tiap 6 jam dan menekan tombol
"Yes, get this app back up!" bila muncul (`scripts/bangunkan_app.mjs`). Bila gagal, GitHub mengirim email.
GitHub menonaktifkan jadwal setelah 60 hari tanpa aktivitas di repo; aktifkan lagi di tab Actions.

### Salinan cadangan saat server sumber mati

`api_helper` menyimpan setiap jawaban sukses (HTTP 200) ke disk server. Bila server sumber
kemudian tidak merespons, salinan untuk permintaan yang sama dipakai dan pengunjung melihat
pemberitahuan berisi tanggal salinannya. Kunci API tidak ikut tersimpan. Disk Streamlit Cloud
tidak permanen: salinan hilang saat aplikasi dinyalakan ulang, jadi fitur ini menolong saat
gangguan singkat, bukan sebagai arsip.

### Cek kesehatan sumber data

Workflow `.github/workflows/cek-sumber-data.yml` (tiap Senin, manual, dan saat kode API berubah)
menjalankan `scripts/cek_sumber_data.py`: membuka setiap halaman modul API dan menarik satu seri data
Indonesia dari setiap sumber. Hasilnya berupa tabel di ringkasan run; bila ada yang gagal, GitHub
mengirim email. Untuk FRED dan BPS, isi secret `FRED_API_KEY` dan `BPS_API_KEY` di
Settings → Secrets and variables → Actions; tanpa itu, keduanya dilewati.

## Struktur

```
app.py                  Beranda, formulir kontak, navigasi (sidebar + tombol Keranjang)
pages/N_*.py            Satu berkas per modul; nomor awalan dipakai app.py untuk mencarinya
api_helper.py           Ambil data dari API dengan pengulangan otomatis (dipakai semua modul)
style_helper.py         CSS tema, template Plotly, palet warna, tampilkan_grafik()
sitasi_helper.py        Pembuat sitasi APA 7 dan BibTeX
keranjang_helper.py     Tombol "Tambah ke keranjang" dan penyimpanan isi keranjang
.streamlit/config.toml  Warna tema (latar, kartu, border, sidebar)
data/, vdem_*.csv       Arsip data lokal
tests/                  Tes otomatis
```

## Tampilan

- **Warna latar, kartu, border, dan sidebar** diatur di `.streamlit/config.toml`, bukan di CSS.
  Streamlit tidak menyediakan variabel CSS warna tema (`--text-color` dan sejenisnya), jadi aturan CSS yang
  memakainya tidak berlaku. Untuk warna yang harus ikut terang/gelap di CSS, pakai `currentColor`.
- **Grafik** ditampilkan lewat `style_helper.tampilkan_grafik(fig)`, bukan `st.plotly_chart` langsung,
  agar memakai template tema situs dan sumbu tahun panjang tetap terbaca.

## Menambah modul baru

1. Buat `pages/<nomor>_<Nama>.py`, misalnya `pages/11_IMF.py`.
2. Daftarkan di `app.py`: tambah entri di `PAGES` (`find_page("11")`) dan kartu di `MODUL_INFO`
   dengan `key` yang sama. Menu Sumber Data di sidebar otomatis ikut.
3. Ambil data lewat `api_helper.get_dengan_retry(url, nama_sumber=...)`, bukan `requests.get` langsung,
   agar pengulangan saat server lambat dan pesan galat seragam.
4. Tampilkan grafik dengan `tampilkan_grafik(fig)`; tambahkan `tombol_tambah(...)` dan
   `tampilkan_sitasi(...)` bila perlu.

## Tes otomatis

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

Tes berjalan tanpa internet. Yang dicek: Beranda dan halaman Keranjang terbuka tanpa error, menu tidak memuat
halaman tes, angka di tombol Keranjang, halaman V-Dem (data lokal), formulir kontak hanya menyatakan sukses
bila FormSubmit mengonfirmasi, aturan sumbu tahun pada grafik, CSS tidak memakai variabel tema yang tidak ada,
aturan pengulangan di `api_helper`, dan setiap modul API menampilkan pesan (bukan crash) saat server mati.
Isi data dari API sungguhan tidak dites di sini.
Tes juga dijalankan otomatis oleh GitHub Actions setiap ada push atau Pull Request.

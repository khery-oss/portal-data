# Panduan Pemasangan Fitur Sitasi

## Langkah 1. Taruh berkas helper

Unggah `sitasi_helper.py` ke **root repo** (sejajar dengan `app.py` dan `style_helper.py`).

## Langkah 2. Tambahkan potongan kode di tiap modul

Setiap modul hanya butuh dua tambahan: satu baris `import` di bagian atas, dan satu panggilan `tampilkan_sitasi(...)` **tepat di bawah tombol unduh terakhir** (indentasinya harus sama dengan tombol unduh itu). Tidak ada baris lama yang dihapus.

---

### `1___World_Bank.py`

Import, di bawah `from style_helper import warna`:

```python
from sitasi_helper import tampilkan_sitasi
```

Di bawah tombol `col2.download_button(...)` (masih di dalam blok `try`):

```python
            tampilkan_sitasi(
                penulis="World Bank",
                judul=selected_ind["name"],
                kode=kode_indikator,
                tahun_sumber=meta_resp.get("lastupdated"),
                basis_data="World Development Indicators",
                url=link_resmi,
            )
```

Catatan: di versi final yang punya pemilih database, ganti `"World Development Indicators"` dengan variabel nama database terpilih.

---

### `2___FRED.py`

Import, di bawah `from style_helper import warna`:

```python
from sitasi_helper import tampilkan_sitasi
```

Fungsi baru, letakkan di bawah fungsi `tarik_observasi`. **Pasang setelah tes T2 lulus.**

```python
@st.cache_data(ttl=86400, show_spinner=False)
def sumber_asli_fred(series_id: str) -> list:
    """Nama lembaga sumber asli seri (bukan FRED). Gagal = exception (tidak ikut di-cache)."""
    rilis = fred_get("series/release", series_id=series_id).get("releases") or []
    if not rilis:
        raise RuntimeError("Rilis seri tidak ditemukan di API FRED.")
    sumber = fred_get("release/sources", release_id=rilis[0]["id"]).get("sources") or []
    nama = [s["name"] for s in sumber if s.get("name")]
    if not nama:
        raise RuntimeError("Sumber rilis tidak ditemukan di API FRED.")
    return nama
```

Di bawah tombol `cf2.download_button(...)`:

```python
            try:
                sumber_fred = sumber_asli_fred(series_id)
            except Exception as e:
                sumber_fred = None
                st.caption(f"Sumber asli seri tidak terbaca dari API FRED: {aman(e)}")
            tampilkan_sitasi(
                penulis=sumber_fred,
                judul=judul_seri,
                kode=series_id,
                tahun_sumber=selected_fred.get("last_updated"),
                basis_data="FRED, Federal Reserve Bank of St. Louis",
                url=f"https://fred.stlouisfed.org/series/{series_id}",
            )
```

---

### `4____UN_SDG.py`

Import, di bawah `import streamlit as st`:

```python
from sitasi_helper import tampilkan_sitasi
```

Di bawah tombol `c3.download_button(...)`:

```python
            rilis_seri = peta_seri.get(kode, {}).get("release")
            tampilkan_sitasi(
                penulis="United Nations Statistics Division",
                judul=judul,
                kode=kode,
                versi=rilis_seri,
                tahun_sumber=rilis_seri,
                basis_data="Global SDG Indicators Database",
                url="https://unstats.un.org/sdgs/dataportal",
            )
```

---

### Modul BPS

Import, di bawah `import streamlit as st`:

```python
from sitasi_helper import tampilkan_sitasi
```

Di bawah tombol `c3.download_button(...)`:

```python
            tampilkan_sitasi(
                penulis="Badan Pusat Statistik",
                judul=hasil["judul"],
                kode=str(hasil["var_id"]),
                tahun_sumber=meta.get("last_update"),
                url=url_bps(hasil["var_id"], hasil["judul"]),
            )
```

---

### `6___WHO.py`

Import, di bawah `import streamlit as st`:

```python
from sitasi_helper import tampilkan_sitasi
```

Di bawah tombol `c3.download_button(...)`:

```python
            tampilkan_sitasi(
                penulis="World Health Organization",
                judul=nama,
                kode=kode,
                basis_data="Global Health Observatory",
                url=f"{BASE}/{kode}",
            )
```

Catatan: API WHO tidak mengirim tanggal rilis indikator, jadi tahunnya tampil `t.t.` / `n.d.`. Itu disengaja.

---

### `7____V-Dem.py`

Import, di bawah `from style_helper import pita, warna`:

```python
from sitasi_helper import (VDEM_DOI, VDEM_PENULIS_APA, VDEM_PENULIS_BIBTEX,
                           VDEM_TAHUN, VDEM_VERSI, tampilkan_sitasi)
```

Di bawah tombol `c2.download_button(...)`:

```python
tampilkan_sitasi(
    penulis_apa=VDEM_PENULIS_APA,
    penulis_bibtex=VDEM_PENULIS_BIBTEX,
    judul="V-Dem [Country-Year/Country-Date] Dataset",
    versi=VDEM_VERSI,
    tahun_sumber=VDEM_TAHUN,
    basis_data="Varieties of Democracy (V-Dem) Project",
    doi=VDEM_DOI,
    url="https://www.v-dem.net/data/the-v-dem-dataset/",
    akses=False,
)
```

Wajib: isi `VDEM_PENULIS_APA` dan `VDEM_PENULIS_BIBTEX` di `sitasi_helper.py` dengan daftar penulis lengkap dari berkas *Suggested Citations* di ZIP V-Dem v16. Selama belum diisi, kotak sitasi V-Dem hanya menampilkan peringatan.

---

### `8___Digital_Society_and_Economy.py`

Import, di bawah `from style_helper import pita, warna`:

```python
from sitasi_helper import (DSP_PENULIS_APA, DSP_PENULIS_BIBTEX, DSP_TAHUN,
                           DSP_VERSI, tampilkan_sitasi)
```

Tab Findex, di bawah tombol `c2.download_button(...)` milik Findex:

```python
                    tampilkan_sitasi(
                        penulis="World Bank",
                        judul=hasil_fin["nama"],
                        kode=hasil_fin["id"],
                        tahun_sumber=df_fin["Pembaruan WDI"].iloc[0] if "Pembaruan WDI" in df_fin.columns else None,
                        basis_data="Global Findex Database",
                        url=hasil_fin["link"],
                    )
```

Tab DSP, di bawah tombol `c2.download_button(...)` milik DSP:

```python
                tampilkan_sitasi(
                    penulis_apa=DSP_PENULIS_APA,
                    penulis_bibtex=DSP_PENULIS_BIBTEX,
                    judul="Digital Society Project Dataset",
                    versi=DSP_VERSI,
                    tahun_sumber=DSP_TAHUN,
                    url="https://digitalsocietyproject.org/data/",
                    akses=False,
                )
```

Wajib dicek: `DSP_VERSI = "v8"` di helper harus sama dengan versi berkas `DSP_CY_IDN.csv` yang Anda unduh.

---

### `9___Comtrade.py`

Import, di bawah `import streamlit as st`:

```python
from sitasi_helper import tampilkan_sitasi
```

Di bawah tombol `c2.download_button(...)`:

```python
    tampilkan_sitasi(
        penulis="United Nations Statistics Division",
        judul="UN Comtrade Database",
        url="https://comtradeplus.un.org",
    )
```

## Langkah 3. Cek

Buka tiap modul, tarik data, lalu buka kotak **Sitasi Data**. Ada tiga tab: APA Indonesia, APA English, dan BibTeX. Tombol salin ada di pojok kanan atas tiap kotak. Saat ditempel ke Word, cetak miring judulnya secara manual sesuai aturan APA.

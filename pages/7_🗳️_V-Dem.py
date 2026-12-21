import io
import os
import re

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from style_helper import pita, warna
from sitasi_helper import (VDEM_DOI, VDEM_PENULIS_APA, VDEM_PENULIS_BIBTEX,
                           VDEM_TAHUN, VDEM_VERSI, tampilkan_sitasi)
from keranjang_helper import tombol_tambah

st.set_page_config(page_title="V-Dem Explorer - IndoEcon", layout="wide")

st.title("🗳️ V-Dem (Varieties of Democracy) - Institusi & Demokrasi")
st.markdown(
    "Eksplorasi indeks kualitas demokrasi, tata kelola pemerintahan, korupsi, dan institusi politik Indonesia "
    "berbasis basis data resmi **V-Dem Institute**, disinkronkan dengan *Codebook* penjelas. "
    "Angka ditampilkan apa adanya dari file resmi, tanpa pembulatan dan tanpa pembatasan tahun."
)

# =============================================================================
# PANDUAN SETUP FILE
# =============================================================================
with st.expander("📂 Panduan Setup File V-Dem (klik jika file belum tersedia)", expanded=False):
    st.markdown("""
    Modul ini membutuhkan **2 file CSV** yang diunggah ke root folder repository GitHub:

    **1. `vdem_data_IDN.csv`** — Dataset V-Dem khusus Indonesia
    - Unduh dataset lengkap dari: [V-Dem Institute](https://www.v-dem.net/data/the-v-dem-dataset/)
    - Filter hanya baris `country_text_id == 'IDN'` lalu simpan sebagai `vdem_data_IDN.csv`
    - Atau gunakan skrip Python berikut:
    ```python
    import pandas as pd
    df = pd.read_csv("V-Dem-CY-Full+Others-v14.csv", low_memory=False)
    df[df["country_text_id"] == "IDN"].to_csv("vdem_data_IDN.csv", index=False)
    ```

    **2. `vdem_codebook.csv`** — Codebook penjelas variabel V-Dem
    - Unduh dari: [V-Dem Codebook](https://www.v-dem.net/data/reference-documents/)
    - Konversi ke CSV dan simpan sebagai `vdem_codebook.csv`
    - Kolom minimal yang dibutuhkan: kolom kode variabel (misalnya `tag`) dan kolom deskripsi
      (misalnya `description` atau `definition`). Kolom nama resmi variabel (misalnya `name`) dipakai
      sebagai label indikator bila tersedia.
    """)

# Kolom identitas yang bukan variabel data
EXCLUDE_COLS = {
    "country_name", "country_text_id", "country_id", "year", "historical_date",
    "project", "historical", "histname", "codingstart", "codingend", "COWcode",
    "codingstart_contemp", "codingend_contemp", "codingstart_hist", "codingend_hist",
    "gapstart1", "gapstart2", "gapstart3", "gapend1", "gapend2", "gapend3", "gap_index",
    "lpname", "slpname", "tlpname", "v2elregnam", "v2ellocnam", "v2juhcname",
    "v2lgnameup", "v2lgnamelo",
}

# Daftar cepat: KODE saja. Label diambil dari codebook, tidak ditulis tangan di sini.
KODE_UTAMA = [
    "v2x_polyarchy", "v2x_libdem", "v2x_partipdem", "v2x_delibdem", "v2x_egaldem",
    "v2x_pubcorr", "v2x_execorr", "v2x_corr",
    "v2x_freexp", "v2x_freexp_altinf", "v2x_frassoc_thick",
    "v2x_rule", "v2x_veracc", "v2x_horacc", "v2x_civlib",
]


# =============================================================================
# 1. MEMUAT DATASET V-DEM & CODEBOOK
# =============================================================================
def sidik_berkas(kandidat):
    """Mengembalikan (path, ukuran, waktu ubah) untuk berkas pertama yang ada.
    Dipakai sebagai kunci cache, sehingga mengganti berkas CSV langsung terbaca
    tanpa perlu me-reboot aplikasi."""
    for p in kandidat:
        if os.path.exists(p):
            info = os.stat(p)
            return (p, info.st_size, int(info.st_mtime))
    return None


@st.cache_data(show_spinner=False)
def load_vdem_data(sidik):
    if sidik is None:
        return None
    return pd.read_csv(sidik[0], low_memory=False)


@st.cache_data(show_spinner=False)
def load_codebook(sidik):
    if sidik is None:
        return None
    df_cb = pd.read_csv(sidik[0])
    df_cb.columns = df_cb.columns.str.strip().str.lower()
    return df_cb


def nama_dari_deskripsi(teks: str) -> str:
    """Mengambil nama indikator dari awal deskripsi codebook, apa adanya.
    Pola V-Dem: '<jenis estimasi> - <Nama indeks> (D). <penjelasan>' atau '<Nama>: <penjelasan>'.
    Hanya untuk label dropdown; deskripsi lengkap tetap ditampilkan utuh di metadata."""
    sisi = re.split(r"\s+-\s+", teks, maxsplit=1)
    inti = sisi[1] if len(sisi) > 1 else sisi[0]
    inti = re.split(r"\.\s|:\s", inti, maxsplit=1)[0].strip().rstrip(".")
    return inti[:110] if inti else ""


def pilih_kolom(kolom, utama, kata_kunci):
    """Memilih kolom codebook: cocok persis dulu, baru cocok sebagian.
    Kolom yang memuat 'country' selalu dilewati agar `country_name` tidak tersambar."""
    kandidat = [c for c in kolom if "country" not in c]
    for nama in utama:
        if nama in kandidat:
            return nama
    for c in kandidat:
        if any(kw in c for kw in kata_kunci):
            return c
    return None


try:
    with st.spinner("Memuat basis data V-Dem..."):
        df_idn = load_vdem_data(sidik_berkas(("vdem_data_IDN.csv", "data/vdem_data_IDN.csv")))
        df_codebook = load_codebook(sidik_berkas(("vdem_codebook.csv", "data/vdem_codebook.csv")))
except Exception as e:
    st.error(f"Gagal membaca file V-Dem: {e}")
    st.stop()

if df_idn is None:
    st.error(
        "⚠️ File `vdem_data_IDN.csv` tidak ditemukan.\n\n"
        "Buka panduan setup di atas untuk instruksi cara menyiapkan file."
    )
    st.stop()

if df_idn.empty:
    st.error("File `vdem_data_IDN.csv` ditemukan namun tidak berisi data.")
    st.stop()

if "year" not in df_idn.columns:
    st.error("Kolom `year` tidak ditemukan di file CSV. Pastikan format file V-Dem standar.")
    st.stop()

if "country_text_id" in df_idn.columns:
    negara_lain = sorted(set(df_idn["country_text_id"].dropna().astype(str)) - {"IDN"})
    if negara_lain:
        st.error(
            "File V-Dem memuat baris negara selain Indonesia pada kolom `country_text_id`: "
            f"{', '.join(negara_lain[:10])}{' dan lainnya' if len(negara_lain) > 10 else ''}. "
            "Data ditolak. Filter file sesuai panduan setup di atas."
        )
        st.stop()

# =============================================================================
# KAMUS CODEBOOK (nama resmi & deskripsi)
# =============================================================================
nama_cb, desc_cb = {}, {}
catatan_cb = ""
if df_codebook is not None:
    col_var = pilih_kolom(df_codebook.columns, ["tag", "vartag", "var_name", "varname", "variable", "code"], ["var", "tag"])
    col_desc = pilih_kolom(df_codebook.columns, ["description", "definition", "short_definition", "question", "question_text"], ["desc", "defin"])
    col_nama = pilih_kolom(df_codebook.columns, ["name", "variable_name", "indicator", "title", "label"], [])
    if col_var:
        contoh_kode = [str(x).strip() for x in df_codebook[col_var].dropna().astype(str).head(5)]
        for _, row in df_codebook.iterrows():
            kode = str(row[col_var]).strip()
            if not kode or kode.lower() == "nan":
                continue
            if col_nama and col_nama != col_var:
                nilai = str(row[col_nama]).strip()
                if nilai and nilai.lower() != "nan":
                    nama_cb.setdefault(kode.lower(), nilai)
            if col_desc and col_desc != col_var:
                nilai = str(row[col_desc]).strip()
                if nilai and nilai.lower() != "nan":
                    desc_cb.setdefault(kode.lower(), nilai)
                    if kode.lower() not in nama_cb:
                        singkat = nama_dari_deskripsi(nilai)
                        if singkat:
                            nama_cb[kode.lower()] = singkat
        catatan_cb = (
            f"Codebook terbaca ({len(df_codebook)} baris). Kolom kode: `{col_var}`"
            + (f", kolom nama: `{col_nama}`" if col_nama and col_nama != col_var
               else ", tanpa kolom nama (label diambil dari awal deskripsi)")
            + (f", kolom deskripsi: `{col_desc}`" if col_desc and col_desc != col_var else ", tanpa kolom deskripsi")
            + f". Entri terbaca: {len(nama_cb)} nama, {len(desc_cb)} deskripsi."
        )
        if not nama_cb and not desc_cb:
            catatan_cb += (
                " Tidak satu pun kode dari codebook terbaca, jadi kolom yang terpilih kemungkinan keliru. "
                "Contoh isi kolom `" + str(col_var) + "`: "
                + ", ".join(f"`{x}`" for x in contoh_kode) + "."
            )
    else:
        catatan_cb = "File codebook terbaca, tetapi kolom kode variabel tidak dikenali."
else:
    catatan_cb = "File `vdem_codebook.csv` tidak ditemukan; indikator ditampilkan dengan kodenya saja."


def label_kode(kode: str) -> str:
    nama = nama_cb.get(kode.lower())
    return f"{kode} — {nama}" if nama else kode


# =============================================================================
# 2. PEMILIHAN INDIKATOR
# =============================================================================
st.subheader("1. Pemilihan Indikator V-Dem")
st.caption(catatan_cb)

numerik = [
    c for c in df_idn.columns
    if c not in EXCLUDE_COLS and pd.api.types.is_numeric_dtype(df_idn[c])
]
if not numerik:
    st.error("Tidak ada kolom numerik yang bisa dianalisis di file V-Dem.")
    st.stop()

mode_pilihan = st.radio(
    "Pilih Metode Pencarian Indikator:",
    ["⭐ Indikator Utama (Daftar Cepat)", "🔍 Eksplorasi Penuh (Semua Variabel Database)"],
    horizontal=True,
)

if mode_pilihan.startswith("⭐"):
    tersedia = [k for k in KODE_UTAMA if k in df_idn.columns]
    hilang = [k for k in KODE_UTAMA if k not in df_idn.columns]
    if not tersedia:
        st.warning(
            "Tidak satu pun indikator daftar cepat ada di file CSV. "
            "Pastikan file memakai format V-Dem standar, atau gunakan mode Eksplorasi Penuh."
        )
        st.stop()
    dikenal_cb = set(nama_cb) | set(desc_cb)
    tanpa_entri = [k for k in tersedia if k.lower() not in dikenal_cb]
    if hilang:
        st.info("Kode daftar cepat yang tidak ada di file ini: " + ", ".join(f"`{k}`" for k in hilang))
    if dikenal_cb and tanpa_entri:
        st.warning(
            "Kode berikut tidak ditemukan di codebook, sehingga namanya tidak dapat dipastikan: "
            + ", ".join(f"`{k}`" for k in tanpa_entri)
        )
    selected_indicator = st.selectbox(
        "Pilih Indikator Utama V-Dem:", tersedia, format_func=label_kode, key="sel_utama"
    )
else:
    search_term = st.text_input(
        "🔍 Cari variabel (kode V-Dem, nama, atau kata kunci dari codebook):",
        placeholder="Contoh: libdem, corruption, freedom, suffrage, civil, rule",
        value="",
        key="q_vdem",
    ).strip().lower()

    if search_term:
        filtered = [
            c for c in numerik
            if search_term in c.lower()
            or search_term in nama_cb.get(c.lower(), "").lower()
            or search_term in desc_cb.get(c.lower(), "").lower()
        ]
    else:
        filtered = numerik

    if not filtered:
        st.warning("Tidak ditemukan indikator yang cocok. Coba kata kunci lain.")
        st.stop()

    selected_indicator = st.selectbox(
        f"Pilih dari {len(filtered)} indikator tersedia:", filtered, format_func=label_kode, key="sel_penuh"
    )

# =============================================================================
# METADATA DARI CODEBOOK (teks apa adanya)
# =============================================================================
pendamping = [
    c for c in numerik
    if c != selected_indicator and c.startswith(selected_indicator + "_")
]

with st.expander("📖 Penjelasan & Metadata dari Codebook V-Dem", expanded=True):
    st.markdown(f"**Kode Variabel:** `{selected_indicator}`")
    nama_resmi = nama_cb.get(selected_indicator.lower())
    if nama_resmi:
        st.markdown(f"**Nama Resmi (Codebook):** {nama_resmi}")
    deskripsi = desc_cb.get(selected_indicator.lower())
    st.markdown("**Definisi / Deskripsi dari Codebook:**")
    if deskripsi:
        st.text(deskripsi)
    else:
        st.info(
            "Deskripsi variabel ini tidak ada di file codebook. "
            "Definisi resmi dapat dirujuk langsung pada dokumen Codebook V-Dem Institute."
        )
    if pendamping:
        st.markdown(f"**Variabel pendamping di file:** `{', '.join(pendamping)}`")
    st.markdown("🔗 **Sumber Dokumen:** [V-Dem Codebook & Methodology](https://www.v-dem.net/data/reference-documents/)")

# =============================================================================
# 3. VISUALISASI RUNTUN WAKTU
# =============================================================================
st.subheader("2. Visualisasi Runtun Waktu Historis Indonesia")
st.caption("Menampilkan seluruh riwayat tahun yang tercatat di dalam dataset V-Dem untuk Indonesia.")

kolom_pakai = ["year", selected_indicator] + pendamping
df_plot = df_idn[kolom_pakai].copy()
df_plot["year"] = pd.to_numeric(df_plot["year"], errors="coerce")
df_plot = df_plot.dropna(subset=["year"]).sort_values("year")
df_plot["year"] = df_plot["year"].astype(int)
df_plot = df_plot.rename(columns={"year": "Tahun"})

if df_plot.empty:
    st.warning("Tidak ada baris bertahun di file untuk indikator ini.")
    st.stop()

tahun_min, tahun_max = int(df_plot["Tahun"].min()), int(df_plot["Tahun"].max())
col_f1, col_f2 = st.columns(2)
with col_f1:
    tahun_mulai = st.number_input(
        "Dari Tahun:", min_value=tahun_min, max_value=tahun_max, value=tahun_min, step=1,
        key=f"vdem_y1_{selected_indicator}",
    )
with col_f2:
    tahun_akhir = st.number_input(
        "Sampai Tahun:", min_value=tahun_min, max_value=tahun_max, value=tahun_max, step=1,
        key=f"vdem_y2_{selected_indicator}",
    )

if tahun_mulai > tahun_akhir:
    st.warning("Tahun awal tidak boleh lebih besar dari tahun akhir.")
    st.stop()

df_view = df_plot[(df_plot["Tahun"] >= tahun_mulai) & (df_plot["Tahun"] <= tahun_akhir)].copy()
n_kosong = int(df_view[selected_indicator].isna().sum())

st.success(f"Berhasil memuat **{len(df_view)}** observasi historis untuk Indonesia!")
if n_kosong:
    st.warning(
        f"{n_kosong} tahun tidak punya nilai pada variabel ini. Barisnya tetap tampil di tabel dan "
        "unduhan, tetapi tidak digambar di grafik."
    )
if df_view["Tahun"].duplicated().any():
    st.warning(
        "Ada lebih dari satu baris untuk tahun yang sama di file. Semua baris ditampilkan apa adanya, "
        "tanpa diratakan."
    )
st.divider()

# Tombol Unduh
c1, c2 = st.columns(2)
c1.download_button(
    "📥 Unduh CSV",
    df_view.to_csv(index=False).encode("utf-8"),
    f"VDem_Indonesia_{selected_indicator}.csv",
    "text/csv",
    key="dl_vdem_csv",
    on_click="ignore",
)
buf = io.BytesIO()
with pd.ExcelWriter(buf, engine="openpyxl") as writer:
    df_view.to_excel(writer, index=False, sheet_name="V-Dem Indonesia")
c2.download_button(
    "📊 Unduh Excel (.xlsx)",
    buf.getvalue(),
    f"VDem_Indonesia_{selected_indicator}.xlsx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    key="dl_vdem_xl",
    on_click="ignore",
)

sitasi_vdem = dict(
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
tampilkan_sitasi(**sitasi_vdem)
tombol_tambah(
    sumber="V-Dem", kode=selected_indicator,
    indikator=nama_cb.get(selected_indicator.lower()) or selected_indicator,
    frekuensi="Tahunan",
    data=pd.DataFrame({
        "Periode": df_view["Tahun"].astype(str),
        "Dimensi": "(tidak ada)",
        "Nilai": df_view[selected_indicator],
    }),
    sitasi=sitasi_vdem, key="tambah_vdem",
)

# Grafik utama: pita rentang (codelow-codehigh) bila ada, lalu garis skor
low, high = f"{selected_indicator}_codelow", f"{selected_indicator}_codehigh"
g = df_view[df_view[selected_indicator].notna()]
fig = go.Figure()
if low in df_view.columns and high in df_view.columns:
    gb = df_view[df_view[low].notna() & df_view[high].notna()]
    if not gb.empty:
        fig.add_trace(go.Scatter(
            x=gb["Tahun"], y=gb[high], mode="lines", line=dict(width=0),
            showlegend=False, hoverinfo="skip",
        ))
        fig.add_trace(go.Scatter(
            x=gb["Tahun"], y=gb[low], mode="lines", line=dict(width=0),
            fill="tonexty", fillcolor=pita(warna(2)),
            name="Rentang ketidakpastian (codelow-codehigh)", hoverinfo="skip",
        ))
fig.add_trace(go.Scatter(
    x=g["Tahun"], y=g[selected_indicator],
    mode="lines+markers", name=f"Indonesia ({selected_indicator})",
    line=dict(width=2.8, color=warna(2)), marker=dict(size=6),
    hovertemplate="Tahun %{x}<br>Skor: %{y:,}<extra></extra>",
))
fig.update_layout(
    xaxis=dict(title="Tahun", tickmode="linear"),
    yaxis=dict(title=selected_indicator),
    hovermode="x unified",
    margin=dict(l=20, r=20, t=30, b=20),
)
st.plotly_chart(fig, use_container_width=True)

# Variabel pendamping lain: masing-masing dengan skala sendiri
lain = [c for c in pendamping if c not in (low, high)]
if lain:
    with st.expander("📈 Variabel pendamping (masing-masing dengan skala sendiri)"):
        for c in lain:
            gc = df_view[df_view[c].notna()]
            if gc.empty:
                continue
            fig_c = go.Figure()
            fig_c.add_trace(go.Scatter(
                x=gc["Tahun"], y=gc[c], mode="lines+markers", name=c,
                line=dict(width=2), marker=dict(size=5),
                hovertemplate="Tahun %{x}<br>Nilai: %{y:,}<extra></extra>",
            ))
            fig_c.update_layout(
                xaxis=dict(title="Tahun", tickmode="linear"), yaxis=dict(title=c),
                margin=dict(l=20, r=20, t=30, b=20),
            )
            st.plotly_chart(fig_c, use_container_width=True)

with st.expander("📋 Tabel Runtun Waktu Lengkap"):
    tabel = df_view.sort_values("Tahun", ascending=False)
    tampil = tabel.copy()
    for kol in tampil.columns:
        if kol != "Tahun":
            tampil[kol] = tampil[kol].map(lambda v: "" if pd.isna(v) else repr(float(v)))
    st.dataframe(tampil, use_container_width=True, hide_index=True)

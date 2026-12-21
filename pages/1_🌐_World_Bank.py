import io
import re
import time

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

from style_helper import warna
from sitasi_helper import tampilkan_sitasi
from keranjang_helper import tombol_tambah

st.set_page_config(page_title="World Bank Data Explorer - Indonesia", layout="wide")

st.title("🌐 World Bank Open Data Explorer - Indonesia")
st.write(
    "Eksplorasi ribuan indikator resmi **World Bank (World Development Indicators)** "
    "khusus untuk Indonesia secara otomatis dan real-time."
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

MAX_RETRY = 3
BATAS_WAKTU = 45  # detik per percobaan


def get_dengan_retry(url: str) -> requests.Response:
    """GET dengan pengulangan otomatis untuk timeout, koneksi putus, HTTP 429, dan HTTP 5xx.
    Jeda antar percobaan 2 lalu 4 detik. Gagal di percobaan terakhir = exception (tidak ikut di-cache)."""
    for percobaan in range(MAX_RETRY):
        terakhir = percobaan == MAX_RETRY - 1
        try:
            r = requests.get(url, headers=HEADERS, timeout=BATAS_WAKTU)
        except requests.RequestException as e:
            if terakhir:
                raise RuntimeError(
                    f"Server World Bank tidak merespons setelah {MAX_RETRY} percobaan ({type(e).__name__}). "
                    "Server mungkin sedang lambat, coba lagi beberapa saat."
                )
            time.sleep(2 * (percobaan + 1))
            continue
        if r.status_code == 429 or r.status_code >= 500:
            if terakhir:
                raise RuntimeError(
                    f"Server World Bank menolak atau gagal merespons (HTTP {r.status_code}) "
                    f"setelah {MAX_RETRY} percobaan. Coba lagi beberapa saat."
                )
            time.sleep(2 * (percobaan + 1))
            continue
        return r

# =============================================================================
# 1. LOAD KATALOG INDIKATOR — 100% LIVE DARI WDI API
# =============================================================================
@st.cache_data(ttl=86400, show_spinner=False)
def load_sources():
    """Daftar database World Bank live dari endpoint sources.
    Gagal = exception (tidak ikut di-cache), bukan daftar kosong."""
    res = get_dengan_retry("https://api.worldbank.org/v2/sources?format=json&per_page=500")
    if res.status_code != 200:
        raise RuntimeError(f"HTTP {res.status_code} dari server World Bank.")
    data = res.json()
    if not isinstance(data, list) or len(data) < 2 or not data[1]:
        raise RuntimeError("Respons daftar database kosong atau bentuknya tidak dikenali.")
    hasil = []
    for item in data[1]:
        sid, nama = item.get("id"), item.get("name")
        if not sid or not nama:
            continue
        # Database tanpa data tidak perlu ditawarkan; bila field ini tidak ada, database tetap ikut.
        if str(item.get("dataavailability", "Y")).strip().upper() in ("N", "FALSE"):
            continue
        hasil.append({"id": str(sid), "name": str(nama).strip()})
    if not hasil:
        raise RuntimeError("Tidak ada database yang tersedia pada respons API.")
    return sorted(hasil, key=lambda x: x["name"].lower())


@st.cache_data(ttl=86400, show_spinner=False)
def load_all_indicators(source_id: str):
    """Katalog indikator live untuk satu database World Bank.
    Gagal = exception (tidak ikut di-cache), bukan daftar kosong."""
    base = f"https://api.worldbank.org/v2/indicator?source={source_id}&format=json&per_page=3000"
    res = get_dengan_retry(base)
    if res.status_code != 200:
        raise RuntimeError(f"HTTP {res.status_code} dari server World Bank.")
    data = res.json()
    if not isinstance(data, list) or len(data) < 2 or not isinstance(data[0], dict):
        raise RuntimeError("Bentuk respons katalog tidak dikenali.")
    if not data[1]:
        # Database tanpa indikator bukan galat; ditangani sebagai daftar kosong.
        return []
    items = list(data[1])
    for halaman in range(2, int(data[0].get("pages", 1)) + 1):
        rp = get_dengan_retry(f"{base}&page={halaman}")
        if rp.status_code != 200:
            raise RuntimeError(f"HTTP {rp.status_code} pada halaman {halaman} katalog.")
        items.extend(rp.json()[1] or [])
    indicators = []
    for item in items:
        ind_id = item.get("id")
        ind_name = item.get("name")
        if ind_id and ind_name:
            indicators.append({
                "id": ind_id,
                "name": ind_name,
                "sourceNote": item.get("sourceNote", ""),
                "sourceOrg": item.get("sourceOrganization", "World Bank")
            })
    return indicators

try:
    with st.spinner("Menghubungkan ke daftar database World Bank..."):
        sumber_list = load_sources()
except Exception as e:
    st.error(f"Gagal memuat daftar database World Bank: {e}")
    st.stop()

# World Development Indicators (id 2) dipakai sebagai pilihan awal bila tersedia.
id_list = [s["id"] for s in sumber_list]
indeks_awal = id_list.index("2") if "2" in id_list else 0
peta_sumber = {s["id"]: s["name"] for s in sumber_list}

# Database tidak wajib dipilih: World Development Indicators dipakai secara bawaan,
# dan pemilihnya disembunyikan di dalam kotak lipat agar pencarian jadi langkah pertama.
with st.expander("🗂️ Ganti database World Bank (opsional)", expanded=False):
    st.caption(
        f"{len(sumber_list)} database tersedia di API World Bank, termasuk World Development Indicators, "
        "tata kelola, gender, pendidikan, kesehatan, kemiskinan, dan utang. "
        "Daftar ini ditarik langsung dari API. Biarkan apa adanya bila tidak yakin."
    )
    source_id = st.selectbox(
        "Database:", id_list, index=indeks_awal,
        format_func=lambda i: f"{peta_sumber[i]} (id {i})",
        key="db_wb",
    )
nama_sumber = peta_sumber[source_id]

try:
    with st.spinner(f"Menghubungkan ke katalog {nama_sumber}..."):
        all_indicators = load_all_indicators(source_id)
except Exception as e:
    st.error(f"Gagal memuat katalog indikator {nama_sumber}: {e}")
    st.stop()

if not all_indicators:
    st.warning(
        f"Database **{nama_sumber}** tidak mengembalikan satu pun indikator. Pilih database lain."
    )
    st.stop()

# =============================================================================
# 2. PENCARIAN BEBAS
# =============================================================================
st.subheader(f"1. Pencarian Indikator · {nama_sumber}")

# Topik cepat: setiap topik berisi beberapa kata kunci, dicocokkan dengan logika "salah satu kata".
TOPIK = {
    "💰 Ekonomi & Pertumbuhan": ["gdp", "growth", "gni", "value added"],
    "📉 Inflasi & Harga": ["inflation", "price", "deflator", "cpi"],
    "🏦 Keuangan & Perbankan": ["credit", "bank", "interest", "financial", "monetary"],
    "💸 Perdagangan": ["export", "import", "trade", "tariff", "balance of payments"],
    "💼 Fiskal & Utang": ["tax", "revenue", "debt", "expense", "fiscal", "deficit"],
    "📊 Kemiskinan & Ketimpangan": ["poverty", "gini", "income share", "inequality"],
    "👷 Ketenagakerjaan": ["employment", "unemployment", "labor", "labour", "wage"],
    "📚 Pendidikan": ["school", "education", "literacy", "pupil", "enrolment", "enrollment"],
    "🏥 Kesehatan": ["mortality", "health", "hospital", "disease", "immunization", "nutrition"],
    "👩 Gender": ["female", "women", "gender", "maternal"],
    "🏙️ Populasi & Urbanisasi": ["population", "urban", "rural", "migration"],
    "⚡ Energi": ["energy", "electricity", "fuel", "renewable"],
    "🌿 Iklim & Lingkungan": ["co2", "emission", "forest", "water", "climate"],
    "💻 Digital & ICT": ["internet", "mobile", "broadband", "telecom", "telephone"],
    "🏛️ Tata Kelola & Institusi": ["governance", "corruption", "rule of law", "regulatory", "accountability"],
    "🔬 Teknologi & Inovasi": ["research", "patent", "technology", "innovation"],
}

col_topik, col_cari = st.columns([1, 2])
with col_topik:
    # Kunci widget mengikuti database, sehingga topik kembali kosong saat database diganti.
    topik = st.selectbox(
        "⚡ Topik Cepat (opsional):",
        ["— Semua topik —"] + list(TOPIK.keys()),
        key=f"topik_{source_id}",
    )
with col_cari:
    query = st.text_input(
        "🔍 Kata kunci (opsional):",
        placeholder="Contoh: gdp per capita · rule of law · female labor · co2 emissions",
        key="q_wb",
    ).strip()

longgar = st.checkbox(
    "Cocokkan salah satu kata saja (pencarian longgar)",
    value=False,
    help="Secara bawaan semua kata harus ada pada nama atau kode indikator.",
    key="longgar_wb",
)

kata_topik = TOPIK.get(topik, [])
tokens = query.lower().split()

if not kata_topik and not tokens:
    st.info(
        "Pilih topik cepat atau ketik kata kunci untuk mulai mencari. "
        "Contoh: **gdp per capita**, **rule of law**, **female labor**, **co2 emissions**."
    )
    st.stop()


def cocok(ind) -> bool:
    teks = f"{ind['name']} {ind['id']}".lower()
    if kata_topik and not any(k in teks for k in kata_topik):
        return False
    if not tokens:
        return True
    return any(t in teks for t in tokens) if longgar else all(t in teks for t in tokens)


def urutan(ind):
    """Nama yang diawali kata kunci muncul lebih dulu, lalu yang memuatnya di awal kata."""
    nama = ind["name"].lower()
    acuan = tokens[0] if tokens else (kata_topik[0] if kata_topik else "")
    if acuan and nama.startswith(acuan):
        peringkat = 0
    elif acuan and re.search(r"\b" + re.escape(acuan), nama):
        peringkat = 1
    else:
        peringkat = 2
    return (peringkat, len(ind["name"]), nama)


results = sorted([ind for ind in all_indicators if cocok(ind)], key=urutan)

keterangan = []
if topik != "— Semua topik —":
    keterangan.append(f"topik **{topik}**")
if tokens:
    keterangan.append(("salah satu kata" if longgar else "semua kata") + f" dari **'{query}'**")
teks_filter = " dan ".join(keterangan)

if not results:
    st.warning(
        f"Tidak ditemukan indikator di **{nama_sumber}** untuk {teks_filter}. "
        "Coba kata kunci lain, aktifkan pencarian longgar, atau pilih database lain."
    )
    st.stop()

st.success(f"Ditemukan **{len(results)}** indikator di {nama_sumber} untuk {teks_filter}.")

# =============================================================================
# 2. PILIH INDIKATOR
# =============================================================================
selected_ind = st.selectbox(
    "Pilih Indikator:",
    options=results,
    format_func=lambda item: f"{item['name']} — {item['id']}",
)

kode_indikator = selected_ind["id"]
link_resmi = f"https://data.worldbank.org/indicator/{kode_indikator}?locations=ID"

with st.expander("ℹ️ Definisi & Metodologi Resmi", expanded=False):
    st.markdown(f"**Database:** {nama_sumber} (id {source_id})")
    st.markdown(f"**Kode Indikator:** `{kode_indikator}`")
    st.markdown(f"**Organisasi Sumber:** {selected_ind['sourceOrg']}")
    note = selected_ind.get("sourceNote", "")
    st.markdown(f"**Definisi:** {note if note else 'Tidak ada deskripsi rinci.'}")
    st.markdown(f"🔗 [Lihat di World Bank]({link_resmi})")

def tarik_data_idn(kode: str, source_id: str = "2"):
    """Semua halaman data Indonesia untuk satu indikator pada satu database.
    Error API, jumlah baris tidak lengkap, atau baris negara lain ditolak dengan exception."""
    url = (
        f"https://api.worldbank.org/v2/country/IDN/indicator/{kode}"
        f"?format=json&per_page=1000&source={source_id}"
    )
    r = get_dengan_retry(url)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} dari server World Bank.")
    payload = r.json()
    if not isinstance(payload, list) or not payload or not isinstance(payload[0], dict):
        raise RuntimeError("Bentuk respons tidak dikenali.")
    meta = payload[0]
    if "message" in meta:
        pesan = meta["message"]
        if isinstance(pesan, list):
            pesan = "; ".join(str(m.get("value", m)) if isinstance(m, dict) else str(m) for m in pesan)
        raise RuntimeError(f"API World Bank menolak permintaan: {pesan}")
    items = list(payload[1] or []) if len(payload) > 1 else []
    for halaman in range(2, int(meta.get("pages", 1)) + 1):
        rp = get_dengan_retry(f"{url}&page={halaman}")
        if rp.status_code != 200:
            raise RuntimeError(f"HTTP {rp.status_code} pada halaman {halaman}.")
        pj = rp.json()
        items.extend((pj[1] if len(pj) > 1 else None) or [])
    total = meta.get("total")
    if total is not None and len(items) != int(total):
        raise RuntimeError(
            f"Jumlah baris terkumpul ({len(items)}) tidak sama dengan total di API ({total}). Data ditolak."
        )
    for it in items:
        iso = it.get("countryiso3code")
        if iso and iso != "IDN":
            raise RuntimeError(f"Baris negara {iso} muncul pada penarikan Indonesia. Data ditolak.")
    return meta, items

# =============================================================================
# 4. PENARIKAN DATA INDONESIA — 100% LIVE
# =============================================================================
st.subheader("2. Penarikan Data Indonesia")

if st.button("📊 Ambil Data Indonesia", type="primary"):
    with st.spinner(f"Mengunduh data untuk '{selected_ind['name']}'..."):
        try:
            meta_resp, items_api = tarik_data_idn(kode_indikator, source_id)
            records = []

            for item in items_api:
                thn = item.get("date")
                val = item.get("value")
                if thn is not None and val is not None:
                    try:
                        records.append({
                            "Tahun": int(thn),
                            "nilai_raw": float(val)
                        })
                    except (ValueError, TypeError):
                        continue

            if not records:
                st.session_state["wb_hasil"] = {"kosong": True, "nama": selected_ind["name"]}
            else:
                # Satuan mengikuti nama indikator resmi World Bank (tanpa tebakan)
                df = (
                    pd.DataFrame(records)
                    .rename(columns={"nilai_raw": "Nilai"})
                    .sort_values(by="Tahun", ascending=True)
                    .reset_index(drop=True)
                )
                df["Indikator"] = selected_ind["name"]
                df["Kode Indikator"] = kode_indikator
                df["Database"] = f"{nama_sumber} (id {source_id})"
                df["Organisasi Sumber"] = selected_ind["sourceOrg"]
                if meta_resp.get("lastupdated"):
                    df["Pembaruan WDI"] = meta_resp["lastupdated"]

                st.session_state["wb_hasil"] = {
                    "kosong": False,
                    "df": df,
                    "nama": selected_ind["name"],
                    "kode": kode_indikator,
                    "link": link_resmi,
                    "nama_sumber": nama_sumber,
                    "lastupdated": meta_resp.get("lastupdated"),
                }

        except Exception as e:
            st.session_state["wb_hasil"] = None
            st.error(f"Gagal mengambil data dari server World Bank: {e}")

hasil = st.session_state.get("wb_hasil")

if hasil:
    st.divider()

    if hasil["kosong"]:
        st.warning(
            f"Indikator **'{hasil['nama']}'** terdaftar di World Bank "
            "namun data untuk Indonesia belum tersedia. Silakan pilih indikator lain."
        )
    else:
        df = hasil["df"]
        st.markdown(f"**Hasil untuk indikator `{hasil['kode']}`:** {hasil['nama']}")

        if df["Tahun"].duplicated().any():
            st.warning(
                "Ada lebih dari satu nilai untuk tahun yang sama. Semua baris ditampilkan apa adanya, "
                "tanpa diratakan."
            )

        st.success(f"Berhasil menarik **{len(df)}** observasi tahunan untuk Indonesia!")
        st.markdown(f"🔗 **Halaman Resmi World Bank:** [{hasil['nama']}]({hasil['link']})")

        # Tombol Download
        col1, col2 = st.columns(2)
        col1.download_button(
            "📥 Unduh CSV",
            df.to_csv(index=False).encode("utf-8"),
            f"{hasil['kode']}_indonesia.csv",
            "text/csv",
            on_click="ignore"
        )
        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="World Bank Data")
        col2.download_button(
            "📊 Unduh Excel (.xlsx)",
            buffer.getvalue(),
            f"{hasil['kode']}_indonesia.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            on_click="ignore"
        )

        sitasi_wb = dict(
            penulis="World Bank",
            judul=hasil["nama"],
            kode=hasil["kode"],
            tahun_sumber=hasil["lastupdated"],
            basis_data=hasil["nama_sumber"],
            url=hasil["link"],
        )
        tampilkan_sitasi(**sitasi_wb)
        tombol_tambah(
            sumber="World Bank", kode=hasil["kode"], indikator=hasil["nama"], frekuensi="Tahunan",
            data=pd.DataFrame({"Periode": df["Tahun"].astype(str), "Dimensi": "(tidak ada)", "Nilai": df["Nilai"]}),
            sitasi=sitasi_wb, key="tambah_wb",
        )

        # Visualisasi Plotly
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=df["Tahun"],
            y=df["Nilai"],
            mode="lines+markers",
            name="Indonesia (World Bank)",
            line=dict(width=2.5, color=warna(0)),
            marker=dict(size=7),
            hovertemplate="Tahun %{x}<br>Nilai: %{y:,}<extra></extra>"
        ))
        fig.update_layout(
            xaxis=dict(title="Tahun", tickmode="linear"),
            yaxis=dict(title=hasil["nama"]),
            hovermode="x unified",
            margin=dict(l=20, r=20, t=30, b=20)
        )
        st.plotly_chart(fig, use_container_width=True)

        with st.expander("📋 Tabel Angka Lengkap"):
            tabel = df.sort_values(by="Tahun", ascending=False)
            st.dataframe(
                pd.DataFrame({
                    "Tahun": tabel["Tahun"],
                    "Nilai": tabel["Nilai"].map(lambda v: repr(float(v))),
                }),
                use_container_width=True,
                hide_index=True
            )

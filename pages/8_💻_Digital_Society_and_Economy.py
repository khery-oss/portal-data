import io
import os
import time

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

from style_helper import pita, warna
from sitasi_helper import (DSP_PENULIS_APA, DSP_PENULIS_BIBTEX, DSP_TAHUN,
                           DSP_VERSI, tampilkan_sitasi)
from keranjang_helper import tombol_tambah

st.set_page_config(
    page_title="Digital Society & Economy - IE IndoEcon Explorer",
    page_icon="💻",
    layout="wide"
)

st.title("💻 Digital Society & Economy - Indonesia")
st.markdown(
    "Eksplorasi komprehensif **inklusi keuangan & pembayaran digital serta tata kelola digital Indonesia** "
    "dari sumber resmi internasional. Indikator infrastruktur & akses digital (internet, seluler, broadband) "
    "tersedia di modul **World Bank** melalui topik cepat *Digital & ICT*."
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}
MAX_RETRY = 3
BATAS_WAKTU = 45  # detik per percobaan


# =============================================================================
# LAPISAN API (World Bank Findex)
# =============================================================================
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


@st.cache_data(ttl=86400, show_spinner=False)
def load_findex_indicators():
    """Katalog Findex live (source=33). Gagal = exception (tidak ikut di-cache), bukan daftar kosong."""
    base = "https://api.worldbank.org/v2/indicator?source=33&format=json&per_page=3000"
    res = get_dengan_retry(base)
    if res.status_code != 200:
        raise RuntimeError(f"HTTP {res.status_code} dari server World Bank.")
    data = res.json()
    if not isinstance(data, list) or len(data) < 2 or not data[1]:
        raise RuntimeError("Respons katalog kosong atau bentuknya tidak dikenali.")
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
                "sourceOrg": item.get("sourceOrganization", "World Bank"),
            })
    return indicators


def tarik_data_idn(kode: str):
    """Semua halaman data Indonesia untuk satu indikator. Mengembalikan (meta, items).
    Error API, jumlah baris tidak lengkap, atau baris negara lain ditolak dengan exception."""
    url = f"https://api.worldbank.org/v2/country/IDN/indicator/{kode}?format=json&per_page=1000"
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
# DATA DSP (CSV lokal)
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
def load_dsp(sidik):
    if sidik is None:
        return None
    return pd.read_csv(sidik[0], low_memory=False)


# kolom identitas yang bukan variabel data
DSP_KOLOM_IDENTITAS = {
    "country_name", "country_text_id", "country_id", "year", "historical_date",
    "project", "historical", "histname", "codingstart", "codingend", "COWcode",
}


tab_findex, tab_dsp = st.tabs([
    "💳 Inklusi Keuangan & Pembayaran Digital",
    "🛡️ Tata Kelola Digital (DSP)"
])

# =============================================================================
# TAB 1: WORLD BANK GLOBAL FINDEX — LIVE API
# =============================================================================
with tab_findex:
    st.subheader("💳 World Bank Global Findex Database (Indonesia)")
    st.markdown(
        "Indikator inklusi keuangan, kepemilikan akun, pembayaran digital, dan mobile money "
        "dari **World Bank Global Findex** via World Bank Data API — *100% Live API*."
    )

    try:
        with st.spinner("Menghubungkan ke katalog World Bank Findex..."):
            findex_indicators = load_findex_indicators()
    except Exception as e:
        findex_indicators = None
        st.error(f"Gagal memuat katalog Findex: {e}")

    if findex_indicators:
        query_fin = st.text_input(
            "🔍 Cari indikator Findex:",
            placeholder="Contoh: account, mobile, payment, credit, digital, saved, borrowed",
            value="account",
            key="q_fin"
        ).strip()

        if query_fin:
            tokens_fin = query_fin.lower().split()
            results_fin = [
                ind for ind in findex_indicators
                if any(t in ind["name"].lower() or t in ind["id"].lower() for t in tokens_fin)
            ]
        else:
            results_fin = list(findex_indicators)
        results_fin = sorted(results_fin, key=lambda x: (len(x["name"]), x["name"]))

        if not results_fin:
            st.warning("Tidak ditemukan indikator Findex untuk kata kunci tersebut.")
        else:
            st.success(f"Ditemukan **{len(results_fin)}** indikator Findex.")

            sel_fin = st.selectbox(
                "Pilih Indikator Findex:",
                options=results_fin,
                format_func=lambda x: x["name"],
                key="sel_fin"
            )
            link_fin = f"https://data.worldbank.org/indicator/{sel_fin['id']}?locations=ID"

            with st.expander("ℹ️ Metadata & Definisi", expanded=False):
                st.markdown(f"**Kode Indikator:** `{sel_fin['id']}`")
                st.markdown(f"**Sumber:** {sel_fin['sourceOrg']}")
                if sel_fin.get("sourceNote"):
                    st.markdown(f"**Definisi:** {sel_fin['sourceNote']}")
                st.markdown(f"🔗 [Lihat di World Bank]({link_fin}) · [World Bank Global Findex](https://www.worldbank.org/en/publication/globalfindex)")

            if st.button("📊 Ambil Data Findex Indonesia", type="primary", key="btn_fin"):
                with st.spinner(f"Menarik data untuk '{sel_fin['name']}'..."):
                    try:
                        meta_resp, items_api = tarik_data_idn(sel_fin["id"])
                        records = []
                        for item in items_api:
                            thn = item.get("date")
                            val = item.get("value")
                            if thn is not None and val is not None:
                                try:
                                    records.append({"Tahun": int(thn), "Nilai": float(val)})
                                except (ValueError, TypeError):
                                    continue
                        if not records:
                            st.session_state["findex_hasil"] = {"kosong": True, "nama": sel_fin["name"]}
                        else:
                            df_new = (
                                pd.DataFrame(records)
                                .sort_values(by="Tahun", ascending=True)
                                .reset_index(drop=True)
                            )
                            df_new["Indikator"] = sel_fin["name"]
                            df_new["Kode Indikator"] = sel_fin["id"]
                            df_new["Organisasi Sumber"] = sel_fin["sourceOrg"]
                            if meta_resp.get("lastupdated"):
                                df_new["Pembaruan WDI"] = meta_resp["lastupdated"]
                            st.session_state["findex_hasil"] = {
                                "kosong": False, "df": df_new, "nama": sel_fin["name"],
                                "id": sel_fin["id"], "link": link_fin,
                            }
                    except Exception as e:
                        st.session_state["findex_hasil"] = None
                        st.error(f"Gagal mengambil data: {e}")

            hasil_fin = st.session_state.get("findex_hasil")
            if hasil_fin:
                if hasil_fin["kosong"]:
                    st.warning(
                        f"Indikator **'{hasil_fin['nama']}'** terdaftar di World Bank namun data untuk Indonesia "
                        "belum tersedia. Silakan pilih indikator lain."
                    )
                else:
                    df_fin = hasil_fin["df"]
                    st.success(f"Berhasil menarik **{len(df_fin)}** observasi dari World Bank Findex!")
                    if df_fin["Tahun"].duplicated().any():
                        st.warning(
                            "Ada lebih dari satu nilai untuk tahun yang sama. Semua baris ditampilkan apa adanya, "
                            "tanpa diratakan."
                        )
                    st.divider()
                    st.markdown(f"🔗 **Halaman Resmi World Bank:** [{hasil_fin['nama']}]({hasil_fin['link']})")

                    c1, c2 = st.columns(2)
                    c1.download_button("📥 Unduh CSV", df_fin.to_csv(index=False).encode("utf-8"),
                        f"Findex_IDN_{hasil_fin['id']}.csv", "text/csv", key="dl_fin_csv", on_click="ignore")
                    buf = io.BytesIO()
                    with pd.ExcelWriter(buf, engine="openpyxl") as w:
                        df_fin.to_excel(w, index=False, sheet_name="Findex")
                    c2.download_button("📊 Unduh Excel (.xlsx)", buf.getvalue(),
                        f"Findex_IDN_{hasil_fin['id']}.xlsx",
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key="dl_fin_xl", on_click="ignore")

                    sitasi_fin = dict(
                        penulis="World Bank",
                        judul=hasil_fin["nama"],
                        kode=hasil_fin["id"],
                        tahun_sumber=df_fin["Pembaruan WDI"].iloc[0] if "Pembaruan WDI" in df_fin.columns else None,
                        basis_data="Global Findex Database",
                        url=hasil_fin["link"],
                    )
                    tampilkan_sitasi(**sitasi_fin)
                    tombol_tambah(
                        sumber="Findex", kode=hasil_fin["id"], indikator=hasil_fin["nama"], frekuensi="Tahunan",
                        data=pd.DataFrame({
                            "Periode": df_fin["Tahun"].astype(str),
                            "Dimensi": "(tidak ada)",
                            "Nilai": df_fin["Nilai"],
                        }),
                        sitasi=sitasi_fin, key="tambah_findex",
                    )

                    fig = go.Figure()
                    fig.add_trace(go.Scatter(
                        x=df_fin["Tahun"], y=df_fin["Nilai"],
                        mode="lines+markers", name="Indonesia (Findex)",
                        line=dict(width=2.5, color=warna(0)), marker=dict(size=7),
                        hovertemplate="Tahun %{x}<br>Nilai: %{y:,}<extra></extra>"
                    ))
                    fig.update_layout(
                        xaxis=dict(title="Tahun", tickmode="linear"),
                        yaxis=dict(title=hasil_fin["nama"]),
                        hovermode="x unified", margin=dict(l=20, r=20, t=30, b=20)
                    )
                    st.plotly_chart(fig, use_container_width=True)

                    with st.expander("📋 Tabel Lengkap"):
                        tabel = df_fin.sort_values("Tahun", ascending=False)
                        st.dataframe(
                            pd.DataFrame({
                                "Tahun": tabel["Tahun"],
                                "Nilai": tabel["Nilai"].map(lambda v: repr(float(v))),
                            }),
                            use_container_width=True, hide_index=True
                        )

# =============================================================================
# TAB 2: DIGITAL SOCIETY PROJECT (DSP) — CSV LOKAL
# =============================================================================
with tab_dsp:
    st.subheader("🛡️ Digital Society Project (DSP) - Tata Kelola & Kebebasan Digital")
    st.markdown(
        "Analisis disinformasi, sensor internet, pembatasan jaringan, dan kebebasan digital "
        "dari **Digital Society Project (DSP)** — data berbasis file CSV resmi DSP."
    )

    with st.expander("📂 Panduan Setup File DSP", expanded=False):
        st.markdown("""
        Modul ini membutuhkan file **`DSP_CY_IDN.csv`** di root folder repository GitHub.

        **Cara mendapatkan file:**
        - Unduh dataset dari situs resmi: [Digital Society Project](https://www.digitalsocietyproject.net/)
        - Filter baris dengan `country_text_id == 'IDN'` lalu simpan sebagai `DSP_CY_IDN.csv`
        - Atau gunakan skrip berikut:
        ```python
        import pandas as pd
        df = pd.read_csv("DSP_full_dataset.csv", low_memory=False)
        df[df["country_text_id"] == "IDN"].to_csv("DSP_CY_IDN.csv", index=False)
        ```
        """)

    try:
        df_dsp = load_dsp(sidik_berkas(("DSP_CY_IDN.csv", "data/DSP_CY_IDN.csv")))
    except Exception as e:
        df_dsp = None
        st.error(f"Gagal membaca file DSP: {e}")

    if df_dsp is None:
        st.info(
            "File `DSP_CY_IDN.csv` belum ditemukan di root folder repository. "
            "Buka panduan setup di atas untuk instruksi unduh dan persiapan file."
        )
    elif df_dsp.empty:
        st.error("File DSP ditemukan namun tidak berisi data.")
    elif "year" not in df_dsp.columns:
        st.error("Kolom `year` tidak ditemukan di file DSP.")
    elif "country_text_id" in df_dsp.columns and (set(df_dsp["country_text_id"].dropna().unique()) - {"IDN"}):
        st.error(
            "File DSP memuat baris negara selain Indonesia (`country_text_id` bukan `IDN`). "
            "Data ditolak. Filter file sesuai panduan setup di atas."
        )
    else:
        numerik = [
            c for c in df_dsp.columns
            if c not in DSP_KOLOM_IDENTITAS and pd.api.types.is_numeric_dtype(df_dsp[c])
        ]
        # variabel utama = kolom yang punya variabel pendamping (_codelow, _sd) di file
        utama = [c for c in numerik if f"{c}_codelow" in df_dsp.columns or f"{c}_sd" in df_dsp.columns]

        opsi_mode = ["⭐ Variabel utama (punya variabel pendamping)", "🔍 Semua kolom numerik di file"]
        mode_dsp = st.radio("Pilih daftar variabel:", opsi_mode, horizontal=True, key="mode_dsp") if utama else opsi_mode[1]
        daftar = utama if mode_dsp == opsi_mode[0] else numerik

        cari = st.text_input(
            "🔍 Cari variabel (kode):", placeholder="Contoh: v2smgovdom, filcap, shut, privex", key="q_dsp"
        ).strip().lower()
        if cari:
            daftar = [c for c in daftar if cari in c.lower()]

        if not daftar:
            st.warning("Tidak ada variabel yang cocok di file DSP. Ubah kata kunci atau daftar variabel.")
        else:
            var_code = st.selectbox(f"Pilih dari {len(daftar)} variabel tersedia:", daftar, key="sel_dsp")
            pendamping = [
                c for c in numerik
                if c != var_code and c.startswith(var_code + "_")
            ]

            with st.expander("📖 Metadata Variabel DSP", expanded=False):
                st.markdown(f"**Kode Variabel:** `{var_code}`")
                st.markdown(
                    "**Definisi:** file data tidak memuat deskripsi variabel; "
                    "definisi resmi tersedia di codebook DSP."
                )
                if pendamping:
                    st.markdown(f"**Variabel pendamping di file:** `{', '.join(pendamping)}`")
                st.markdown("🔗 [Digital Society Project](https://www.digitalsocietyproject.net/)")

            kolom_pakai = ["year", var_code] + pendamping
            df_plot = df_dsp[kolom_pakai].copy()
            df_plot["year"] = pd.to_numeric(df_plot["year"], errors="coerce")
            df_plot = df_plot.dropna(subset=["year"]).sort_values("year")
            df_plot["year"] = df_plot["year"].astype(int)

            tahun_min, tahun_max = int(df_plot["year"].min()), int(df_plot["year"].max())
            col_f1, col_f2 = st.columns(2)
            with col_f1:
                thn_mulai = st.number_input("Dari Tahun:", min_value=tahun_min, max_value=tahun_max,
                                            value=tahun_min, step=1, key=f"dsp_y1_{var_code}")
            with col_f2:
                thn_akhir = st.number_input("Sampai Tahun:", min_value=tahun_min, max_value=tahun_max,
                                            value=tahun_max, step=1, key=f"dsp_y2_{var_code}")

            if thn_mulai > thn_akhir:
                st.warning("Tahun awal tidak boleh lebih besar dari tahun akhir.")
            else:
                df_view = df_plot[(df_plot["year"] >= thn_mulai) & (df_plot["year"] <= thn_akhir)].copy()
                n_kosong = int(df_view[var_code].isna().sum())
                st.success(f"Memuat **{len(df_view)}** observasi dari file DSP.")
                if n_kosong:
                    st.warning(
                        f"{n_kosong} tahun tidak punya nilai pada variabel ini. Barisnya tetap tampil di tabel "
                        "dan unduhan, tetapi tidak digambar di grafik."
                    )
                st.divider()

                c1, c2 = st.columns(2)
                c1.download_button(
                    "📥 Unduh CSV", df_view.to_csv(index=False).encode("utf-8"),
                    f"DSP_{var_code}_Indonesia.csv", "text/csv", key="dl_dsp_csv", on_click="ignore"
                )
                buf_dsp = io.BytesIO()
                with pd.ExcelWriter(buf_dsp, engine="openpyxl") as w:
                    df_view.to_excel(w, index=False, sheet_name="DSP Data")
                c2.download_button(
                    "📊 Unduh Excel (.xlsx)", buf_dsp.getvalue(),
                    f"DSP_{var_code}_Indonesia.xlsx",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="dl_dsp_xl", on_click="ignore"
                )

                sitasi_dsp = dict(
                    penulis_apa=DSP_PENULIS_APA,
                    penulis_bibtex=DSP_PENULIS_BIBTEX,
                    judul="Digital Society Project Dataset",
                    versi=DSP_VERSI,
                    tahun_sumber=DSP_TAHUN,
                    url="https://digitalsocietyproject.org/data/",
                    akses=False,
                )
                tampilkan_sitasi(**sitasi_dsp)
                tombol_tambah(
                    sumber="DSP", kode=var_code, indikator=var_code, frekuensi="Tahunan",
                    data=pd.DataFrame({
                        "Periode": df_view["year"].astype(str),
                        "Dimensi": "(tidak ada)",
                        "Nilai": df_view[var_code],
                    }),
                    sitasi=sitasi_dsp, key="tambah_dsp",
                )

                # Grafik utama: pita rentang (codelow-codehigh) bila ada, lalu garis variabel
                g = df_view[df_view[var_code].notna()]
                fig_dsp = go.Figure()
                low, high = f"{var_code}_codelow", f"{var_code}_codehigh"
                if low in df_view.columns and high in df_view.columns:
                    gb = df_view[df_view[low].notna() & df_view[high].notna()]
                    if not gb.empty:
                        fig_dsp.add_trace(go.Scatter(
                            x=gb["year"], y=gb[high], mode="lines", line=dict(width=0),
                            showlegend=False, hoverinfo="skip"
                        ))
                        fig_dsp.add_trace(go.Scatter(
                            x=gb["year"], y=gb[low], mode="lines", line=dict(width=0),
                            fill="tonexty", fillcolor=pita(warna(3)),
                            name="Rentang ketidakpastian (codelow-codehigh)", hoverinfo="skip"
                        ))
                fig_dsp.add_trace(go.Scatter(
                    x=g["year"], y=g[var_code], mode="lines+markers", name=var_code,
                    line=dict(width=2.5, color=warna(3)), marker=dict(size=7),
                    hovertemplate="Tahun %{x}<br>Skor: %{y}<extra></extra>"
                ))
                fig_dsp.update_layout(
                    xaxis=dict(title="Tahun", tickmode="linear"),
                    yaxis=dict(title=var_code),
                    hovermode="x unified", margin=dict(l=20, r=20, t=30, b=20)
                )
                st.plotly_chart(fig_dsp, use_container_width=True)

                # Variabel pendamping lain digambar sendiri-sendiri, tidak digabung ke sumbu skor
                lain = [c for c in pendamping if c not in (low, high)]
                if lain:
                    with st.expander("📈 Variabel pendamping (masing-masing dengan skala sendiri)"):
                        for c in lain:
                            gc = df_view[df_view[c].notna()]
                            if gc.empty:
                                continue
                            fig_c = go.Figure()
                            fig_c.add_trace(go.Scatter(
                                x=gc["year"], y=gc[c], mode="lines+markers", name=c,
                                line=dict(width=2), marker=dict(size=5),
                                hovertemplate="Tahun %{x}<br>Nilai: %{y}<extra></extra>"
                            ))
                            fig_c.update_layout(
                                xaxis=dict(title="Tahun", tickmode="linear"), yaxis=dict(title=c),
                                margin=dict(l=20, r=20, t=30, b=20)
                            )
                            st.plotly_chart(fig_c, use_container_width=True)

                with st.expander("📋 Tabel Data Lengkap"):
                    tabel = df_view.sort_values("year", ascending=False)
                    tampil = tabel.copy()
                    for kol in tampil.columns:
                        if kol != "year":
                            tampil[kol] = tampil[kol].map(lambda v: "" if pd.isna(v) else repr(float(v)))
                    st.dataframe(tampil, use_container_width=True, hide_index=True)

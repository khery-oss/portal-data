import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st


# Palet garis grafik dipakai bersama oleh semua modul agar tampilannya seragam.
# Dua versi: warna terang untuk latar gelap, warna pekat untuk latar terang.
# Keduanya sudah diuji rasio kontrasnya minimal 3,0 terhadap latar masing-masing.
# Konfigurasi Plotly untuk semua grafik (dipakai tampilkan_grafik). Bilah alat, zoom dengan
# gulir, dan klik ganda dimatikan agar grafik tidak menyerap gerakan jari di HP; hover tetap aktif.
CHART_CONFIG = {"displayModeBar": False, "scrollZoom": False, "doubleClick": False}

WARNA_UNTUK_LATAR_GELAP = ["#2DD4BF", "#38BDF8", "#818CF8", "#F59E0B", "#F472B6", "#A3E635"]
WARNA_UNTUK_LATAR_TERANG = ["#0F766E", "#0369A1", "#4338CA", "#B45309", "#BE185D", "#4D7C0F"]


def tema_gelap() -> bool:
    """True bila tema Streamlit yang aktif bertipe gelap. Bila tidak diketahui, anggap gelap."""
    try:
        base = st.get_option("theme.base")
        if base:
            return str(base).lower() == "dark"
    except Exception:
        pass
    return True


def palet() -> list:
    """Palet garis yang sesuai dengan tema aktif."""
    return WARNA_UNTUK_LATAR_GELAP if tema_gelap() else WARNA_UNTUK_LATAR_TERANG


def warna(i: int = 0) -> str:
    """Warna garis ke-i dari palet bersama, mengikuti tema aktif."""
    p = palet()
    return p[i % len(p)]


def pita(hex_warna: str, alpha: float = 0.15) -> str:
    """Versi transparan dari satu warna palet, untuk pita rentang ketidakpastian."""
    h = hex_warna.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r}, {g}, {b}, {alpha})"


# Rentang tahun maksimal yang masih ditampilkan satu label per tahun.
BATAS_LABEL_TAHUNAN = 20


def _rentang_tahun_sumbu_x(fig: go.Figure):
    """("angka" | "tanggal", rentang dalam tahun) untuk sumbu x, atau None bila sumbu berupa teks."""
    nilai_x = []
    for jejak in fig.data:
        if getattr(jejak, "x", None) is not None:
            nilai_x.extend(x for x in jejak.x if x is not None)
    if not nilai_x:
        return None
    try:
        angka = [float(x) for x in nilai_x]
        return "angka", max(angka) - min(angka)
    except (TypeError, ValueError):
        pass
    if all(isinstance(x, str) for x in nilai_x) and not all(any(c in x for c in "-/") for x in nilai_x):
        return None  # Label teks seperti nama kategori.
    try:
        tanggal = pd.to_datetime(pd.Series(nilai_x), errors="raise", format="mixed")
    except (TypeError, ValueError):
        return None  # Teks seperti "2024-Q1": biarkan apa adanya.
    return "tanggal", (tanggal.max() - tanggal.min()).days / 365.25


def tampilkan_grafik(fig: go.Figure) -> None:
    """Tampilkan grafik Plotly dengan template tema situs (bukan tema bawaan Streamlit).

    Sumbu x bertipe tahun yang memakai tickmode="linear" menampilkan satu label per tahun.
    Untuk rentang panjang label itu saling menumpuk, jadi di atas BATAS_LABEL_TAHUNAN tahun
    jarak label dipilih otomatis oleh Plotly dan ditampilkan sebagai bilangan bulat.

    Gestur seret dimatikan (dragmode=False) dan CHART_CONFIG dikirim, agar di HP menggeser jari
    di atas grafik menggulir halaman, bukan memperbesar atau menggeser grafik. Untuk deret lebih
    dari BATAS_LABEL_TAHUNAN tahun, penggeser periode (rangeslider) ditampilkan di bawah grafik.
    """
    # Template situs dipasang langsung ke figure. Mengandalkan pio.templates.default tidak cukup:
    # Streamlit mengganti default itu menjadi "streamlit" saat modul grafiknya dimuat, sehingga pada
    # tampilan pertama setelah aplikasi menyala grafik tampil putih tanpa tema.
    nama_template = "atlas_ledger_dark" if tema_gelap() else "atlas_ledger_light"
    if nama_template not in pio.templates:
        _register_plotly_theme()  # Halaman dibuka langsung tanpa app.py sempat mendaftarkan template.
    fig.update_layout(template=pio.templates[nama_template])
    rentang = _rentang_tahun_sumbu_x(fig)
    if fig.layout.xaxis.tickmode == "linear" and fig.layout.xaxis.dtick is None:
        if rentang is not None and rentang[0] == "angka" and rentang[1] > BATAS_LABEL_TAHUNAN:
            fig.update_xaxes(tickmode="auto", tickformat="d")
    # Deret panjang: penggeser periode di bawah grafik. Pengguna menyeret kedua ujungnya untuk
    # memilih rentang tahun (label jadi per tahun) dan menyeret bagian tengahnya ke kiri/kanan.
    # Hanya mengubah bagian yang ditampilkan; data tidak dipotong atau diubah.
    if rentang is not None and rentang[1] > BATAS_LABEL_TAHUNAN:
        fig.update_xaxes(rangeslider=dict(
            visible=True, thickness=0.12,
            # Latar dan bingkai tipis agar strip terbaca sebagai alat yang bisa digeser.
            bgcolor="rgba(148, 163, 184, 0.10)", bordercolor="rgba(148, 163, 184, 0.45)", borderwidth=1,
        ))
    # Tanpa gestur seret (zoom/geser), sehingga di HP gerakan jari di atas grafik diteruskan
    # sebagai gulir halaman. Hover (mis. hovermode="x unified") tidak terpengaruh.
    fig.update_layout(dragmode=False)
    st.plotly_chart(fig, width="stretch", theme=None, config=CHART_CONFIG)
    if fig.layout.xaxis.rangeslider.visible:
        st.caption("Geser kedua ujung strip di bawah grafik untuk memilih periode; geser bagian tengahnya untuk berpindah tahun.")


def _register_plotly_theme() -> None:
    """Mendaftarkan dua template Plotly (gelap dan terang) lalu memilih sesuai tema aktif."""
    def bangun(teks_sumbu, grid, hover_bg, hover_border, hover_teks, warna_garis):
        return go.layout.Template(
            layout=dict(
                font=dict(family="Geist, sans-serif", size=12, color=teks_sumbu),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                colorway=warna_garis,
                # Legenda mendatar di atas grafik. Legenda tegak di kanan (bawaan Plotly) menghimpit
                # area grafik di layar HP yang sempit.
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
                xaxis=dict(
                    showgrid=True, gridcolor=grid, zeroline=False, showline=False, automargin=True,
                    tickfont=dict(family="Geist Mono, monospace", size=11, color=teks_sumbu),
                ),
                yaxis=dict(
                    showgrid=True, gridcolor=grid, zeroline=False, showline=False, automargin=True,
                    tickfont=dict(family="Geist Mono, monospace", size=11, color=teks_sumbu),
                ),
                hoverlabel=dict(
                    bgcolor=hover_bg, bordercolor=hover_border,
                    font=dict(family="Geist Mono, monospace", size=12, color=hover_teks),
                ),
            )
        )

    # Teks sumbu dinaikkan kontrasnya: #94A3B8 (gelap) dan #475569 (terang).
    # Grid gelap 0.22 (bukan 0.12) agar tetap terlihat di atas latar hitam pekat.
    pio.templates["atlas_ledger_dark"] = bangun(
        "#94A3B8", "rgba(148, 163, 184, 0.22)", "#0F172A", "#334155", "#F8FAFC",
        WARNA_UNTUK_LATAR_GELAP,
    )
    pio.templates["atlas_ledger_light"] = bangun(
        "#475569", "rgba(71, 85, 105, 0.16)", "#FFFFFF", "#CBD5E1", "#0F172A",
        WARNA_UNTUK_LATAR_TERANG,
    )
    pio.templates.default = "atlas_ledger_dark" if tema_gelap() else "atlas_ledger_light"


def apply_custom_theme() -> None:
    """Menerapkan Geist/Geist Mono, tata letak editorial bersih, template Plotly, dan adaptasi Light/Dark."""
    _register_plotly_theme()
    # Font dimuat lewat <link> pada panggilan markdown TERPISAH. Tag <link> memulai blok HTML
    # yang berakhir di baris kosong pertama, sehingga bila digabung dengan blok <style> sisa CSS
    # akan terbaca sebagai teks biasa dan tampil di halaman.
    st.markdown(
        """
        <link rel="preconnect" href="https://fonts.googleapis.com">
        <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
        <link href="https://fonts.googleapis.com/css2?family=Geist+Mono:wght@400;500;600&family=Geist:wght@400;500;600;700&display=swap" rel="stylesheet">
        """,
        unsafe_allow_html=True,
    )
    # Blok CSS harus dimulai tepat dengan <style> agar dikenali sebagai blok HTML utuh.
    st.markdown(
        """
        <style>
        /* Catatan: Streamlit TIDAK menyediakan variabel CSS warna tema (mis. --text-color).
           Warna latar/border tema diatur di .streamlit/config.toml. Di sini warna yang harus
           ikut terang/gelap memakai currentColor (= warna teks yang sedang berlaku). */
        /* 1. Ruang Kontainer Utama Rapat & Aman dari Header Atas Streamlit */
        .block-container {
            padding-top: 4rem !important;
            padding-bottom: 2rem !important;
            max-width: 1200px;
        }

        .stMainBlockContainer [data-testid="stVerticalBlock"] {
            gap: 0.85rem;
        }

        /* 2. Tipografi Global Editorial (Netral & Bersih) */
        html, body, .stApp, .stMarkdown, p, li, label, input, textarea, button {
            font-family: 'Geist', -apple-system, BlinkMacSystemFont, sans-serif !important;
        }

        h1, h2, h3 {
            font-family: 'Geist', sans-serif !important;
            color: currentColor !important;
            letter-spacing: -0.025em;
            font-weight: 700 !important;
        }

        h1 {
            font-size: 1.65rem !important;
            line-height: 1.2 !important;
            padding-top: 0.15rem !important;
            padding-bottom: 0.65rem !important;
        }

        h2 {
            font-size: 1.15rem !important;
            line-height: 1.3 !important;
            padding-top: 0.75rem !important;
            padding-bottom: 0.45rem !important;
        }

        h3 {
            font-size: 1.05rem !important;
            line-height: 1.35 !important;
            padding-top: 0.65rem !important;
            padding-bottom: 0.65rem !important;
        }

        .stMarkdown p, .stMarkdown li {
            font-size: 0.875rem !important;
            line-height: 1.5;
            color: color-mix(in srgb, currentColor 82%, transparent);
        }

        [data-testid="stWidgetLabel"] p {
            font-size: 0.82rem !important;
            font-weight: 500;
            margin-bottom: 0.1rem !important;
        }

        code, pre, [data-testid="stMetricValue"], [data-testid="stCaptionContainer"] {
            font-family: 'Geist Mono', monospace !important;
            letter-spacing: -0.02em;
        }

        /* 3. Sidebar Compact & Adaptif */
        [data-testid="stSidebar"] {
            border-right: 1px solid color-mix(in srgb, currentColor 14%, transparent);
        }

        [data-testid="stSidebarNavLink"] {
            padding-top: 0.3rem !important;
            padding-bottom: 0.3rem !important;
            font-size: 0.85rem !important;
        }

        /* 4. Kotak Input & Dropdown Ramping */
        div[data-baseweb="input"] > div,
        div[data-baseweb="select"] > div {
            border: 1px solid color-mix(in srgb, currentColor 18%, transparent) !important;
            border-radius: 6px !important;
            min-height: 36px !important;
            font-size: 0.85rem !important;
        }

        /* 5. Kotak Alert Lebih Tipis. Hanya kotak dalam (stAlertContainer) yang diberi border;
           bila pembungkus luarnya (stAlert) ikut diberi, garisnya tampak dobel. */
        [data-testid="stAlertContainer"] {
            border-radius: 6px !important;
            padding-top: 0.45rem !important;
            padding-bottom: 0.45rem !important;
            border: 1px solid color-mix(in srgb, currentColor 14%, transparent);
        }

        [data-testid="stAlert"] p,
        [data-testid="stAlert"] li {
            font-size: 0.85rem !important;
            line-height: 1.45;
        }

        /* 6. Expander Ramping */
        [data-testid="stExpander"] {
            /* Border luar memakai border bawaan expander (theme.borderColor) agar tidak dobel. */
            border-radius: 6px !important;
        }

        [data-testid="stExpander"] summary {
            padding: 0.45rem 0.75rem !important;
            font-size: 0.85rem !important;
        }

        /* 7. Garis Pemisah Tanpa Penumpukan Margin */
        /* Warna garis mengikuti border bawaan Streamlit (theme.borderColor di config.toml). */
        hr {
            margin: 0.1rem 0 !important;
        }

        /* 8. Tombol Primary & Unduh Tegas (Tanpa Glow Berlebihan) */
        button[kind="primary"],
        [data-testid="stBaseButton-primary"],
        [data-testid="stDownloadButton"] button {
            background-color: #0057FF !important;
            color: #FFFFFF !important;
            border: 1px solid #2563EB !important;
            border-radius: 6px !important;
            min-height: 36px !important;
            font-size: 0.85rem !important;
            font-weight: 600 !important;
            box-shadow: none !important;
            transition: background-color 0.15s ease, border-color 0.15s ease !important;
        }

        button[kind="primary"]:hover,
        [data-testid="stBaseButton-primary"]:hover,
        [data-testid="stDownloadButton"] button:hover {
            background-color: #0047D1 !important;
            border-color: #3B82F6 !important;
        }

        [data-testid="stDownloadButton"] button {
            width: 100% !important;
        }

        /* Label kecil uppercase Geist Mono di atas judul */
        .atlas-eyebrow {
            font-family: 'Geist Mono', monospace !important;
            font-size: 0.75rem;
            letter-spacing: 0.02em;
            text-transform: uppercase;
            color: color-mix(in srgb, currentColor 62%, transparent);
            margin-bottom: 0.2rem;
        }

        /* 9. Struktur Editorial Beranda (Garis Aksen Kiri + Pertahankan Glow Hijau Integritas) */
        /* A. Pedoman Penggunaan Akademis (Aksen Kiri Biru, Tanpa Glow) */
        .st-key-pedoman_neon [data-testid="stExpander"] {
            border-left: 3px solid #3B82F6 !important;
            box-shadow: none !important;
        }

        .st-key-pedoman_neon [data-testid="stExpander"] summary,
        .st-key-pedoman_neon [data-testid="stExpander"] summary p {
            color: currentColor !important;
            font-weight: 600 !important;
        }

        /* B. Prinsip Integritas & Transparansi Data (Aksen Kiri Hijau, Tanpa Glow) */
        .st-key-integritas_neon {
            border: 1px solid color-mix(in srgb, currentColor 14%, transparent) !important;
            border-left: 3px solid #22C55E !important;
            border-radius: 8px !important;
            padding: 1.1rem 1.25rem !important;
            box-shadow: none !important;
        }
        .st-key-integritas_neon h3 {
            /* Hijau dicampur warna teks agar tetap terbaca pada mode terang maupun gelap */
            color: color-mix(in srgb, #22C55E 72%, currentColor) !important;
        }

        /* C. Kotak Saran (Aksen Kiri Biru, Tanpa Glow) */
        .st-key-saran_neon {
            border: 1px solid color-mix(in srgb, currentColor 14%, transparent) !important;
            border-left: 3px solid #3B82F6 !important;
            border-radius: 8px !important;
            padding: 1.1rem 1.25rem !important;
            box-shadow: none !important;
        }

        /* 10. 8 Kartu Modul: Judul Netral + Satu Aksen Fungsional pada Tautan Buka Modul */
        /* Border kartu memakai border bawaan Streamlit (theme.borderColor di config.toml),
           sehingga ikut menyesuaikan mode gelap/terang. */
        [class*="st-key-card_"] {
            transition: border-color 0.15s ease !important;
        }

        [class*="st-key-card_"]:hover {
            border-color: color-mix(in srgb, #3B82F6 55%, transparent) !important;
        }

        [class*="st-key-card_"] [data-testid="stPageLink-NavLink"] p,
        [class*="st-key-card_"] [data-testid="stPageLink-NavLink"] span {
            /* Biru dicampur warna teks agar kontras pada mode terang maupun gelap */
            color: color-mix(in srgb, #38BDF8 70%, currentColor) !important;
            font-weight: 500 !important;
        }
        /* 11. Tombol Keranjang Data melayang di kanan atas (di bawah header Streamlit) */
        .st-key-keranjang_melayang {
            position: fixed !important;
            top: 4.25rem;
            right: 1.5rem;
            z-index: 999;
            width: auto !important;
            border-radius: 999px;
        }

        .st-key-keranjang_melayang [data-testid="stPageLink-NavLink"] {
            /* Latar tembus pandang + blur: ikut terang/gelap tanpa warna tetap */
            background-color: color-mix(in srgb, currentColor 10%, transparent) !important;
            backdrop-filter: blur(10px);
            -webkit-backdrop-filter: blur(10px);
            border: 1px solid color-mix(in srgb, #3B82F6 55%, transparent) !important;
            border-radius: 999px !important;
            padding: 0.3rem 0.9rem !important;
            box-shadow: 0 2px 10px rgba(0, 0, 0, 0.25);
        }

        .st-key-keranjang_melayang [data-testid="stPageLink-NavLink"]:hover {
            border-color: #3B82F6 !important;
        }

        </style>
        """,
        unsafe_allow_html=True,
    )

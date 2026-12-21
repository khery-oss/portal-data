import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st


# Palet garis grafik dipakai bersama oleh semua modul agar tampilannya seragam.
# Dua versi: warna terang untuk latar gelap, warna pekat untuk latar terang.
# Keduanya sudah diuji rasio kontrasnya minimal 3,0 terhadap latar masing-masing.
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


def _register_plotly_theme() -> None:
    """Mendaftarkan dua template Plotly (gelap dan terang) lalu memilih sesuai tema aktif."""
    def bangun(teks_sumbu, grid, hover_bg, hover_border, hover_teks, warna_garis):
        return go.layout.Template(
            layout=dict(
                font=dict(family="Geist, sans-serif", size=12, color=teks_sumbu),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                colorway=warna_garis,
                xaxis=dict(
                    showgrid=True, gridcolor=grid, zeroline=False, showline=False,
                    tickfont=dict(family="Geist Mono, monospace", size=11, color=teks_sumbu),
                ),
                yaxis=dict(
                    showgrid=True, gridcolor=grid, zeroline=False, showline=False,
                    tickfont=dict(family="Geist Mono, monospace", size=11, color=teks_sumbu),
                ),
                hoverlabel=dict(
                    bgcolor=hover_bg, bordercolor=hover_border,
                    font=dict(family="Geist Mono, monospace", size=12, color=hover_teks),
                ),
            )
        )

    # Teks sumbu dinaikkan kontrasnya: #94A3B8 (gelap) dan #475569 (terang).
    pio.templates["atlas_ledger_dark"] = bangun(
        "#94A3B8", "rgba(148, 163, 184, 0.12)", "#0F172A", "#334155", "#F8FAFC",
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
            color: var(--text-color) !important;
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
            color: color-mix(in srgb, var(--text-color) 82%, transparent);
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
            background-color: var(--secondary-background-color) !important;
            border-right: 1px solid color-mix(in srgb, var(--text-color) 14%, transparent);
        }

        [data-testid="stSidebarNavLink"] {
            padding-top: 0.3rem !important;
            padding-bottom: 0.3rem !important;
            font-size: 0.85rem !important;
        }

        /* 4. Kotak Input & Dropdown Ramping */
        div[data-baseweb="input"] > div,
        div[data-baseweb="select"] > div {
            background-color: var(--secondary-background-color) !important;
            border: 1px solid color-mix(in srgb, var(--text-color) 18%, transparent) !important;
            border-radius: 6px !important;
            min-height: 36px !important;
            font-size: 0.85rem !important;
        }

        /* 5. Kotak Alert Lebih Tipis */
        [data-testid="stAlert"],
        [data-testid="stAlertContainer"] {
            border-radius: 6px !important;
            padding-top: 0.45rem !important;
            padding-bottom: 0.45rem !important;
            border: 1px solid color-mix(in srgb, var(--text-color) 14%, transparent);
        }

        [data-testid="stAlert"] p,
        [data-testid="stAlert"] li {
            font-size: 0.85rem !important;
            line-height: 1.45;
        }

        /* 6. Expander Ramping */
        [data-testid="stExpander"] {
            background-color: var(--secondary-background-color) !important;
            border: 1px solid color-mix(in srgb, var(--text-color) 16%, transparent) !important;
            border-radius: 6px !important;
        }

        [data-testid="stExpander"] summary {
            padding: 0.45rem 0.75rem !important;
            font-size: 0.85rem !important;
        }

        /* 7. Garis Pemisah Tanpa Penumpukan Margin */
        hr {
            margin: 0.1rem 0 !important;
            border-color: color-mix(in srgb, var(--text-color) 12%, transparent) !important;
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
            color: color-mix(in srgb, var(--text-color) 62%, transparent);
            margin-bottom: 0.2rem;
        }

        /* 9. Struktur Editorial Beranda (Garis Aksen Kiri + Pertahankan Glow Hijau Integritas) */
        /* A. Pedoman Penggunaan Akademis (Aksen Kiri Biru, Tanpa Glow) */
        .st-key-pedoman_neon [data-testid="stExpander"] {
            border: 1px solid color-mix(in srgb, var(--text-color) 14%, transparent) !important;
            border-left: 3px solid #3B82F6 !important;
            box-shadow: none !important;
        }

        .st-key-pedoman_neon [data-testid="stExpander"] summary,
        .st-key-pedoman_neon [data-testid="stExpander"] summary p {
            color: var(--text-color) !important;
            font-weight: 600 !important;
        }

        /* B. Prinsip Integritas & Transparansi Data (Aksen Kiri Hijau, Tanpa Glow) */
        .st-key-integritas_neon {
            background-color: var(--secondary-background-color) !important;
            border: 1px solid color-mix(in srgb, var(--text-color) 14%, transparent) !important;
            border-left: 3px solid #22C55E !important;
            border-radius: 8px !important;
            padding: 1.1rem 1.25rem !important;
            box-shadow: none !important;
        }
        .st-key-integritas_neon h3 {
            /* Hijau dicampur warna teks agar tetap terbaca pada mode terang maupun gelap */
            color: color-mix(in srgb, #22C55E 72%, var(--text-color)) !important;
        }

        /* C. Kotak Saran (Aksen Kiri Biru, Tanpa Glow) */
        .st-key-saran_neon {
            background-color: var(--secondary-background-color) !important;
            border: 1px solid color-mix(in srgb, var(--text-color) 14%, transparent) !important;
            border-left: 3px solid #3B82F6 !important;
            border-radius: 8px !important;
            padding: 1.1rem 1.25rem !important;
            box-shadow: none !important;
        }

        /* 10. 8 Kartu Modul: Judul Netral + Satu Aksen Fungsional pada Tautan Buka Modul */
        [class*="st-key-card_"] {
            background-color: var(--secondary-background-color) !important;
            border: 1px solid color-mix(in srgb, var(--text-color) 12%, transparent) !important;
            transition: border-color 0.15s ease !important;
        }

        [class*="st-key-card_"]:hover {
            border-color: color-mix(in srgb, #3B82F6 55%, transparent) !important;
        }

        [class*="st-key-card_"] [data-testid="stPageLink-NavLink"] p,
        [class*="st-key-card_"] [data-testid="stPageLink-NavLink"] span {
            /* Biru dicampur warna teks agar kontras pada mode terang maupun gelap */
            color: color-mix(in srgb, #38BDF8 70%, var(--text-color)) !important;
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
            background-color: var(--secondary-background-color, #131B26);
        }

        .st-key-keranjang_melayang [data-testid="stPageLink-NavLink"] {
            background-color: var(--secondary-background-color, #131B26) !important;
            border: 1px solid color-mix(in srgb, #3B82F6 55%, transparent) !important;
            border-radius: 999px !important;
            padding: 0.3rem 0.9rem !important;
            box-shadow: 0 2px 10px rgba(0, 0, 0, 0.25);
        }

        .st-key-keranjang_melayang [data-testid="stPageLink-NavLink"]:hover {
            border-color: #3B82F6 !important;
        }

        /* 12. Tombol kembali ke atas di kanan bawah */
        .st-key-ke_atas {
            position: fixed !important;
            bottom: 4.5rem;
            right: 1.5rem;
            z-index: 999;
            width: auto !important;
        }

        .st-key-ke_atas a {
            display: flex !important;
            align-items: center;
            justify-content: center;
            width: 2.6rem;
            height: 2.6rem;
            border-radius: 999px !important;
            background-color: var(--secondary-background-color, #131B26) !important;
            border: 1px solid color-mix(in srgb, var(--text-color, #E2E8F0) 25%, transparent) !important;
            box-shadow: 0 2px 10px rgba(0, 0, 0, 0.25);
            color: var(--text-color, #E2E8F0) !important;
            text-decoration: none !important;
            font-size: 1.2rem;
            transition: border-color 0.15s ease;
        }

        .st-key-ke_atas a:hover {
            border-color: #3B82F6 !important;
        }

        /* Jangkar #atas dan wadah tombol melayang tidak memakan ruang di halaman */
        #atas {
            scroll-margin-top: 10rem;
        }

        .stMainBlockContainer [data-testid="stElementContainer"]:has(#atas) {
            height: 0;
            margin-bottom: -0.85rem;
        }

        @media (prefers-reduced-motion: no-preference) {
            html, [data-testid="stMain"] { scroll-behavior: smooth; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

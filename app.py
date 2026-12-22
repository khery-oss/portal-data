import re
import smtplib
import time
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
import streamlit as st
from api_helper import pemakaian_cadangan_terkini
from keranjang_helper import isi_keranjang
from style_helper import apply_custom_theme

# 1. Konfigurasi & tema dipanggil SEKALI saja di sini untuk semua halaman
st.set_page_config(
    page_title="IE IndoEcon Explorer",
    page_icon=":material/analytics:",
    layout="wide",
)
apply_custom_theme()

TARGET_EMAIL = "indoecon.project@gmail.com"
ZONA_WIB = ZoneInfo("Asia/Jakarta")
PAGES_DIR = Path(__file__).resolve().parent / "pages"


# Jeda minimal antarkiriman dalam satu sesi, untuk meredam spam/klik ganda.
JEDA_KIRIM_DETIK = 60
BATAS_PANJANG = {"nama": 200, "email": 254, "pesan": 5000}


def _formsubmit_id() -> str:
    """ID FormSubmit dari secrets (alias acak, agar email asli tidak terbaca di kode publik).

    Jika belum diatur, kembali ke alamat email biasa.
    """
    try:
        return st.secrets.get("FORMSUBMIT_ID", TARGET_EMAIL)
    except Exception:
        return TARGET_EMAIL


def _rahasia(kunci: str) -> str:
    """Nilai dari Streamlit Secrets, atau "" bila tidak ada (termasuk bila berkas secrets tidak ada)."""
    try:
        return str(st.secrets.get(kunci, "") or "").strip()
    except Exception:
        return ""


def _satu_baris(teks: str) -> str:
    """Buang baris baru agar isian pengunjung tidak bisa menyisipkan header email."""
    return " ".join(str(teks).split())


def _kirim_gmail(nama: str, email: str, kategori: str, pesan: str, sandi_aplikasi: str) -> tuple[bool, str]:
    """Kirim pesan sebagai email lewat Gmail milik pengembang (SMTP, App Password).

    Pengirim dan penerima adalah akun Gmail pengembang sendiri; email pengunjung dipasang sebagai
    Reply-To sehingga tombol "Balas" di Gmail langsung menuju pengunjung.
    """
    akun = _rahasia("GMAIL_ALAMAT") or TARGET_EMAIL
    surat = EmailMessage()
    surat["Subject"] = _satu_baris(f"[{kategori}] Pesan dari IE IndoEcon Explorer")
    surat["From"] = f"IE IndoEcon Explorer <{akun}>"
    surat["To"] = TARGET_EMAIL
    surat["Reply-To"] = _satu_baris(email)
    surat.set_content(
        f"Nama/Instansi : {_satu_baris(nama)}\n"
        f"Email         : {_satu_baris(email)}\n"
        f"Kategori      : {_satu_baris(kategori)}\n\n"
        f"{pesan}\n"
    )
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
            server.login(akun, sandi_aplikasi.replace(" ", ""))
            server.send_message(surat)
    except smtplib.SMTPAuthenticationError:
        return False, "login Gmail ditolak; periksa GMAIL_APP_PASSWORD [SMTPAuthenticationError]"
    except (smtplib.SMTPException, OSError) as e:
        # Nama jenis galat (mis. TimeoutError, SMTPRecipientsRefused) membantu melacak penyebabnya.
        return False, f"server email tidak dapat dihubungi [{type(e).__name__}]"
    return True, ""


def kirim_masukan(nama: str, email: str, kategori: str, pesan: str) -> tuple[bool, str]:
    """Kirim pesan pengunjung ke email pengembang.

    Bila GMAIL_APP_PASSWORD ada di Secrets, kirim langsung lewat Gmail (disarankan).
    Bila tidak, pakai FormSubmit seperti sebelumnya.
    """
    nama = nama.strip()[: BATAS_PANJANG["nama"]]
    email = email.strip()[: BATAS_PANJANG["email"]]
    pesan = pesan.strip()[: BATAS_PANJANG["pesan"]]
    sandi = _rahasia("GMAIL_APP_PASSWORD")
    if sandi:
        return _kirim_gmail(nama, email, kategori, pesan, sandi)
    return _kirim_formsubmit(nama, email, kategori, pesan)


def _kirim_formsubmit(nama: str, email: str, kategori: str, pesan: str) -> tuple[bool, str]:
    """Kirim pesan lewat endpoint AJAX FormSubmit dan periksa jawabannya.

    Endpoint AJAX menjawab JSON berisi status `success`, sehingga keberhasilan bisa dipastikan.
    Endpoint biasa selalu menjawab halaman HTML berstatus 200, termasuk saat formulir belum
    diaktivasi, sehingga pesan sukses bisa tampil walau email tidak pernah terkirim.
    """
    payload = {
        "name": nama,
        "email": email,
        "category": kategori,
        "message": pesan,
        "_subject": f"[{kategori}] Pesan dari IE IndoEcon Explorer",
        "_template": "table",
        "_captcha": "false",
    }
    try:
        res = requests.post(
            f"https://formsubmit.co/ajax/{_formsubmit_id()}",
            data=payload,
            headers={"Accept": "application/json"},
            timeout=30,
        )
    except requests.Timeout:
        return False, "server pengiriman tidak menjawab dalam 30 detik [Timeout]"
    except requests.RequestException as e:
        # Nama jenis galat (mis. ConnectionError, SSLError) membantu melacak penyebabnya.
        return False, f"server pengiriman tidak dapat dihubungi [{type(e).__name__}]"
    try:
        jawaban = res.json()
    except ValueError:
        return False, f"jawaban server tidak dikenali, status {res.status_code}"
    if str(jawaban.get("success")).lower() == "true":
        return True, ""
    return False, str(jawaban.get("message") or f"status {res.status_code}")


def is_valid_email(email: str) -> bool:
    pattern = r"^[\w\.-]+@[\w\.-]+\.\w+$"
    return re.match(pattern, email) is not None


def find_page(prefix: str) -> str:
    """Mencari berkas halaman berdasarkan awalan nomornya di folder pages/."""
    matches = sorted(PAGES_DIR.glob(f"{prefix}_*.py"))
    if not matches:
        st.error(
            f"Berkas halaman dengan awalan `{prefix}_` tidak ditemukan di folder `pages/`. "
            "Periksa kembali penamaan berkas modul."
        )
        st.stop()
    return f"pages/{matches[0].name}"


MODUL_INFO = [
    {
        "key": "wb",
        "judul": "1. World Bank (WDI)",
        "icon": ":material/public:",
        "cakupan": "Indikator makroekonomi jangka panjang, pertumbuhan PDB riil/nominal, neraca transaksi berjalan, perdagangan internasional, utang, serta infrastruktur digital (internet, seluler, dan broadband).",
        "penyedia": "World Development Indicators (WDI) API.",
    },
    {
        "key": "fred",
        "judul": "2. FRED (Federal Reserve Bank of St. Louis)",
        "icon": ":material/show_chart:",
        "cakupan": "Suku bunga global/AS, perbandingan kebijakan moneter, inflasi produsen, dan harga komoditas strategis global.",
        "penyedia": "Federal Reserve Economic Data REST API.",
    },
    {
        "key": "unsdg",
        "judul": "3. UN SDGs (United Nations)",
        "icon": ":material/eco:",
        "cakupan": "Indikator tujuan pembangunan berkelanjutan global, kemiskinan ekstrem, ketimpangan, kesetaraan gender, dan transisi energi bersih.",
        "penyedia": "United Nations Statistics Division (UNSD) SDG API.",
    },
    {
        "key": "bps",
        "judul": "4. BPS (Badan Pusat Statistik)",
        "icon": ":material/account_balance:",
        "cakupan": "Statistik resmi nasional Indonesia meliputi inflasi, kemiskinan, ketenagakerjaan, pertumbuhan ekonomi, dan indikator sektoral.",
        "penyedia": "Badan Pusat Statistik (BPS) Web API.",
    },
    {
        "key": "who",
        "judul": "5. WHO (World Health Organization)",
        "icon": ":material/local_hospital:",
        "cakupan": "Indikator kesehatan publik, angka harapan hidup, stunting & gizi balita, tenaga medis, jaminan kesehatan semesta (*UHC*), dan modal manusia.",
        "penyedia": "WHO Global Health Observatory (GHO) OData API.",
    },
    {
        "key": "vdem",
        "judul": "6. V-Dem (Varieties of Democracy)",
        "icon": ":material/how_to_vote:",
        "cakupan": "Kualitas demokrasi elektoral, liberal, partisipatif, deliberatif, egaliter, korupsi sektor publik, supremasi hukum, dan kebebasan sipil.",
        "penyedia": "V-Dem Institute Dataset (Terintegrasi sinkronisasi *Codebook* penjelas & rumus matematis turunan).",
    },
    {
        "key": "dse",
        "judul": "7. Digital Society & Economy",
        "icon": ":material/devices:",
        "cakupan": "Inklusi keuangan dan pembayaran digital (Global Findex), serta disinformasi, sensor internet, pemadaman jaringan, dan kebebasan digital (DSP). Indikator internet, seluler, dan broadband tersedia di modul World Bank.",
        "penyedia": "World Bank Global Findex & Digital Society Project (DSP).",
    },
    {
        "key": "comtrade",
        "judul": "8. UN Comtrade",
        "icon": ":material/directions_boat:",
        "cakupan": "Statistik perdagangan internasional barang meliputi nilai ekspor, impor, neraca dagang, dan mitra dagang Indonesia menurut kode HS.",
        "penyedia": "United Nations Comtrade API.",
    },
]


# 2. Seluruh konten halaman utama dibungkus di dalam fungsi beranda()
def beranda() -> None:
    with st.container(key="beranda_hero"):
        st.markdown(
            '<div class="atlas-eyebrow">INDONESIA MACRO &amp; INSTITUTIONAL DATA · OPEN ACCESS</div>',
            unsafe_allow_html=True,
        )
        st.title(":material/analytics: IE IndoEcon Explorer")
        st.markdown(
            "Portal observasi data makroekonomi, ketenagakerjaan, sosial-pendidikan, kesehatan publik, institusi politik, "
            "dan demokrasi Indonesia yang terintegrasi langsung dengan berbagai institusi resmi internasional dan nasional."
        )

    # =========================================================================
    # CATATAN AKADEMIS & PENGGUNAAN RISET (NEON BIRU)
    # =========================================================================
    with st.container(key="pedoman_neon"):
        with st.expander(":material/menu_book: Pedoman Penggunaan Akademis & Standar Sitasi", expanded=False):
            st.markdown(
                "Website ini dibuat untuk kebutuhan para **peneliti, akademisi, dosen, dan mahasiswa** "
                "dalam mengakses serta mengeksplorasi data resmi Indonesia secara cepat, transparan, dan terbuka.\n\n"
                "- **Rekomendasi Cross-check:** Pengguna sangat disarankan untuk tetap melakukan *cross-check* kembali "
                "ke website utama sumber data resmi seperti yang tercantum pada masing-masing modul.\n"
                "- **Standar Sitasi & Penulisan Sumber:** Dalam penulisan karya ilmiah, skripsi, tesis, jurnal, maupun laporan riset, "
                "penulisan sumber **tetap menggunakan sumber asli** tempat data diterbitkan "
                "(seperti *World Bank, FRED, UN SDGs, BPS, WHO, Comtrade, hingga V-Dem Institute*).\n"
                "- **Koreksi & Masukan:** Apabila terdapat kekeliruan, kesalahan data, atau *error* pada penarikan API/data, "
                "bisa langsung diberitahukan ke email tim pengembang melalui formulir kontak di bawah."
            )

    st.divider()

    with st.container(key="beranda_arsitektur"):
        st.subheader("Arsitektur Modul Data")
        st.markdown(
            "Pilih modul langsung dari kartu di bawah atau melalui menu di sidebar sebelah kiri:"
        )

    # Grid 2 kolom per baris (bingkai netral)
    for i in range(0, len(MODUL_INFO), 2):
        cols = st.columns(2)
        for col, modul in zip(cols, MODUL_INFO[i:i + 2]):
            with col:
                with st.container(key=f"card_{modul['key']}", border=True):
                    st.markdown(
                        f"### {modul['icon']} {modul['judul']}\n"
                        f"- **Cakupan:** {modul['cakupan']}\n"
                        f"- **Penyedia:** {modul['penyedia']}"
                    )
                    st.page_link(
                        PAGES[modul["key"]],
                        label="Buka Modul",
                        icon=":material/arrow_forward:",
                    )

    st.divider()

    # =========================================================================
    # PRINSIP INTEGRITAS (NEON HIJAU)
    # =========================================================================
    with st.container(key="integritas_neon"):
        st.subheader(":material/verified_user: Prinsip Integritas & Transparansi Data")
        st.markdown(
            "- **Live API & Curated Local Database:** Sebagian besar modul memanfaatkan penarikan *real-time* via API resmi, "
            "sementara modul spesifik berukuran masif (seperti V-Dem dan DSP) menggunakan arsip data terkurasi resmi yang dioptimalkan "
            "secara lokal untuk menjamin kecepatan akses web publik.\n"
            "- **Bebas Manipulasi:** Tidak ada data buatan atau tiruan (*zero hardcoding*). Seluruh angka bersumber mutlak dari publikasi lembaga aslinya, "
            "tanpa pembulatan, perata-rataan, maupun pembatasan tahun.\n"
            "- **Ekspor Terbuka:** Seluruh data yang ditampilkan dapat diunduh seketika dalam format CSV dan Excel (`.xlsx`) "
            "untuk diolah kembali di Stata, R, Python, maupun SPSS.\n"
            "- **Pengembangan Berkelanjutan:** Platform ini terus berada dalam masa pengembangan aktif guna meningkatkan kemudahan "
            "pencarian variabel, memperkaya fitur eksplorasi, serta menyederhanakan pemanfaatan dataset bagi seluruh kalangan akademisi."
        )

    st.divider()

    # =========================================================================
    # KOTAK SARAN, LAPORAN EROR & PERMINTAAN DATA BARU (NEON BIRU)
    # =========================================================================
    with st.container(key="saran_neon"):
        st.subheader(":material/mail: Kotak Saran, Laporan Kendala & Permintaan Data")
        st.markdown(
            "Menemukan kekeliruan data, *error* pada sistem, atau membutuhkan seri indikator baru untuk riset Anda? "
            "Kirimkan masukan langsung ke email pengembang melalui formulir di bawah ini."
        )

        with st.form("feedback_form", clear_on_submit=True, border=False):
            col_f1, col_f2 = st.columns(2)
            with col_f1:
                nama_pengirim = st.text_input(
                    "Nama Lengkap / Instansi Akademik*",
                    placeholder="Contoh: Budi Santoso, M.E. (Universitas Indonesia)",
                )
            with col_f2:
                email_pengirim = st.text_input(
                    "Alamat Email Pengirim*",
                    placeholder="nama@domain.com",
                )

            tipe_pesan = st.selectbox(
                "Kategori Pesan:",
                [
                    "Laporan Kesalahan Data / Sistem Error",
                    "Permintaan Indikator / Dataset Tambahan",
                    "Kritik, Saran & Masukan Metodologi",
                    "Lainnya",
                ],
            )

            isi_pesan = st.text_area(
                "Detail Laporan / Pesan*",
                placeholder="Jelaskan secara spesifik indikator mana yang mengalami kendala, atau sebutkan dataset yang ingin ditambahkan beserta sumber resminya...",
                height=130,
            )

            submitted = st.form_submit_button("Kirim Pesan ke Pengembang", type="primary")

            if submitted:
                if not nama_pengirim.strip() or not email_pengirim.strip() or not isi_pesan.strip():
                    st.error("Mohon lengkapi Nama, Email, dan Detail Pesan sebelum mengirim.")
                elif not is_valid_email(email_pengirim):
                    st.error("Format alamat email tidak valid (pastikan format seperti nama@domain.com).")
                else:
                    sisa_jeda = JEDA_KIRIM_DETIK - (time.time() - st.session_state.get("waktu_kirim_terakhir", 0))
                    if sisa_jeda > 0:
                        st.warning(f"Pesan baru saja terkirim. Tunggu {int(sisa_jeda) + 1} detik sebelum mengirim lagi.")
                    else:
                        with st.spinner("Mengirimkan pesan ke email pengembang..."):
                            berhasil, info = kirim_masukan(nama_pengirim, email_pengirim, tipe_pesan, isi_pesan)
                        if berhasil:
                            st.session_state["waktu_kirim_terakhir"] = time.time()
                            st.success("Terima kasih! Laporan/masukan Anda telah berhasil dikirimkan ke email pengembang.")
                        else:
                            st.warning(
                                f"Pesan belum terkirim ({info}). "
                                f"Silakan kirimkan laporan Anda secara langsung melalui email: `{TARGET_EMAIL}`"
                            )

    # =========================================================================
    # FOOTER PROFESIONAL (METADATA & COPYRIGHT)
    # =========================================================================
    st.markdown("---")
    col_foot1, col_foot2, col_foot3 = st.columns(3)
    with col_foot1:
        st.markdown("**IE IndoEcon Explorer**")
        st.markdown("Platform Riset & Observasi Data Publik")
    with col_foot2:
        st.markdown("**Pengembang & Periset**")
        st.markdown("**K. N. Phane**")
    with col_foot3:
        st.markdown("**Arsip Akademik**")
        st.markdown("© 2025–2026 • Pengembangan Aktif")


# 3. Daftarkan seluruh halaman sekali saja agar dipakai bersama oleh sidebar & kartu Beranda
PAGES = {
    "wb": st.Page(find_page("1"), title="World Bank", icon=":material/public:"),
    "fred": st.Page(find_page("2"), title="FRED", icon=":material/show_chart:"),
    "unsdg": st.Page(find_page("4"), title="UN SDG", icon=":material/eco:"),
    "bps": st.Page(find_page("5"), title="BPS", icon=":material/account_balance:"),
    "who": st.Page(find_page("6"), title="WHO", icon=":material/local_hospital:"),
    "vdem": st.Page(find_page("7"), title="V-Dem", icon=":material/how_to_vote:"),
    "dse": st.Page(find_page("8"), title="Digital Society & Economy", icon=":material/devices:"),
    "comtrade": st.Page(find_page("9"), title="Comtrade", icon=":material/directions_boat:"),
}

HAL_BERANDA = st.Page(beranda, title="Beranda", icon=":material/home:", default=True)
HAL_KERANJANG = st.Page(find_page("10"), title="Keranjang Data", icon=":material/shopping_basket:")

# Menu bawaan disembunyikan; sidebar dibangun sendiri di bawah agar sumber data bisa ditaruh
# dalam satu menu lipat dan Keranjang Data tidak bercampur dengan daftar sumber data.
pg = st.navigation([HAL_BERANDA, *PAGES.values(), HAL_KERANJANG], position="hidden")

with st.sidebar:
    st.page_link(HAL_BERANDA)
    # Semua sumber data dalam satu menu lipat; otomatis terbuka saat sedang di salah satu modul.
    with st.expander("Sumber Data", expanded=any(h.title == pg.title for h in PAGES.values())):
        for halaman in PAGES.values():
            st.page_link(halaman)

# Tombol keranjang melayang di kanan atas, tampil di semua halaman kecuali halaman keranjang itu sendiri.
if pg.title != HAL_KERANJANG.title:
    with st.container(key="keranjang_melayang"):
        st.page_link(
            HAL_KERANJANG,
            label=f"Keranjang ({len(isi_keranjang())})",
            icon=":material/shopping_basket:",
            help="Buka Keranjang Data",
        )

# Pemberitahuan salinan cadangan diisi SETELAH halaman berjalan (saat itulah data diambil),
# tetapi tempatnya disiapkan di atas isi halaman. try/finally agar tetap tampil walau halaman
# berhenti lebih awal dengan st.stop().
slot_cadangan = st.empty()
try:
    pg.run()
finally:
    cadangan = pemakaian_cadangan_terkini()
    if cadangan:
        rincian = "; ".join(
            f"**{nama}** (salinan per {waktu.astimezone(ZONA_WIB):%d-%m-%Y %H:%M} WIB)"
            for nama, waktu in sorted(cadangan.items())
        )
        slot_cadangan.warning(
            "Sebagian server sumber sedang tidak merespons, sehingga sebagian data ditampilkan "
            f"dari salinan tersimpan terakhir: {rincian}. Data terbaru mungkin belum tercakup.",
            icon=":material/cloud_off:",
        )

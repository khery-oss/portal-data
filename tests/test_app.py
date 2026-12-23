"""Tes otomatis tanpa internet: Beranda, navigasi, keranjang, formulir kontak, dan grafik.

Jalankan dari folder utama repo:  python -m pytest -q
"""
from pathlib import Path
from unittest import mock

import plotly.graph_objects as go
import pytest
import requests
from streamlit.testing.v1 import AppTest

import style_helper

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app.py")


def label_tautan(at: AppTest) -> list:
    """Semua label st.page_link yang tergambar (sidebar maupun halaman)."""
    hasil = []

    def jelajah(node):
        if getattr(node, "type", "") == "page_link":
            hasil.append(node.proto.label)
        anak = getattr(node, "children", None)
        if isinstance(anak, dict):
            for c in anak.values():
                jelajah(c)

    jelajah(at._tree)
    return hasil


def jalankan(**state) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    for k, v in state.items():
        at.session_state[k] = v
    return at.run()


def test_beranda_tampil_tanpa_error():
    at = jalankan()
    assert not at.exception
    label = label_tautan(at)
    for modul in ["World Bank", "FRED", "UN SDG", "BPS", "WHO", "V-Dem", "Digital Society & Economy", "Comtrade"]:
        assert modul in label
    assert "Keranjang (0)" in label
    assert not any("Tes" in x for x in label), "Halaman tes tidak boleh muncul di menu"


def test_angka_keranjang_mengikuti_isi():
    at = jalankan(keranjang_data={"a": {}, "b": {}})
    assert "Keranjang (2)" in label_tautan(at)


def test_halaman_keranjang_kosong():
    at = jalankan()
    at.switch_page("pages/10_Keranjang_Data.py").run()
    assert not at.exception
    assert any("kosong" in i.value for i in at.info)


def test_halaman_vdem_data_lokal():
    at = jalankan()
    at.switch_page("pages/7_🗳️_V-Dem.py").run(timeout=120)
    assert not at.exception


class _Jawaban:
    def __init__(self, isi):
        self._isi = isi
        self.status_code = 200

    def json(self):
        return self._isi


def _isi_dan_kirim(at: AppTest) -> AppTest:
    at.text_input[0].input("Budi")
    at.text_input[1].input("budi@ui.ac.id")
    at.text_area[0].input("Data inflasi tidak muncul.")
    at.get("form_submit_button")[0].click()
    return at.run()


@pytest.mark.parametrize(
    "isi, harus_sukses",
    [({"success": "true"}, True), ({"success": "false", "message": "This form needs Activation"}, False)],
)
def test_formulir_kontak_hanya_sukses_bila_server_konfirmasi(isi, harus_sukses):
    with mock.patch("requests.post", return_value=_Jawaban(isi)) as kirim:
        at = _isi_dan_kirim(jalankan())
    assert kirim.call_count == 1
    assert "formsubmit.co/ajax/" in kirim.call_args.args[0]
    assert bool(at.success) is harus_sukses
    if not harus_sukses:
        assert any("Activation" in w.value for w in at.warning)


def test_formulir_kontak_menolak_email_tidak_valid():
    with mock.patch("requests.post") as kirim:
        at = jalankan()
        at.text_input[0].input("Budi")
        at.text_input[1].input("bukan-email")
        at.text_area[0].input("Pesan")
        at.get("form_submit_button")[0].click()
        at.run()
    assert kirim.call_count == 0
    assert at.error


def _sumbu(x, linear=True):
    fig = go.Figure(go.Scatter(x=x, y=[1] * len(x)))
    if linear:
        fig.update_layout(xaxis=dict(tickmode="linear"))
    with mock.patch.object(style_helper.st, "plotly_chart") as tampil:
        style_helper.tampilkan_grafik(fig)
    assert tampil.call_args.kwargs.get("theme") is None, "Grafik harus memakai template tema situs"
    assert "use_container_width" not in tampil.call_args.kwargs, "Opsi usang; pakai width"
    return fig.layout.xaxis.tickmode, fig.layout.xaxis.tickformat


def _gambar(fig):
    with mock.patch.object(style_helper.st, "plotly_chart") as tampil:
        style_helper.tampilkan_grafik(fig)
    return tampil.call_args.kwargs


def test_grafik_tidak_menyerap_gestur_jari():
    fig = go.Figure(go.Scatter(x=[2020, 2021], y=[1, 2]))
    fig.update_layout(hovermode="x unified")
    kwargs = _gambar(fig)
    assert fig.layout.dragmode is False
    assert fig.layout.hovermode == "x unified", "Hover untuk membaca angka harus tetap aktif"
    assert kwargs.get("config") is style_helper.CHART_CONFIG


def test_konfigurasi_grafik_mematikan_zoom_dan_bilah_alat():
    assert style_helper.CHART_CONFIG == {"displayModeBar": False, "scrollZoom": False, "doubleClick": False}


@pytest.mark.parametrize(
    "x, ada",
    [
        (list(range(1789, 2026)), True),                      # deret tahun panjang (V-Dem)
        (list(range(2015, 2025)), False),                     # deret pendek: tidak perlu penggeser
        ([f"{t}-01-01" for t in range(1960, 2021)], True),    # tanggal (FRED)
        (["Jawa", "Bali", "Papua"], False),                   # kategori teks
        (["2024-Q1", "2024-Q2"], False),
    ],
)
def test_penggeser_periode_hanya_untuk_deret_panjang(x, ada):
    fig = go.Figure(go.Scatter(x=x, y=[1] * len(x)))
    _gambar(fig)
    assert bool(fig.layout.xaxis.rangeslider.visible) is ada
    assert list(fig.data[0].x) == list(x), "Data tidak boleh dipotong atau diubah"


def test_sumbu_tahun_pendek_tetap_per_tahun():
    assert _sumbu(list(range(2015, 2025))) == ("linear", None)


def test_sumbu_tahun_panjang_label_otomatis():
    assert _sumbu(list(range(1789, 2026))) == ("auto", "d")


def test_sumbu_teks_tidak_diubah():
    assert _sumbu(["2024-Q1", "2024-Q2"]) == ("linear", None)


def test_css_tidak_memakai_variabel_tema_yang_tidak_ada():
    # Streamlit tidak mendefinisikan --text-color dkk.; aturan yang memakainya diam-diam tidak berlaku.
    teks = (ROOT / "style_helper.py").read_text(encoding="utf-8")
    assert "var(--" not in teks


def test_tidak_memakai_opsi_usang_use_container_width():
    # Streamlit menandai use_container_width sebagai usang dan akan menghapusnya; pakai width="stretch".
    berkas = [ROOT / "app.py", ROOT / "style_helper.py", *sorted((ROOT / "pages").glob("*.py"))]
    pemakai = [b.name for b in berkas if "use_container_width" in b.read_text(encoding="utf-8")]
    assert not pemakai, pemakai


@pytest.mark.parametrize(
    "galat, kata",
    [
        (requests.Timeout(), "[Timeout]"),
        (requests.ConnectionError(), "[ConnectionError]"),
        (requests.exceptions.SSLError(), "[SSLError]"),
    ],
)
def test_formulir_kontak_menyebut_jenis_galat_jaringan(galat, kata):
    with mock.patch("requests.post", side_effect=galat):
        at = _isi_dan_kirim(jalankan())
    assert not at.success
    assert any(kata in w.value for w in at.warning), [w.value for w in at.warning]


class _SmtpPalsu:
    """Pengganti smtplib.SMTP_SSL yang mencatat email tanpa mengirimnya."""

    terkirim = []
    galat_login = None

    def __init__(self, host, port, timeout=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, akun, sandi):
        if _SmtpPalsu.galat_login:
            raise _SmtpPalsu.galat_login
        self.akun, self.sandi = akun, sandi

    def send_message(self, surat):
        _SmtpPalsu.terkirim.append((self.host, self.port, self.akun, self.sandi, surat))


def _jalankan_dengan_gmail():
    at = AppTest.from_file(APP, default_timeout=60)
    at.secrets["GMAIL_APP_PASSWORD"] = "abcd efgh ijkl mnop"
    return at.run()


def test_formulir_kontak_lewat_gmail_bila_sandi_aplikasi_ada():
    _SmtpPalsu.terkirim, _SmtpPalsu.galat_login = [], None
    with mock.patch("smtplib.SMTP_SSL", _SmtpPalsu), mock.patch("requests.post") as formsubmit:
        at = _isi_dan_kirim(_jalankan_dengan_gmail())
    assert formsubmit.call_count == 0, "FormSubmit tidak boleh dipakai bila Gmail diatur"
    assert at.success and len(_SmtpPalsu.terkirim) == 1
    host, port, akun, sandi, surat = _SmtpPalsu.terkirim[0]
    assert (host, port) == ("smtp.gmail.com", 465)
    assert sandi == "abcdefghijklmnop", "spasi pada App Password harus dibuang"
    assert surat["Reply-To"] == "budi@ui.ac.id"
    assert "Data inflasi tidak muncul." in surat.get_content()


def test_formulir_kontak_gmail_login_ditolak():
    import smtplib

    _SmtpPalsu.terkirim = []
    _SmtpPalsu.galat_login = smtplib.SMTPAuthenticationError(535, b"ditolak")
    try:
        with mock.patch("smtplib.SMTP_SSL", _SmtpPalsu):
            at = _isi_dan_kirim(_jalankan_dengan_gmail())
    finally:
        _SmtpPalsu.galat_login = None
    assert not at.success
    assert any("SMTPAuthenticationError" in w.value for w in at.warning)


def test_formulir_kontak_gmail_tidak_bisa_disisipi_header():
    _SmtpPalsu.terkirim, _SmtpPalsu.galat_login = [], None
    with mock.patch("smtplib.SMTP_SSL", _SmtpPalsu):
        at = _jalankan_dengan_gmail()
        at.text_input[0].input("Budi\nBcc: korban@contoh.com")
        at.text_input[1].input("budi@ui.ac.id")
        at.text_area[0].input("Pesan")
        at.get("form_submit_button")[0].click()
        at.run()
    surat = _SmtpPalsu.terkirim[0][4]
    assert surat["Bcc"] is None


def test_alert_tidak_bergaris_dobel():
    """Border alert hanya untuk kotak dalam; pembungkus luar (stAlert) ikut diberi = garis dobel."""
    css = (ROOT / "style_helper.py").read_text(encoding="utf-8")
    assert '[data-testid="stAlert"],' not in css


def test_grafik_selalu_memakai_template_situs_walau_default_diganti():
    """Streamlit mengganti pio.templates.default menjadi "streamlit"; grafik tetap harus bertema situs."""
    import plotly.io as pio

    style_helper._register_plotly_theme()
    lama = pio.templates.default
    pio.templates.default = "streamlit" if "streamlit" in pio.templates else "plotly"
    try:
        fig = go.Figure(go.Scatter(x=[2020, 2021], y=[1, 2]))
        _gambar(fig)
    finally:
        pio.templates.default = lama
    assert fig.layout.template.layout.paper_bgcolor == "rgba(0,0,0,0)"
    assert list(fig.layout.template.layout.colorway)[0] == style_helper.palet()[0]

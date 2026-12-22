"""Tes lapisan API bersama (api_helper) dan modul API saat server gagal. Tanpa internet."""
from pathlib import Path
from unittest import mock

import pytest
import requests
from streamlit.testing.v1 import AppTest

import api_helper

ROOT = Path(__file__).resolve().parents[1]


class _R:
    def __init__(self, status, teks="", isi=None):
        self.status_code = status
        self.text = teks
        self._isi = isi

    def json(self):
        if self._isi is None:
            raise ValueError("bukan JSON")
        return self._isi


def _panggil(jawaban, **kw):
    """Jalankan get_dengan_retry dengan urutan jawaban palsu; kembalikan (hasil/galat, jumlah GET, daftar jeda)."""
    with mock.patch.object(api_helper.requests, "get", side_effect=jawaban) as get, \
            mock.patch.object(api_helper.time, "sleep") as tidur:
        try:
            hasil = api_helper.get_dengan_retry("https://contoh.org/api?api_key=RAHASIA", nama_sumber="Contoh", **kw)
        except RuntimeError as e:
            hasil = e
    return hasil, get.call_count, [c.args[0] for c in tidur.call_args_list]


def test_sukses_langsung():
    hasil, n, jeda = _panggil([_R(200)])
    assert hasil.status_code == 200 and n == 1 and jeda == []


def test_5xx_diulang_lalu_sukses():
    hasil, n, jeda = _panggil([_R(503), _R(200)])
    assert hasil.status_code == 200 and n == 2 and jeda == [2.0]


def test_status_lain_tidak_diulang():
    hasil, n, _ = _panggil([_R(404)])
    assert hasil.status_code == 404 and n == 1


def test_galat_jaringan_habis_percobaan_tanpa_membocorkan_url():
    hasil, n, jeda = _panggil([requests.ConnectionError("gagal ke https://contoh.org/api?api_key=RAHASIA")] * 3)
    assert isinstance(hasil, RuntimeError) and n == 3 and jeda == [2.0, 4.0]
    assert "[Jaringan]" in str(hasil) and "Contoh" in str(hasil)
    assert "RAHASIA" not in str(hasil) and hasil.__cause__ is None


def test_429_tanpa_aturan_khusus_ikut_batas_percobaan():
    hasil, n, _ = _panggil([_R(429)] * 3)
    assert isinstance(hasil, RuntimeError) and n == 3 and "[HTTP 429]" in str(hasil)


def test_429_menunggu_sesuai_server():
    hasil, n, jeda = _panggil([_R(429), _R(200)], tunggu_429=lambda r: 7.0, maks_429=3)
    assert hasil.status_code == 200 and n == 2 and jeda == [7.0]


def test_429_khusus_dihitung_terpisah_dari_galat_jaringan():
    urutan = [requests.Timeout(), _R(429), requests.Timeout(), _R(429), _R(200)]
    hasil, n, _ = _panggil(urutan, tunggu_429=lambda r: 1.0, maks_429=3, maks_percobaan=3)
    assert hasil.status_code == 200 and n == 5


MODUL_API = [
    "pages/1_🌐_World_Bank.py",
    "pages/2_📈_FRED.py",
    "pages/4_🇺🇳_UN_SDG.py",
    "pages/5_🏛️_BPS.py",
    "pages/6_🏥_WHO.py",
    "pages/8_💻_Digital_Society_and_Economy.py",
    "pages/9_🚢_Comtrade.py",
]


@pytest.mark.parametrize("halaman", MODUL_API)
def test_modul_api_tidak_crash_saat_server_mati(halaman):
    """Saat semua permintaan gagal, halaman menampilkan pesan, bukan exception."""
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.secrets["FRED_API_KEY"] = "kunci-palsu"
    at.secrets["BPS_API_KEY"] = "kunci-palsu"
    # Jeda dinolkan lewat jeda_bertahap, bukan time.sleep: time.sleep dipakai bersama oleh
    # AppTest untuk menunggu skrip, dan menggantinya membuat tes macet.
    with mock.patch.object(api_helper.requests, "get", side_effect=requests.ConnectionError("mati")), \
            mock.patch.object(api_helper, "jeda_bertahap", return_value=0):
        at.run()
        at.switch_page(halaman).run(timeout=60)
    assert not at.exception, [e.message for e in at.exception]
    pesan = " ".join(str(x.value) for x in [*at.error, *at.warning, *at.info])
    assert "[Jaringan]" in pesan or "tidak merespons" in pesan, pesan[:300]
    assert "kunci-palsu" not in pesan


# ---------------------------------------------------------------- salinan cadangan

class _RIsi(_R):
    def __init__(self, status, isi_bytes):
        super().__init__(status, isi_bytes.decode())
        self.content = isi_bytes
        self.encoding = "utf-8"


def _get(jawaban, params=None):
    with mock.patch.object(api_helper.requests, "get", side_effect=jawaban), \
            mock.patch.object(api_helper.time, "sleep"):
        try:
            return api_helper.get_dengan_retry("https://contoh.org/data", nama_sumber="Contoh", params=params)
        except RuntimeError as e:
            return e


def test_salinan_dipakai_saat_server_mati():
    _get([_RIsi(200, b'{"nilai": 42}')], params={"api_key": "RAHASIA-1", "seri": "GDP"})
    hasil = _get([requests.ConnectionError()] * 3, params={"api_key": "RAHASIA-2", "seri": "GDP"})
    assert not isinstance(hasil, Exception)
    assert hasil.status_code == 200 and hasil.json() == {"nilai": 42}
    assert "Contoh" in api_helper.pemakaian_cadangan_terkini()


def test_salinan_tidak_memuat_kunci_api():
    _get([_RIsi(200, b"{}")], params={"api_key": "RAHASIA-1", "key": "RAHASIA-3", "seri": "GDP"})
    for f in api_helper.FOLDER_CADANGAN.iterdir():
        assert "RAHASIA" not in f.name and b"RAHASIA" not in f.read_bytes()


def test_salinan_hanya_untuk_permintaan_yang_sama():
    _get([_RIsi(200, b"{}")], params={"seri": "GDP"})
    hasil = _get([requests.ConnectionError()] * 3, params={"seri": "INFLASI"})
    assert isinstance(hasil, RuntimeError) and api_helper.pemakaian_cadangan_terkini() == {}


def test_jawaban_gagal_tidak_disimpan():
    _get([_RIsi(404, b"tidak ada")])
    assert isinstance(_get([requests.ConnectionError()] * 3), RuntimeError)


def test_pemberitahuan_salinan_tampil_di_halaman():
    import time as _t

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    api_helper.PEMAKAIAN_CADANGAN["World Bank"] = (_t.time(), _t.time() - 3600)
    at.run()
    assert any("World Bank" in w.value and "salinan" in w.value for w in at.warning)


def test_tanpa_salinan_tidak_ada_pemberitahuan():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    assert not any("salinan" in w.value for w in at.warning)

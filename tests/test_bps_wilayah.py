"""Tes pilihan wilayah BPS (nasional, provinsi, kabupaten/kota) dengan server BPS palsu. Tanpa internet."""
from pathlib import Path
from unittest import mock

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import api_helper

ROOT = Path(__file__).resolve().parents[1]
HALAMAN = "pages/5_🏛️_BPS.py"

PROV = [
    {"domain_id": "3300", "domain_name": "Jawa Tengah", "domain_url": "https://jateng.bps.go.id"},
    {"domain_id": "3500", "domain_name": "Jawa Timur", "domain_url": "https://jatim.bps.go.id"},
]
KAB = [
    {"domain_id": "3322", "domain_name": "Semarang", "domain_url": "https://semarangkab.bps.go.id"},
    {"domain_id": "3374", "domain_name": "Semarang", "domain_url": "https://semarangkota.bps.go.id"},
    {"domain_id": "3578", "domain_name": "Surabaya", "domain_url": "https://surabayakota.bps.go.id"},
]


@pytest.fixture(autouse=True)
def _cache_kosong():
    """Cache st.cache_data hidup sepanjang proses; tiap tes mulai dari cache kosong."""
    st.cache_data.clear()
    yield
    st.cache_data.clear()


def _daftar(baris):
    return {"status": "OK", "data-availability": "available",
            "data": [{"page": 1, "pages": 1, "total": len(baris)}, baris]}


class _R:
    status_code = 200
    text = ""
    content = b""
    encoding = "utf-8"

    def __init__(self, isi):
        self._isi = isi

    def json(self):
        return self._isi


def _server(prov=PROV, kab=KAB):
    """Jawaban palsu menurut ujung dan parameter. Mencatat setiap panggilan (tanpa kunci)."""
    catatan = []

    def get(url, params=None, **kw):
        p = {k: v for k, v in (params or {}).items() if k != "key"}
        catatan.append((url.rsplit("/", 1)[-1], p))
        if url.endswith("/domain"):
            return _R(_daftar(prov if p["type"] == "prov" else kab))
        d = p.get("domain")
        if p["model"] == "subject":
            return _R(_daftar([{"sub_id": 6, "title": f"Tenaga Kerja {d}", "subcat": "Sosial"}]))
        if p["model"] == "var":
            return _R(_daftar([{"var_id": 275, "title": f"Penduduk Bekerja {d}", "sub_id": 6,
                                "sub_name": "Tenaga Kerja", "notes": "", "unit": "Jiwa"}]))
        if p["model"] == "th":
            return _R(_daftar([{"th_id": 122, "th": "2022"}, {"th_id": 123, "th": "2023"}]))
        # model=data: nilai dikirim apa adanya, termasuk desimal panjang
        return _R({
            "status": "OK", "data-availability": "available", "last_update": "2024-01-02",
            "var": [{"val": 275, "label": "Penduduk Bekerja", "unit": "Jiwa", "note": ""}],
            "labelvervar": "Lapangan Pekerjaan",
            "vervar": [{"val": 1, "label": "Pertanian"}],
            "turvar": [{"val": 0, "label": "Tidak ada"}],
            "tahun": [{"val": 122, "label": "2022"}, {"val": 123, "label": "2023"}],
            "turtahun": [{"val": 0, "label": "Tahun"}],
            "datacontent": {"127501220": 14517.123456789, "127501230": 15000},
        })

    return get, catatan


# time.sleep tidak diganti: AppTest memakainya untuk menunggu skrip (lihat test_api_helper).
def _buka(get):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.secrets["BPS_API_KEY"] = "kunci-palsu"
    with mock.patch.object(api_helper.requests, "get", side_effect=get):
        at.run()
        at.switch_page(HALAMAN).run()
    return at


def _jalankan(at, get, aksi):
    with mock.patch.object(api_helper.requests, "get", side_effect=get):
        aksi(at)
        at.run()
    return at


def test_bawaan_nasional_tanpa_memanggil_daftar_wilayah():
    get, catatan = _server()
    at = _buka(get)
    assert not at.exception, [e.message for e in at.exception]
    assert at.radio(key="bps_tingkat").value == "Nasional"
    assert ("domain", {"type": "prov", "page": 1}) not in catatan
    assert [p["domain"] for u, p in catatan if p.get("model") == "subject"] == ["0000"]


def test_kabupaten_kota_hanya_anggota_provinsi_dan_domainnya_dipakai():
    get, catatan = _server()
    at = _buka(get)
    _jalankan(at, get, lambda a: a.radio(key="bps_tingkat").set_value("Kabupaten/Kota"))
    assert not at.exception, [e.message for e in at.exception]
    kab = at.selectbox(key="bps_kab")
    # Nama kembar dari API tetap terbedakan oleh kode dan alamat situs; Surabaya (Jatim) tidak ikut.
    assert kab.options == ["Kabupaten Semarang (3322 · semarangkab.bps.go.id)",
                           "Kota Semarang (3374 · semarangkota.bps.go.id)"]
    _jalankan(at, get, lambda a: a.selectbox(key="bps_kab").set_value(KAB_ITEM("3374")))
    assert catatan[-1] == ("list", {"model": "subject", "domain": "3374", "page": 1})


def KAB_ITEM(kode):
    w = next(k for k in KAB if k["domain_id"] == kode)
    return {"kode": w["domain_id"], "nama": w["domain_name"], "url": w["domain_url"]}


def test_tarik_data_kab_kota_memakai_domain_dan_situs_daerah_tanpa_ubah_nilai():
    get, catatan = _server()
    at = _buka(get)
    _jalankan(at, get, lambda a: a.radio(key="bps_tingkat").set_value("Kabupaten/Kota"))
    _jalankan(at, get, lambda a: a.selectbox(key="bps_kab").set_value(KAB_ITEM("3374")))
    _jalankan(at, get, lambda a: a.text_input[0].input("penduduk"))
    _jalankan(at, get, lambda a: a.button[0].click())
    assert not at.exception, [e.message for e in at.exception]
    panggilan_data = [p for u, p in catatan if p.get("model") in ("var", "th", "data")]
    assert panggilan_data and all(p["domain"] == "3374" for p in panggilan_data)
    hasil = at.session_state["bps_hasil"]
    assert hasil["domain"] == "3374" and hasil["situs"] == "https://semarangkota.bps.go.id"
    assert sorted(r["nilai"] for r in hasil["rows"]) == [14517.123456789, 15000]
    teks = " ".join(m.value for m in at.markdown)
    assert "https://semarangkota.bps.go.id/id/statistics-table/2/" in teks
    assert "www.bps.go.id/id/statistics-table" not in teks


def test_kode_wilayah_tidak_wajar_ditolak():
    get, _ = _server(prov=[{"domain_id": "33", "domain_name": "Rusak", "domain_url": ""}])
    at = _buka(get)
    _jalankan(at, get, lambda a: a.radio(key="bps_tingkat").set_value("Provinsi"))
    assert not at.exception
    assert any("tidak berbentuk 4 angka" in str(e.value) for e in at.error)
    assert "kunci-palsu" not in " ".join(str(e.value) for e in at.error)


def test_jenis_kabkota_hanya_bila_kode_dan_situs_sepakat():
    """Jenis dibaca dari kode wilayah dan alamat situs BPS; bila keduanya berbeda, tidak ditebak."""
    import ast
    sumber = (ROOT / HALAMAN).read_text(encoding="utf-8")
    pohon = ast.parse(sumber)
    fungsi = [n for n in pohon.body if isinstance(n, ast.FunctionDef) and n.name in ("jenis_kabkota", "nama_lengkap")]
    ruang = {"re": __import__("re")}
    exec(compile(ast.Module(body=fungsi, type_ignores=[]), "bps", "exec"), ruang)
    jenis, lengkap = ruang["jenis_kabkota"], ruang["nama_lengkap"]
    assert jenis("3204", "https://bandungkab.bps.go.id") == "Kabupaten"
    assert jenis("3273", "https://bandungkota.bps.go.id") == "Kota"
    assert jenis("3273", "https://bandungkab.bps.go.id") == ""      # tidak sepakat
    assert jenis("3273", "https://bandung.bps.go.id") == ""         # situs tanpa penanda
    assert jenis("3200", "https://jabar.bps.go.id") == ""           # provinsi
    assert lengkap({"kode": "3204", "nama": "Bandung", "url": "https://bandungkab.bps.go.id"}) == "Kabupaten Bandung"
    assert lengkap({"kode": "3273", "nama": "Bandung", "url": "https://bandungkota.bps.go.id"}) == "Kota Bandung"
    assert lengkap({"kode": "3273", "nama": "Kota Bandung", "url": "https://bandungkota.bps.go.id"}) == "Kota Bandung"
    assert lengkap({"kode": "3200", "nama": "Jawa Barat", "url": "https://jabar.bps.go.id"}) == "Jawa Barat"

"""Tes pilihan "Seluruh Kab/Kota" BPS: tabel nasional berisi kab/kota dan gabung tabel provinsi.
Server BPS palsu, tanpa internet. Nilai harus sampai ke hasil apa adanya."""
import ast
import re
from pathlib import Path
from unittest import mock

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import api_helper

ROOT = Path(__file__).resolve().parents[1]
HALAMAN = "pages/5_🏛️_BPS.py"
TAHUN = [(122, "2022"), (123, "2023")]

PROV = [
    {"domain_id": "1100", "domain_name": "Aceh", "domain_url": "https://aceh.bps.go.id"},
    {"domain_id": "3300", "domain_name": "Jawa Tengah", "domain_url": "https://jateng.bps.go.id"},
    {"domain_id": "3500", "domain_name": "Jawa Timur", "domain_url": "https://jatim.bps.go.id"},
]

# 13 kab/kota + 1 provinsi, tanpa Indonesia: grafik awal harus dibatasi.
KAB_JATENG = [(3300, "<b>JAWA TENGAH</b>")] + [(3300 + i, f"Kabupaten {i}") for i in range(1, 13)] + [(3374, "Kota Semarang")]


def _nilai(var, kode, th):
    return round(var + kode / 10000 + th / 1e6, 9)


# (domain, var) -> (judul, satuan, label dimensi vertikal, [(kode, label)])
TABEL = {
    ("0000", 619): ("Persentase Penduduk Miskin Menurut Kabupaten/Kota", "Persen", "Provinsi/Kabupaten/Kota", KAB_JATENG),
    ("0000", 455): ("Angka Harapan Hidup Menurut Kabupaten/Kota", "Tahun", "Provinsi/Kabupaten/Kota/Indonesia",
                    [(3301, "Kabupaten 1"), (3374, "Kota Semarang"), (9999, "<b>INDONESIA</b>")]),
    ("0000", 192): ("Persentase Penduduk Miskin Menurut Provinsi", "Persen", "38 Provinsi",
                    [(3300, "JAWA TENGAH"), (9999, "INDONESIA")]),
    ("0000", 50): ("Inflasi Bulanan", "Persen", "Kelompok", [(1, "Umum")]),
    ("3300", 83): ("[Metode Baru] IPM Menurut Kabupaten/Kota", "Indeks", "Jawa Tengah dan Kabupaten/Kota",
                   [(3300, "3300 PROVINSI JAWA TENGAH"), (3301, "3301 Kabupaten Cilacap"), (3374, "3374 Kota Semarang")]),
    ("3300", 122): ("[Metode Lama] IPM Menurut Kabupaten/Kota", "Indeks", "Jawa Tengah dan Kabupaten/Kota",
                    [(3300, "3300 PROVINSI JAWA TENGAH")]),
    ("1100", 74): ("[Metode Baru] IPM menurut Kabupaten/Kota", "Indeks", "Kabupaten/Kota & Provinsi",
                   [(1101, "SIMEULUE"), (1199, "PROVINSI ACEH")]),
}
CARI = {  # (domain, keyword) -> var_id yang dikirim katalog
    ("0000", "kab"): [619, 455],
    ("0000", "kemiskinan"): [192],
    ("0000", "inflasi"): [50],
    ("3300", "ipm"): [83, 122],
    ("1100", "ipm"): [74],
}


def _daftar(baris):
    return {"status": "OK", "data-availability": "available" if baris else "list-not-available",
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


def _server():
    catatan = []

    def get(url, params=None, **kw):
        p = {k: v for k, v in (params or {}).items() if k != "key"}
        catatan.append((url.rsplit("/", 1)[-1], p))
        if url.endswith("/domain"):
            return _R(_daftar(PROV if p["type"] == "prov" else []))
        d = p.get("domain")
        if p["model"] == "subject":
            return _R(_daftar([{"sub_id": 1, "title": "Sosial", "subcat": "Sosial"}]))
        if p["model"] == "var":
            ids = CARI.get((d, p.get("keyword")), [])
            return _R(_daftar([{"var_id": v, "title": TABEL[(d, v)][0], "sub_id": 1, "sub_name": "Sosial",
                                "notes": "", "unit": TABEL[(d, v)][1]} for v in ids]))
        var = int(p["var"])
        if p["model"] == "th":
            return _R(_daftar([{"th_id": t, "th": l} for t, l in TAHUN]))
        judul, satuan, label_ver, ver = TABEL[(d, var)]
        ths = [int(t) for t in str(p["th"]).split(";")]
        return _R({
            "status": "OK", "data-availability": "available", "last_update": "2024-05-01",
            "var": [{"val": var, "label": judul, "unit": satuan, "note": ""}],
            "labelvervar": label_ver,
            "vervar": [{"val": k, "label": l} for k, l in ver],
            "turvar": [{"val": 0, "label": "Tidak ada"}],
            "tahun": [{"val": t, "label": l} for t, l in TAHUN if t in ths],
            "turtahun": [{"val": 0, "label": "Tahun"}],
            "datacontent": {f"{k}{var}0{t}0": _nilai(var, k, t) for k, _ in ver for t in ths},
        })

    return get, catatan


@pytest.fixture(autouse=True)
def _cache_kosong():
    st.cache_data.clear()
    yield
    st.cache_data.clear()


def _langkah(at, get, *aksi, timeout=60):
    with mock.patch.object(api_helper.requests, "get", side_effect=get):
        for a in aksi:
            a(at)
            at.run(timeout=timeout)
    assert not at.exception, [e.message for e in at.exception]
    return at


def _buka(get):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.secrets["BPS_API_KEY"] = "kunci-palsu"
    with mock.patch.object(api_helper.requests, "get", side_effect=get):
        at.run()
        at.switch_page(HALAMAN).run()
    return at


def _fungsi(*nama):
    """Ambil fungsi murni dari halaman tanpa menjalankan halamannya."""
    pohon = ast.parse((ROOT / HALAMAN).read_text(encoding="utf-8"))
    fungsi = [n for n in pohon.body if isinstance(n, ast.FunctionDef) and n.name in nama + ("bersihkan_html",)]
    ruang = {"re": re, "html": __import__("html")}
    exec(compile(ast.Module(body=fungsi, type_ignores=[]), "bps", "exec"), ruang)
    return [ruang[n] for n in nama]


def _teks(at):
    return " ".join(str(x.value) for x in [*at.markdown, *at.caption, *at.info, *at.success, *at.warning])


# ------------------------------------------------------------------ aturan tingkat wilayah

def test_tingkat_wilayah_dari_kode_dan_label():
    tingkat, dimensi = _fungsi("tingkat_wilayah", "dimensi_wilayah")
    assert tingkat(9999, "<b>INDONESIA</b>") == "Indonesia"
    assert tingkat(151, "INDONESIA") == "Indonesia"
    assert tingkat(1100, "<b>ACEH</b>") == "Provinsi"
    assert tingkat(1199, "PROVINSI ACEH") == "Provinsi"          # Aceh memakai 1199 di tabel provinsinya
    assert tingkat(3300, "3300 PROVINSI JAWA TENGAH") == "Provinsi"
    assert tingkat(3301, "3301 Kabupaten Cilacap") == "Kabupaten"
    assert tingkat(3374, "Semarang") == "Kota"
    assert tingkat(12, "KAB ACEH TENGAH") == ""                   # nomor urut, tidak ditebak dari label
    assert dimensi("Provinsi/Kabupaten/Kota/Indonesia") and dimensi("38 Provinsi")
    assert not dimensi("Lapangan Pekerjaan") and not dimensi(None)


# ------------------------------------------------------------------ opsi A: tabel nasional

def test_tabel_nasional_kab_kota_disaring_dari_katalog_kab():
    get, catatan = _server()
    at = _buka(get)
    _langkah(at, get, lambda a: a.radio(key="bps_tingkat").set_value("Seluruh Kab/Kota"))
    assert at.radio(key="bps_cara").value == "Tabel nasional BPS"
    cari = [p for u, p in catatan if p.get("model") == "var"]
    assert cari == [{"model": "var", "domain": "0000", "keyword": "kab", "page": 1}]
    assert len(at.selectbox[1].options) == 2
    _langkah(at, get, lambda a: a.text_input[0].input("harapan"))
    assert at.selectbox[1].options == ["Angka Harapan Hidup Menurut Kabupaten/Kota"]


def test_tabel_dengan_indonesia_resmi_menampilkan_indonesia_lebih_dulu():
    get, _ = _server()
    at = _buka(get)
    _langkah(at, get, lambda a: a.radio(key="bps_tingkat").set_value("Seluruh Kab/Kota"),
             lambda a: a.text_input[0].input("harapan"), lambda a: a.button[0].click())
    teks = _teks(at)
    assert "1 kabupaten · 1 kota · Indonesia: ada" in teks
    pilih = next(m for m in at.multiselect if m.label == "Provinsi/Kabupaten/Kota/Indonesia")
    assert pilih.value == ["INDONESIA"]


def test_tabel_tanpa_indonesia_tidak_dihitung_dan_grafik_awal_dibatasi():
    get, _ = _server()
    at = _buka(get)
    _langkah(at, get, lambda a: a.radio(key="bps_tingkat").set_value("Seluruh Kab/Kota"),
             lambda a: a.text_input[0].input("miskin"), lambda a: a.button[0].click())
    teks = _teks(at)
    assert "12 kabupaten · 1 kota · 1 provinsi · Indonesia: tidak ada" in teks
    assert "tidak memuat angka Indonesia" in teks
    pilih = next(m for m in at.multiselect if m.label == "Provinsi/Kabupaten/Kota")
    assert len(pilih.options) == 14 and len(pilih.value) == 10
    hasil = at.session_state["bps_hasil"]
    assert not any(str(r["kode_vervar"]) == "9999" for r in hasil["rows"])


def test_angka_indonesia_dari_tabel_lain_hanya_baris_indonesia_dan_apa_adanya():
    get, _ = _server()
    at = _buka(get)
    _langkah(at, get, lambda a: a.radio(key="bps_tingkat").set_value("Seluruh Kab/Kota"),
             lambda a: a.text_input[0].input("miskin"), lambda a: a.button[0].click(),
             lambda a: a.text_input(key="bps_indo_kw_0000_619").input("kemiskinan"),
             lambda a: a.button(key="bps_indo_tarik_0000_619").click())
    tambahan = at.session_state["bps_indo"]["0000_619"]
    assert tambahan["var_id"] == 192
    assert [(r["kode_vervar"], r["nilai"]) for r in tambahan["rows"]] == [
        (9999, _nilai(192, 9999, 122)), (9999, _nilai(192, 9999, 123))]
    assert "ditambah 2 observasi Indonesia dari tabel 192" in _teks(at)


# ------------------------------------------------------------------ opsi B: gabung provinsi

def test_gabung_provinsi_hanya_tabel_pilihan_pengguna_dan_nilai_utuh():
    get, catatan = _server()
    at = _buka(get)
    _langkah(at, get, lambda a: a.radio(key="bps_tingkat").set_value("Seluruh Kab/Kota"),
             lambda a: a.radio(key="bps_cara").set_value("Gabung tabel 34 provinsi"))
    catatan.clear()
    _langkah(at, get, lambda a: a.text_input(key="bps_gabung_kw").input("ipm"),
             lambda a: a.button(key="bps_gabung_cari_btn").click())
    assert {p["domain"] for u, p in catatan if p.get("model") == "var"} == {"1100", "3300", "3500"}
    # Tidak ada tabel yang dipilih otomatis.
    assert at.selectbox(key="bps_gabung_3300").value is None
    assert at.button(key="bps_gabung_tarik").disabled
    pilih_83 = next(v for v in at.selectbox(key="bps_gabung_3300").options if v and "Metode Baru" in v)
    pilih_74 = next(v for v in at.selectbox(key="bps_gabung_1100").options if v and "ID 74" in v)
    _langkah(at, get, lambda a: a.selectbox(key="bps_gabung_3300").select(pilih_83),
             lambda a: a.selectbox(key="bps_gabung_1100").select(pilih_74),
             lambda a: a.button(key="bps_gabung_tarik").click())
    ditarik = {(p["domain"], p["var"]) for u, p in catatan if p.get("model") == "data"}
    assert ditarik == {("3300", 83), ("1100", 74)}
    df = at.session_state["bps_gabung"]["df"]
    for _, b in df.iterrows():
        assert b["Nilai (angka)"] == _nilai(b["ID Variabel"], b["Kode Dimensi Vertikal"], b["Kode Tahun (th_id)"])
    tingkat = dict(zip(df["Kode Dimensi Vertikal"], df["Tingkat"]))
    assert tingkat == {3300: "Provinsi", 3301: "Kabupaten", 3374: "Kota", 1101: "Kabupaten", 1199: "Provinsi"}
    assert set(df["Domain Sumber"]) == {"3300", "1100"}
    assert df.loc[df["Domain Sumber"] == "3300", "URL Tabel"].iloc[0].startswith("https://jateng.bps.go.id/")
    assert "2 kabupaten · 1 kota · 2 provinsi · Indonesia: tidak ada" in _teks(at)

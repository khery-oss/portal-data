"""Cek kesehatan sumber data: apakah setiap modul API masih bisa memuat data sungguhan.

Dijalankan oleh .github/workflows/cek-sumber-data.yml (mingguan, manual, dan saat kode API berubah).
Dua jenis cek per sumber:
1. Halaman  : membuka halaman modul seperti pengunjung (Streamlit AppTest) dan memastikan tidak ada
              error. Ini menguji kode modul yang memuat katalog saat halaman dibuka.
2. Data     : menarik satu seri data Indonesia yang kecil lewat api_helper dan memastikan isinya ada.
FRED dan BPS butuh kunci (secret FRED_API_KEY / BPS_API_KEY di GitHub); tanpa kunci, dilewati.
Keluar dengan kode 1 bila ada cek yang gagal, sehingga GitHub mengirim email.
Pesan galat tidak memuat URL atau kunci (lihat api_helper).
"""
import datetime
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import api_helper  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

# Salinan cadangan dimatikan: cek ini harus melihat kondisi server yang sebenarnya.
api_helper._baca_cadangan = lambda kunci: None

KUNCI = {k: os.environ.get(k, "").strip() for k in ("FRED_API_KEY", "BPS_API_KEY")}
TAHUN_LALU = datetime.date.today().year - 2


def _json(url, sumber, params=None, **kw):
    r = api_helper.get_dengan_retry(url, nama_sumber=sumber, params=params, timeout=90, **kw)
    if r.status_code != 200:
        raise RuntimeError(f"[HTTP {r.status_code}] jawaban tidak sukses")
    return r.json()


def _wajib_isi(daftar, apa):
    if not daftar:
        raise RuntimeError(f"{apa} kosong")
    return f"{len(daftar)} baris"


def data_world_bank():
    js = _json("https://api.worldbank.org/v2/country/IDN/indicator/NY.GDP.MKTP.CD?format=json&per_page=100", "World Bank")
    return _wajib_isi([x for x in (js[1] or []) if x.get("value") is not None], "PDB Indonesia")


def data_who():
    js = _json("https://ghoapi.azureedge.net/api/WHOSIS_000001", "WHO", params={"$filter": "SpatialDim eq 'IDN'"})
    return _wajib_isi(js.get("value"), "Angka harapan hidup Indonesia")


def data_un_sdg():
    js = _json("https://unstats.un.org/sdgapi/v1/sdg/Series/Data?seriesCode=SI_POV_DAY1&areaCode=360&pageSize=100",
               "UN SDG", headers={**api_helper.HEADERS_UMUM, "Accept": "application/json"})
    return _wajib_isi(js.get("data"), "Kemiskinan ekstrem Indonesia")


def data_comtrade():
    js = _json(
        "https://comtradeapi.un.org/public/v1/preview/C/A/HS?reporterCode=360&partnerCode=0&partner2Code=0"
        f"&motCode=0&customsCode=C00&flowCode=X&period={TAHUN_LALU}&cmdCode=TOTAL",
        "UN Comtrade",
    )
    return _wajib_isi(js.get("data"), f"Total ekspor Indonesia {TAHUN_LALU}")


def data_fred():
    js = _json("https://api.stlouisfed.org/fred/series/observations", "FRED",
               params={"series_id": "GDP", "api_key": KUNCI["FRED_API_KEY"], "file_type": "json", "limit": 10})
    return _wajib_isi(js.get("observations"), "Observasi GDP")


def data_bps():
    js = _json("https://webapi.bps.go.id/v1/api/list", "BPS",
               params={"model": "subject", "domain": "0000", "key": KUNCI["BPS_API_KEY"]})
    if str(js.get("status", "")).lower() == "error":
        raise RuntimeError(f"BPS menolak permintaan: {str(js.get('message'))[:100]}")
    isi = js.get("data")
    return _wajib_isi(isi[1] if isinstance(isi, list) and len(isi) > 1 else None, "Daftar subjek BPS")


def wilayah_bps():
    """Daftar provinsi dan kab/kota dari API domain BPS: kode 4 angka, dan setiap kab/kota punya provinsi
    (halaman BPS mengelompokkan kab/kota menurut dua angka pertama kodenya)."""
    daftar = {}
    for jenis in ("prov", "kab"):
        js = _json("https://webapi.bps.go.id/v1/api/domain", "BPS", params={"type": jenis, "key": KUNCI["BPS_API_KEY"]})
        if str(js.get("status", "")).lower() == "error":
            raise RuntimeError(f"BPS menolak permintaan: {str(js.get('message'))[:100]}")
        isi = js.get("data")
        baris = isi[1] if isinstance(isi, list) and len(isi) > 1 else []
        daftar[jenis] = [str(b.get("domain_id")) for b in baris]
        if jenis == "kab":
            situs = {str(b.get("domain_id")): str(b.get("domain_url") or "") for b in baris}
        _wajib_isi(daftar[jenis], f"Daftar wilayah BPS ({jenis})")
    aneh = [k for k in daftar["prov"] + daftar["kab"] if not (len(k) == 4 and k.isdigit())]
    if aneh:
        raise RuntimeError(f"Kode wilayah tidak berbentuk 4 angka: {aneh[:5]}")
    prov = {k[:2] for k in daftar["prov"]}
    yatim = [k for k in daftar["kab"] if k[:2] not in prov]
    if yatim:
        raise RuntimeError(f"Kab/kota tanpa provinsi di daftar: {yatim[:5]}")
    # Halaman BPS menulis 'Kabupaten'/'Kota' hanya bila kode (01-69 / 71-99) dan alamat situs (...kab / ...kota)
    # sepakat. Wilayah yang tidak sepakat tetap tampil tanpa jenis; di sini hanya dilaporkan.
    tak_sepakat = []
    for k in daftar["kab"]:
        host = situs[k].split("//")[-1].split(".")[0].lower()
        menurut_situs = "Kota" if host.endswith("kota") else ("Kabupaten" if host.endswith("kab") else "")
        if menurut_situs != ("Kota" if int(k[2:]) >= 71 else "Kabupaten"):
            tak_sepakat.append(k)
    return (f"{len(daftar['prov'])} provinsi, {len(daftar['kab'])} kab/kota; jenis kab/kota terbaca "
            f"{len(daftar['kab']) - len(tak_sepakat)}, tanpa jenis {len(tak_sepakat)} {tak_sepakat[:8]}")


def halaman(berkas):
    def cek():
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=600)
        for k, v in KUNCI.items():
            if v:
                at.secrets[k] = v
        at.run()
        at.switch_page(f"pages/{berkas}").run(timeout=600)
        if at.exception:
            raise RuntimeError("exception: " + at.exception[0].message[:200])
        if at.error:
            raise RuntimeError("pesan error di halaman: " + str(at.error[0].value)[:200])
        return "halaman terbuka tanpa error"
    return cek


# (sumber, jenis cek, fungsi, kunci yang dibutuhkan)
CEK = [
    ("World Bank", "Halaman", halaman("1_🌐_World_Bank.py"), None),
    ("World Bank", "Data", data_world_bank, None),
    ("FRED", "Halaman", halaman("2_📈_FRED.py"), "FRED_API_KEY"),
    ("FRED", "Data", data_fred, "FRED_API_KEY"),
    ("UN SDG", "Halaman", halaman("4_🇺🇳_UN_SDG.py"), None),
    ("UN SDG", "Data", data_un_sdg, None),
    ("BPS", "Halaman", halaman("5_🏛️_BPS.py"), "BPS_API_KEY"),
    ("BPS", "Data", data_bps, "BPS_API_KEY"),
    ("BPS", "Wilayah", wilayah_bps, "BPS_API_KEY"),
    ("WHO", "Halaman", halaman("6_🏥_WHO.py"), None),
    ("WHO", "Data", data_who, None),
    ("Digital Society", "Halaman", halaman("8_💻_Digital_Society_and_Economy.py"), None),
    ("UN Comtrade", "Halaman", halaman("9_🚢_Comtrade.py"), None),
    ("UN Comtrade", "Data", data_comtrade, None),
]


def main() -> int:
    baris, gagal = [], 0
    for sumber, jenis, fungsi, butuh in CEK:
        mulai = time.time()
        if butuh and not KUNCI[butuh]:
            status, ket = "⏭️ dilewati", f"secret {butuh} belum diisi di GitHub"
        else:
            try:
                status, ket = "✅ berhasil", fungsi()
            except Exception as e:  # noqa: BLE001 - semua galat dilaporkan, bukan dihentikan
                gagal += 1
                status, ket = "❌ gagal", (str(e) if isinstance(e, RuntimeError) else type(e).__name__)[:250]
        baris.append(f"| {sumber} | {jenis} | {status} | {ket} | {time.time() - mulai:.0f} dtk |")
        print(baris[-1], flush=True)
    tabel = "\n".join(["| Sumber | Cek | Hasil | Keterangan | Waktu |", "|---|---|---|---|---|", *baris])
    ringkasan = os.environ.get("GITHUB_STEP_SUMMARY")
    if ringkasan:
        with open(ringkasan, "a", encoding="utf-8") as f:
            f.write("## Cek kesehatan sumber data\n\n" + tabel + "\n")
    print(f"\n{gagal} cek gagal.")
    return 1 if gagal else 0


if __name__ == "__main__":
    sys.exit(main())

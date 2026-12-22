"""Satu cara bersama untuk mengambil data dari API: GET dengan pengulangan otomatis.

Dipakai semua modul agar perilaku saat server lambat, putus, atau membatasi laju seragam:
- Galat jaringan (timeout, koneksi putus) dan HTTP 5xx diulang, dengan jeda 2, 4, 6, ... detik.
- HTTP 429 (batas laju) diulang dengan jeda yang sama, atau dengan jeda dari server bila
  modul memberi `tunggu_429`.
- Bila semua percobaan habis: dipakai salinan tersimpan dari jawaban sukses terakhir untuk
  permintaan yang sama (lihat "Salinan cadangan" di bawah). Bila tidak ada: RuntimeError.
  Exception tidak ikut di-cache oleh st.cache_data, sehingga permintaan berikutnya mencoba lagi.

Salinan cadangan: setiap jawaban HTTP 200 disimpan ke disk server. Bila server sumber kemudian
tidak merespons, salinan itu dipakai dan dicatat di PEMAKAIAN_CADANGAN agar app.py bisa
memberi tahu pengunjung. Disk Streamlit Cloud tidak permanen: salinan hilang saat aplikasi
dinyalakan ulang (mis. setelah tidur atau deploy), jadi ini menolong saat gangguan singkat,
bukan arsip.

Pesan galat sengaja tidak memuat URL atau isi exception asli, karena URL bisa membawa kunci API
(FRED, BPS) di parameter.
"""
import datetime
import hashlib
import os
import json
import tempfile
import time
from pathlib import Path
from typing import Callable, Optional

import requests

# Sebagian server menolak User-Agent bawaan library Python, jadi dipakai User-Agent peramban umum.
HEADERS_UMUM = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


# Parameter berisi kunci API tidak ikut membentuk nama berkas salinan.
PARAM_KUNCI = {"api_key", "key"}
FOLDER_CADANGAN = Path(os.environ.get("INDOECON_CADANGAN", Path(tempfile.gettempdir()) / "indoecon_cadangan"))
BATAS_CADANGAN_BYTE = 200 * 1024 * 1024

# nama_sumber -> (waktu salinan dipakai, waktu salinan tertua yang dipakai). Dibaca app.py.
PEMAKAIAN_CADANGAN: dict = {}


def jeda_bertahap(percobaan: int) -> float:
    """Jeda sebelum percobaan berikutnya: 2, 4, 6, ... detik (percobaan dihitung dari 1)."""
    return 2.0 * percobaan


def _kunci_cadangan(url: str, params: Optional[dict]) -> str:
    bersih = sorted((str(k), str(v)) for k, v in (params or {}).items() if k not in PARAM_KUNCI)
    return hashlib.sha256(repr((url, bersih)).encode("utf-8")).hexdigest()


def _simpan_cadangan(kunci: str, r: requests.Response) -> None:
    """Simpan jawaban sukses. Gagal menyimpan tidak boleh mengganggu pengambilan data."""
    try:
        FOLDER_CADANGAN.mkdir(parents=True, exist_ok=True)
        # Baris pertama: metadata JSON; sisanya: isi jawaban apa adanya.
        meta = json.dumps({"encoding": r.encoding, "waktu": time.time()}).encode("utf-8")
        sementara = FOLDER_CADANGAN / f"{kunci}.tmp"
        sementara.write_bytes(meta + b"\n" + r.content)
        sementara.replace(FOLDER_CADANGAN / f"{kunci}.bin")
        _rapikan_cadangan()
    except Exception:
        pass


def _rapikan_cadangan() -> None:
    """Hapus salinan tertua bila total melewati BATAS_CADANGAN_BYTE."""
    berkas = sorted(FOLDER_CADANGAN.glob("*.bin"), key=lambda f: f.stat().st_mtime)
    total = sum(f.stat().st_size for f in berkas)
    while berkas and total > BATAS_CADANGAN_BYTE:
        f = berkas.pop(0)
        total -= f.stat().st_size
        f.unlink(missing_ok=True)


def _baca_cadangan(kunci: str):
    """(Response, waktu simpan) dari salinan, atau None."""
    try:
        meta, isi = (FOLDER_CADANGAN / f"{kunci}.bin").read_bytes().split(b"\n", 1)
        meta = json.loads(meta)
    except Exception:
        return None
    r = requests.Response()
    r.status_code = 200
    r._content = isi
    r.encoding = meta.get("encoding")
    return r, float(meta["waktu"])


def _catat_pemakaian(nama_sumber: str, waktu_simpan: float) -> None:
    sekarang = time.time()
    lama = PEMAKAIAN_CADANGAN.get(nama_sumber)
    tertua = min(waktu_simpan, lama[1]) if lama and sekarang - lama[0] < 86400 else waktu_simpan
    PEMAKAIAN_CADANGAN[nama_sumber] = (sekarang, tertua)


def pemakaian_cadangan_terkini(dalam_detik: float = 86400) -> dict:
    """{nama_sumber: tanggal salinan tertua (datetime UTC)} untuk salinan yang dipakai belakangan ini.

    Data dari salinan bisa tetap tersimpan di st.cache_data sampai TTL-nya habis (umumnya <= 1 hari),
    jadi pemberitahuan dipertahankan selama itu.
    """
    batas = time.time() - dalam_detik
    return {
        nama: datetime.datetime.fromtimestamp(tertua, tz=datetime.timezone.utc)
        for nama, (dipakai, tertua) in list(PEMAKAIAN_CADANGAN.items())
        if dipakai >= batas
    }


def get_dengan_retry(
    url: str,
    *,
    nama_sumber: str,
    params: Optional[dict] = None,
    headers: Optional[dict] = None,
    timeout: float = 45,
    maks_percobaan: int = 3,
    tunggu_429: Optional[Callable[[requests.Response], float]] = None,
    maks_429: Optional[int] = None,
) -> requests.Response:
    """GET dengan pengulangan. Mengembalikan Response apa pun selain 429/5xx; status lain
    (mis. 400, 404) diperiksa oleh pemanggil karena artinya berbeda per API.

    nama_sumber : dipakai di pesan galat dan pemberitahuan salinan, mis. "World Bank".
    tunggu_429  : fungsi yang membaca Response 429 dan mengembalikan lama tunggu (detik) yang
                  diminta server. Bila diberikan, 429 dihitung terpisah dengan batas `maks_429`.
    """
    headers = HEADERS_UMUM if headers is None else headers
    maks_429 = maks_percobaan if maks_429 is None else maks_429
    kunci = _kunci_cadangan(url, params)
    try:
        r = _ambil(
            url, nama_sumber=nama_sumber, params=params, headers=headers, timeout=timeout,
            maks_percobaan=maks_percobaan, tunggu_429=tunggu_429, maks_429=maks_429,
        )
    except RuntimeError:
        cadangan = _baca_cadangan(kunci)
        if cadangan is None:
            raise
        r, waktu_simpan = cadangan
        _catat_pemakaian(nama_sumber, waktu_simpan)
        return r
    if r.status_code == 200:
        _simpan_cadangan(kunci, r)
    return r


def _ambil(
    url: str,
    *,
    nama_sumber: str,
    params: Optional[dict] = None,
    headers: Optional[dict] = None,
    timeout: float = 45,
    maks_percobaan: int = 3,
    tunggu_429: Optional[Callable[[requests.Response], float]] = None,
    maks_429: Optional[int] = None,
) -> requests.Response:
    """Isi get_dengan_retry tanpa salinan cadangan."""
    gagal, n429 = 0, 0
    while True:
        try:
            r = requests.get(url, params=params, headers=headers, timeout=timeout)
        except requests.RequestException as e:
            gagal += 1
            if gagal >= maks_percobaan:
                raise RuntimeError(
                    f"[Jaringan] Server {nama_sumber} tidak merespons setelah {maks_percobaan} percobaan "
                    f"({type(e).__name__}). Server mungkin sedang lambat, coba lagi beberapa saat."
                ) from None
            time.sleep(jeda_bertahap(gagal))
            continue

        if r.status_code == 429:
            if tunggu_429 is not None:
                n429 += 1
                if n429 >= maks_429:
                    raise RuntimeError(
                        f"[HTTP 429] Batas laju server {nama_sumber} tercapai berulang kali. "
                        "Coba lagi beberapa menit lagi."
                    )
                time.sleep(tunggu_429(r))
                continue
            gagal += 1
            if gagal >= maks_percobaan:
                raise RuntimeError(
                    f"[HTTP 429] Batas laju server {nama_sumber} tercapai setelah {maks_percobaan} percobaan. "
                    "Coba lagi beberapa saat."
                )
            time.sleep(jeda_bertahap(gagal))
            continue

        if r.status_code >= 500:
            gagal += 1
            if gagal >= maks_percobaan:
                raise RuntimeError(
                    f"[HTTP {r.status_code}] Server {nama_sumber} gagal merespons setelah {maks_percobaan} "
                    "percobaan. Coba lagi beberapa saat."
                )
            time.sleep(jeda_bertahap(gagal))
            continue

        return r

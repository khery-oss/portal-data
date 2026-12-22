"""Satu cara bersama untuk mengambil data dari API: GET dengan pengulangan otomatis.

Dipakai semua modul agar perilaku saat server lambat, putus, atau membatasi laju seragam:
- Galat jaringan (timeout, koneksi putus) dan HTTP 5xx diulang, dengan jeda 2, 4, 6, ... detik.
- HTTP 429 (batas laju) diulang dengan jeda yang sama, atau dengan jeda dari server bila
  modul memberi `tunggu_429`.
- Bila semua percobaan habis: RuntimeError. Exception tidak ikut di-cache oleh st.cache_data,
  sehingga permintaan berikutnya mencoba lagi.

Pesan galat sengaja tidak memuat URL atau isi exception asli, karena URL bisa membawa kunci API
(FRED, BPS) di parameter.
"""
import time
from typing import Callable, Optional

import requests

# Sebagian server menolak User-Agent bawaan library Python, jadi dipakai User-Agent peramban umum.
HEADERS_UMUM = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


def jeda_bertahap(percobaan: int) -> float:
    """Jeda sebelum percobaan berikutnya: 2, 4, 6, ... detik (percobaan dihitung dari 1)."""
    return 2.0 * percobaan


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

    nama_sumber : dipakai di pesan galat, mis. "World Bank".
    tunggu_429  : fungsi yang membaca Response 429 dan mengembalikan lama tunggu (detik) yang
                  diminta server. Bila diberikan, 429 dihitung terpisah dengan batas `maks_429`.
    """
    headers = HEADERS_UMUM if headers is None else headers
    maks_429 = maks_percobaan if maks_429 is None else maks_429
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

"""Keranjang data lintas modul.

Setiap modul menambah seri dalam format panjang yang seragam:
    Periode (teks), Dimensi (teks), Nilai (angka).
Nilai disimpan apa adanya: tidak dibulatkan, tidak diratakan, periode tidak diubah.
Satu seri = satu kombinasi Sumber + Kode. Menambah seri yang sama lagi akan menggantinya.
"""
import pandas as pd
import streamlit as st
from streamlit.errors import StreamlitPageNotFoundError

KUNCI = "keranjang_data"
HALAMAN = "pages/10_Keranjang_Data.py"
KOLOM = ["Periode", "Dimensi", "Nilai"]


def isi_keranjang() -> dict:
    return st.session_state.setdefault(KUNCI, {})


def _tambah(id_seri: str, item: dict) -> None:
    isi_keranjang()[id_seri] = item


def tombol_tambah(sumber: str, kode: str, indikator: str, frekuensi: str,
                  data: pd.DataFrame, sitasi: dict, key: str) -> None:
    """Tombol "Tambah ke keranjang" untuk satu seri.

    data   : DataFrame dengan kolom Periode, Dimensi, Nilai.
    sitasi : argumen untuk sitasi_helper.buat_sitasi(), dipakai di lembar Sitasi.
    on_click dipakai agar tombol tetap bekerja walau hasil di halaman ikut tergambar ulang."""
    kurang = [k for k in KOLOM if k not in data.columns]
    if kurang:
        raise ValueError(f"Data keranjang tidak punya kolom {kurang}.")
    id_seri = f"{sumber}|{kode}"
    item = {
        "Sumber": sumber, "Kode": kode, "Indikator": indikator, "Frekuensi": frekuensi,
        "data": data[KOLOM].astype({"Periode": str, "Dimensi": str, "Nilai": float}).reset_index(drop=True),
        "sitasi": sitasi,
    }
    sudah = id_seri in isi_keranjang()
    c1, c2 = st.columns([1, 2])
    c1.button(
        "🧺 Ganti di keranjang" if sudah else "🧺 Tambah ke keranjang",
        on_click=_tambah, args=(id_seri, item), key=key,
    )
    with c2:
        n = len(isi_keranjang())
        try:
            st.page_link(HALAMAN, label=f"Buka Keranjang Data ({n} seri)", icon=":material/shopping_basket:")
        except StreamlitPageNotFoundError:
            st.caption(f"Keranjang berisi {n} seri. Halaman `{HALAMAN}` belum didaftarkan di app.py.")
    if sudah:
        st.caption("Seri ini sudah ada di keranjang. Menekan tombol akan menggantinya dengan tampilan sekarang.")

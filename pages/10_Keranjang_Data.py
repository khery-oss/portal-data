import io
import re

import pandas as pd
import streamlit as st

from keranjang_helper import isi_keranjang
from sitasi_helper import buat_sitasi

st.set_page_config(page_title="Keranjang Data - IndoEcon", layout="wide")
st.title("🧺 Keranjang Data")
st.markdown(
    "Kumpulkan seri dari beberapa modul, lalu unduh sekaligus dalam satu berkas. "
    "Angka tidak dibulatkan, tidak diratakan, dan periode tidak diubah."
)

keranjang = isi_keranjang()

if not keranjang:
    st.info("Keranjang masih kosong. Tarik data di modul mana pun, lalu tekan **🧺 Tambah ke keranjang**.")
    st.stop()


def hapus(id_seri: str) -> None:
    isi_keranjang().pop(id_seri, None)


def kosongkan() -> None:
    isi_keranjang().clear()


def label_kolom(item: dict, dimensi: str) -> str:
    """Nama kolom di format lebar: Sumber | Kode, ditambah dimensi bila ada."""
    dasar = f"{item['Sumber']} | {item['Kode']}"
    return dasar if dimensi == "(tidak ada)" else f"{dasar} | {dimensi}"


def bisa_lebar(item: dict) -> bool:
    """Format lebar hanya bila tiap (Periode, Dimensi) muncul sekali; baris ganda tidak diratakan."""
    return not item["data"].duplicated(subset=["Periode", "Dimensi"]).any()


# -----------------------------------------------------------------------------
# 1. Isi keranjang
# -----------------------------------------------------------------------------
st.subheader(f"1. Isi Keranjang ({len(keranjang)} seri)")
for id_seri, item in list(keranjang.items()):
    d = item["data"]
    with st.container(border=True):
        c1, c2 = st.columns([5, 1])
        c1.markdown(
            f"**{item['Indikator']}**  \n"
            f"{item['Sumber']} · `{item['Kode']}` · {item['Frekuensi']} · {len(d)} baris · "
            f"periode {d['Periode'].min()} sampai {d['Periode'].max()}"
        )
        if not bisa_lebar(item):
            c1.caption("Ada periode dan dimensi yang muncul lebih dari sekali, jadi seri ini hanya masuk format panjang.")
        c2.button("Hapus", key=f"hapus_{id_seri}", on_click=hapus, args=(id_seri,))
st.button("Kosongkan keranjang", on_click=kosongkan)

# -----------------------------------------------------------------------------
# 2. Susun berkas
# -----------------------------------------------------------------------------
panjang = pd.concat(
    [
        item["data"].assign(
            Sumber=item["Sumber"], Kode=item["Kode"], Indikator=item["Indikator"], Frekuensi=item["Frekuensi"],
        )
        for item in keranjang.values()
    ],
    ignore_index=True,
)[["Sumber", "Kode", "Indikator", "Frekuensi", "Dimensi", "Periode", "Nilai"]]
# Teks penuh angka: Excel (openpyxl) menulis maksimal 16 digit, kolom ini menjaga digit ke-17.
panjang["Nilai Teks Penuh"] = panjang["Nilai"].map(lambda v: "" if pd.isna(v) else repr(float(v)))

lebar, tak_lebar = {}, []
for frek in sorted({item["Frekuensi"] for item in keranjang.values()}):
    bagian = []
    for item in keranjang.values():
        if item["Frekuensi"] != frek:
            continue
        if not bisa_lebar(item):
            tak_lebar.append(f"{item['Sumber']} | {item['Kode']}")
            continue
        d = item["data"].copy()
        d["Kolom"] = [label_kolom(item, dm) for dm in d["Dimensi"]]
        bagian.append(d)
    if bagian:
        gabung = pd.concat(bagian, ignore_index=True)
        # pivot (bukan pivot_table): menolak baris ganda, tidak pernah meratakan
        tabel = gabung.pivot(index="Periode", columns="Kolom", values="Nilai").sort_index()
        tabel.columns.name = None
        lebar[frek] = tabel.reset_index()

sitasi_baris = []
for item in keranjang.values():
    s = buat_sitasi(**item["sitasi"])
    sitasi_baris.append({
        "Sumber": item["Sumber"], "Kode": item["Kode"], "Indikator": item["Indikator"],
        "APA (Indonesia)": s[0] if s else "(penulis tidak terbaca dari API)",
        "APA (English)": s[1] if s else "(author not available from the API)",
        "BibTeX": s[2] if s else "",
    })
sitasi_df = pd.DataFrame(sitasi_baris)


def nama_lembar(teks: str, terpakai: set) -> str:
    """Nama lembar Excel: maksimal 31 karakter, tanpa karakter terlarang, tidak kembar."""
    dasar = re.sub(r"[\[\]:*?/\\]", "-", teks)[:31]
    nama, i = dasar, 2
    while nama in terpakai:
        akhiran = f" ({i})"
        nama, i = dasar[:31 - len(akhiran)] + akhiran, i + 1
    terpakai.add(nama)
    return nama


buf = io.BytesIO()
with pd.ExcelWriter(buf, engine="openpyxl") as w:
    terpakai = set()
    panjang.to_excel(w, index=False, sheet_name=nama_lembar("Format Panjang", terpakai))
    for frek, tabel in lebar.items():
        tabel.to_excel(w, index=False, sheet_name=nama_lembar(f"Lebar - {frek}", terpakai))
    sitasi_df.to_excel(w, index=False, sheet_name=nama_lembar("Sitasi", terpakai))

# -----------------------------------------------------------------------------
# 3. Unduh
# -----------------------------------------------------------------------------
st.subheader("2. Unduh")
c1, c2, c3 = st.columns(3)
c1.download_button("📥 CSV format panjang", panjang.to_csv(index=False).encode("utf-8"),
                   "Keranjang_IndoEcon_panjang.csv", "text/csv", on_click="ignore")
c2.download_button("📊 Excel (panjang, lebar per frekuensi, sitasi)", buf.getvalue(),
                   "Keranjang_IndoEcon.xlsx",
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click="ignore")
c3.download_button("📚 Sitasi BibTeX (.bib)", "\n\n".join(b for b in sitasi_df["BibTeX"] if b).encode("utf-8"),
                   "Keranjang_IndoEcon.bib", "text/plain", on_click="ignore")

if tak_lebar:
    st.caption("Hanya ada di format panjang karena punya baris ganda: " + "; ".join(tak_lebar))
st.caption(
    "Seri dengan frekuensi berbeda ditaruh di lembar berbeda dan tidak pernah digabung. "
    "Untuk membaca CSV di pandas tanpa kehilangan digit terakhir, pakai `pd.read_csv(..., float_precision=\"round_trip\")`."
)

with st.expander("📋 Pratinjau format lebar"):
    for frek, tabel in lebar.items():
        st.markdown(f"**{frek}**")
        tampil = tabel.copy()
        for kol in tampil.columns[1:]:
            tampil[kol] = tampil[kol].map(lambda v: "" if pd.isna(v) else repr(float(v)))
        st.dataframe(tampil, width="stretch", hide_index=True)

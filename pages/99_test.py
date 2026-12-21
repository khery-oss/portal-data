"""HALAMAN TES SEMENTARA: keranjang data lintas modul + sumber asli FRED untuk sitasi.
Taruh di folder pages/, daftarkan di app.py, jalankan sekali, kirim hasilnya, lalu hapus."""
import io
import time

import pandas as pd
import requests
import streamlit as st

st.title("TES Keranjang Data & Sumber FRED")
HEADERS = {"User-Agent": "Mozilla/5.0"}


def get_json(url, params=None):
    """JSON dengan angka disimpan sebagai TEKS asli (parse_float=str), agar bisa dibandingkan persis."""
    for i in range(3):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=45)
            if r.status_code == 200:
                return r.json(parse_float=str)
            pesan = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            pesan = type(e).__name__
        time.sleep(2 * (i + 1))
    raise RuntimeError(pesan)


# -----------------------------------------------------------------------------
# T1. Apakah isi keranjang bertahan saat pindah halaman?
# -----------------------------------------------------------------------------
st.subheader("T1. session_state lintas halaman")
if st.button("Simpan stempel waktu ke keranjang"):
    st.session_state["tes_keranjang_stempel"] = time.strftime("%H:%M:%S")
st.write("Isi stempel sekarang:", st.session_state.get("tes_keranjang_stempel", "(kosong)"))
st.caption("Klik tombol, pindah ke Beranda lewat sidebar, kembali ke sini. Lulus bila stempel tetap sama.")

st.subheader("T2 sampai T9. Penarikan nyata dan uji keutuhan angka")
if not st.button("Jalankan tes", type="primary"):
    st.stop()

hasil, baris = [], []

def catat(nama, lulus, ket=""):
    hasil.append({"Tes": nama, "Hasil": "LULUS" if lulus else "GAGAL", "Keterangan": ket})

# --- World Bank (tahunan) ---
wb = get_json("https://api.worldbank.org/v2/country/IDN/indicator/NY.GDP.MKTP.CD", {"format": "json", "per_page": 1000})
for it in wb[1] or []:
    if it.get("value") is not None:
        baris.append(("World Bank", "NY.GDP.MKTP.CD", "(tidak ada)", str(it["date"]), "Tahunan", it["value"]))
n_wb = len(baris)

# --- WHO (tahunan, punya dimensi jenis kelamin) ---
who = get_json("https://ghoapi.azureedge.net/api/WHOSIS_000001", {"$filter": "SpatialDim eq 'IDN'"})
for it in who.get("value", []):
    if it.get("NumericValue") is not None:
        baris.append(("WHO", "WHOSIS_000001", str(it.get("Dim1")), str(it.get("TimeDim")), "Tahunan", it["NumericValue"]))
n_who = len(baris) - n_wb

# --- FRED (bulanan) + sumber asli untuk sitasi ---
key = st.secrets["FRED_API_KEY"]
base = "https://api.stlouisfed.org/fred"
cari = get_json(f"{base}/series/search", {"api_key": key, "file_type": "json", "search_text": "Indonesia",
                                          "filter_variable": "frequency", "filter_value": "Monthly",
                                          "order_by": "popularity", "sort_order": "desc", "limit": 1})
sid = cari["seriess"][0]["id"]
obs = get_json(f"{base}/series/observations", {"api_key": key, "file_type": "json", "series_id": sid})
for o in obs.get("observations", []):
    if o.get("value") not in (None, "."):
        baris.append(("FRED", sid, "(tidak ada)", o["date"], "Bulanan", o["value"]))
n_fred = len(baris) - n_wb - n_who

try:
    rel = get_json(f"{base}/series/release", {"api_key": key, "file_type": "json", "series_id": sid})
    rilis = rel.get("releases") or []
    src = get_json(f"{base}/release/sources", {"api_key": key, "file_type": "json", "release_id": rilis[0]["id"]})
    nama_sumber = [s.get("name") for s in src.get("sources", [])]
    catat("T2 Sumber asli FRED terbaca", bool(nama_sumber),
          f"Seri {sid} | rilis: {rilis[0].get('name')} | sumber: {nama_sumber}")
except Exception as e:
    catat("T2 Sumber asli FRED terbaca", False, str(e).replace(key, "***"))

# --- Keranjang format panjang ---
df = pd.DataFrame(baris, columns=["Sumber", "Kode", "Dimensi", "Periode", "Frekuensi", "Nilai Teks Asli"])
df["Nilai"] = df["Nilai Teks Asli"].astype(float)
catat("T3 Jumlah baris keranjang", len(df) == n_wb + n_who + n_fred,
      f"WB {n_wb} + WHO {n_who} + FRED {n_fred} = {len(df)}")

# --- CSV bolak-balik ---
csv = df.to_csv(index=False)
balik = pd.read_csv(io.StringIO(csv), float_precision="round_trip", dtype={"Nilai Teks Asli": str, "Periode": str})
catat("T4 CSV utuh (dibaca dengan round_trip)", bool((balik["Nilai"].values == df["Nilai"].values).all()))
biasa = pd.read_csv(io.StringIO(csv))
beda_biasa = int((biasa["Nilai"].values != df["Nilai"].values).sum())
catat("T5 CSV dibaca pandas tanpa opsi (info)", True,
      f"{beda_biasa} angka berbeda di digit terakhir saat dibaca read_csv bawaan (bukan salah berkas)")

# --- Excel bolak-balik ---
buf = io.BytesIO()
df.to_excel(buf, index=False, engine="openpyxl")
buf.seek(0)
xl = pd.read_excel(buf, engine="openpyxl", dtype={"Nilai Teks Asli": str})
beda_xl = df[xl["Nilai"].values != df["Nilai"].values]
catat("T6 Excel: kolom angka utuh", beda_xl.empty,
      f"{len(beda_xl)} angka berubah. Contoh: "
      + "; ".join(f"{r.Kode} {r.Periode}: {r['Nilai Teks Asli']}" for _, r in beda_xl.head(3).iterrows()))
catat("T7 Excel: kolom teks asli utuh", bool((xl["Nilai Teks Asli"].values == df["Nilai Teks Asli"].values).all()))

# --- Format lebar (satu kolom per seri) tanpa agregasi ---
thn = df[df["Frekuensi"] == "Tahunan"]
try:
    thn.pivot(index="Periode", columns=["Sumber", "Kode"], values="Nilai")
    catat("T8 Duplikat ditolak (WHO tanpa dimensi)", False, "pivot TIDAK menolak baris ganda")
except ValueError:
    catat("T8 Duplikat ditolak (WHO tanpa dimensi)", True, "pivot menolak, tidak meratakan")

lebar = thn.pivot(index="Periode", columns=["Sumber", "Kode", "Dimensi"], values="Nilai")
kembali = lebar.stack(list(range(lebar.columns.nlevels)), future_stack=True).dropna().reset_index(name="Nilai")
cocok = kembali.merge(thn, on=["Periode", "Sumber", "Kode", "Dimensi"], suffixes=("_lebar", "_asli"))
catat("T9 Format lebar tahunan: tidak ada angka hilang, tambahan, atau berubah",
      len(kembali) == len(thn) == len(cocok) and bool((cocok["Nilai_lebar"] == cocok["Nilai_asli"]).all()),
      f"sel terisi {len(kembali)}, baris asli {len(thn)}, cocok persis {len(cocok)}, "
      f"periode bukan 4 digit: {[p for p in lebar.index if len(p) != 4]}")

st.dataframe(pd.DataFrame(hasil), use_container_width=True, hide_index=True)
st.caption("Salin tabel di atas (atau screenshot) dan kirim ke Claude.")

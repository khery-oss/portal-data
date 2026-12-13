import time
from collections import Counter, defaultdict

import requests
import streamlit as st

st.set_page_config(page_title="Tes Duplikat UN SDG", layout="wide")
st.title("Tes baris ganda UN SDG (Indonesia)")

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36", "Accept": "application/json"}
BASE = "https://unstats.un.org/sdgapi/v1/sdg"


def get(url):
    r = requests.get(url, headers=H, timeout=60)
    return r.status_code, (r.json() if r.status_code == 200 else {})


def semua_baris(kode):
    url = f"{BASE}/Series/Data?seriesCode={kode}&areaCode=360&pageSize=500"
    k, js = get(f"{url}&page=1")
    if k != 200:
        return None, None, k
    total, halaman = js.get("totalElements"), js.get("totalPages")
    baris = list(js.get("data") or [])
    for h in range(2, int(halaman or 1) + 1):
        time.sleep(0.5)
        baris.extend(get(f"{url}&page={h}")[1].get("data") or [])
    return baris, total, k


def kunci_dim(d):
    return tuple(sorted((d.get("dimensions") or {}).items()))


def gab(v):
    return ", ".join(str(x) for x in v) if isinstance(v, list) else str(v)


if st.button("Jalankan tes", type="primary"):
    # ---- A. Cari kode seri kebencanaan dari katalog live ----
    st.header("A. Kode seri kebencanaan di katalog")
    k, daftar = get(f"{BASE}/Series/List")
    kandidat = []
    if isinstance(daftar, list):
        for s in daftar:
            teks = str(s.get("description", "")).lower()
            if "disaster" in teks and ("death" in teks or "missing" in teks or "affected" in teks):
                kandidat.append(s["code"])
                st.text(f"{s['code']} | goal {gab(s.get('goal'))} | indikator {gab(s.get('indicator'))} | {s.get('description')[:95]}")
    st.write("Kandidat:", kandidat[:8])

    # ---- B. Analisis duplikat ----
    st.header("B. Analisis baris ganda")
    uji = kandidat[:3] + ["SL_TLF_UEM"]      # satu seri pembanding yang sudah kita tahu tidak punya duplikat
    for kode in dict.fromkeys(uji):
        st.subheader(kode)
        baris, total, status = semua_baris(kode)
        if baris is None:
            st.text(f"HTTP {status}")
            continue
        kel = defaultdict(list)
        for b in baris:
            kel[(b.get("timePeriodStart"), kunci_dim(b))].append(b)
        ganda = {k2: v for k2, v in kel.items() if len(v) > 1}
        ukuran = Counter(len(v) for v in kel.values())
        st.text(f"baris {len(baris)} | totalElements {total} | kombinasi unik {len(kel)} | "
                f"sebaran jumlah baris per kombinasi {dict(ukuran)} | kombinasi ganda {len(ganda)}")

        if ganda:
            # apakah indikator membedakan baris kembar?
            beda_ind = sum(1 for v in ganda.values() if len({gab(b.get("indicator")) for b in v}) == len(v))
            beda_nilai = sum(1 for v in ganda.values() if len({str(b.get("value")) for b in v}) > 1)
            st.text(f"kombinasi ganda yang indikatornya berbeda semua: {beda_ind} dari {len(ganda)} | "
                    f"kombinasi ganda yang nilainya berbeda: {beda_nilai}")
            contoh = next(iter(ganda.values()))
            st.text("Contoh satu kombinasi kembar:")
            for b in contoh:
                st.text(
                    f"  tahun {b.get('timePeriodStart')} | nilai {b.get('value')} | "
                    f"goal {gab(b.get('goal'))} | target {gab(b.get('target'))} | indikator {gab(b.get('indicator'))} | "
                    f"sumber {str(b.get('source'))[:40]} | dimensi {dict(b.get('dimensions') or {})} | "
                    f"atribut {dict(b.get('attributes') or {})}"
                )
        time.sleep(1)

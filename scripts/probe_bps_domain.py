"""SEMENTARA: uji pilihan Seluruh Kab/Kota dengan API asli. Kunci tidak pernah dicetak."""
import os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from streamlit.testing.v1 import AppTest
K = os.environ["BPS_API_KEY"].strip()
def teks(at):
    return [str(x.value).replace(K, "***")[:300] for x in [*at.caption, *at.info, *at.success, *at.warning, *at.error]]
def buka():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=900)
    at.secrets["BPS_API_KEY"] = K
    at.run(); at.switch_page("pages/5_🏛️_BPS.py").run()
    at.radio(key="bps_tingkat").set_value("Seluruh Kab/Kota").run()
    return at
for kw in ["harapan hidup", "persentase penduduk miskin", "kemahalan"]:
    at = buka()
    at.text_input[0].input(kw).run()
    print(f"\n### A {kw}: opsi tabel", at.selectbox[1].options[:5], "exc", [e.message for e in at.exception])
    at.button[0].click().run()
    print("exc", [e.message for e in at.exception])
    for t in teks(at):
        if any(w in t for w in ("Cakupan", "Berhasil", "Indonesia", "Grafik awal", "Menampilkan", "Gagal")): print("  ", t)
    for m in at.multiselect:
        print("  multiselect", m.label, "opsi", len(m.options), "awal", m.value[:4], len(m.value))
    if kw == "persentase penduduk miskin":
        k = [w.key for w in at.text_input if w.key and w.key.startswith("bps_indo_kw_")]
        if k:
            at.text_input(key=k[0]).input("persentase penduduk miskin menurut provinsi").run()
            b = [w.key for w in at.button if w.key and w.key.startswith("bps_indo_tarik_")]
            print("  indo opsi", [w.options[:3] for w in at.selectbox if w.key and w.key.startswith("bps_indo_var_")])
            if b:
                at.button(key=b[0]).click().run()
                for t in teks(at):
                    if "Indonesia" in t or "Menampilkan" in t: print("   +", t)
at = buka()
at.radio(key="bps_cara").set_value("Gabung tabel 34 provinsi").run()
at.text_input(key="bps_gabung_kw").input("indeks pembangunan manusia").run()
at.button(key="bps_gabung_cari_btn").click().run()
print("\n### B exc", [e.message for e in at.exception])
for t in teks(at):
    if "Ditemukan" in t or "gagal" in t.lower(): print("  ", t)
dipilih = 0
for kode in ["3300", "3200", "1100"]:
    try:
        sb = at.selectbox(key=f"bps_gabung_{kode}")
    except Exception:
        continue
    print("  ", kode, [o[:80] for o in sb.options[:6]])
    o = next((o for o in sb.options if o and "Baru" in o), None) or next((o for o in sb.options if o), None)
    if o:
        sb.select(o); dipilih += 1
at.run()
at.button(key="bps_gabung_tarik").click().run()
print("exc", [e.message for e in at.exception])
for t in teks(at):
    if any(w in t for w in ("Cakupan", "Satuan", "Gagal", "Indonesia")): print("  ", t)
h = at.session_state["bps_gabung"]
for r in h["ringkas"]: print("  ringkas", r)
df = h["df"]
if df is not None:
    print("  kolom", list(df.columns)); print("  tingkat", df.drop_duplicates(["Domain Sumber", "Kode Dimensi Vertikal"])["Tingkat"].value_counts().to_dict())
    print(df[["Domain Sumber", "Wilayah / Dimensi Vertikal", "Tingkat", "Tahun", "Nilai (angka)"]].head(6).to_string())

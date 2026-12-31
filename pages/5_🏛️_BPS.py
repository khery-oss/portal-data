import base64
import html
import io
import re
import time

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from sitasi_helper import buat_sitasi, tampilkan_sitasi
from keranjang_helper import tombol_tambah
from style_helper import tampilkan_grafik
from api_helper import get_dengan_retry as _get_api

st.set_page_config(page_title="BPS Explorer - IndoEcon", layout="wide")

st.title("🏛️ BPS (Badan Pusat Statistik) - Statistik Resmi Indonesia")
st.markdown(
    "Eksplorasi tabel dinamis resmi **BPS - Statistics Indonesia** tingkat nasional, provinsi, dan kabupaten/kota melalui **BPS WebAPI** "
    "secara *real-time* (*100% Live API*). Katalog, angka, satuan, dan sumber seluruhnya berasal dari API, "
    "tanpa pembulatan dan tanpa pembatasan tahun."
)

# =============================================================================
# API KEY — dengan pesan ramah jika key tidak ada
# =============================================================================
try:
    BPS_API_KEY = st.secrets["BPS_API_KEY"]
except (KeyError, FileNotFoundError):
    st.error(
        "⚠️ **BPS API Key tidak ditemukan.**\n\n"
        "Tambahkan `BPS_API_KEY` ke file `secrets.toml` atau Streamlit Cloud Secrets:\n"
        "```\nBPS_API_KEY = 'your_api_key_here'\n```\n"
        "Daftar gratis untuk mendapatkan API Key di: https://webapi.bps.go.id/developer/"
    )
    st.stop()

BASE_API = "https://webapi.bps.go.id/v1/api"
DOMAIN_NASIONAL = "0000"  # domain nasional BPS; provinsi dan kab/kota punya kode domain 4 angka sendiri
URL_NASIONAL = "https://www.bps.go.id"
MAKS_TAHUN = 3           # batas API: jumlah periode (th) per panggilan data
JEDA_DETIK = 1.1         # jeda setelah setiap panggilan ke server (batas laju API sekitar 60 panggilan per menit)
BATAS_WAKTU = 45         # detik per percobaan
MAX_RETRY = 3
MAKS_429 = 3             # berapa kali menunggu retry_after sebelum menyerah
BATAS_GARIS_BAWAAN = 10  # grafik awal: tabel tanpa baris Indonesia dengan wilayah lebih dari ini hanya digambar sebagian


# =============================================================================
# 1. LAPISAN API
# =============================================================================
def aman(teks) -> str:
    """Pastikan kunci API tidak pernah tampil di halaman."""
    return str(teks).replace(BPS_API_KEY, "***")


def _tunggu_429_bps(r) -> float:
    """BPS memberi lama tunggu (detik) di field retry_after saat HTTP 429."""
    try:
        js = r.json()
    except ValueError:
        js = None
    return (float(js.get("retry_after") or 60) if isinstance(js, dict) else 60.0) + 1


def bps_get(ujung: str = "list", **params) -> dict:
    """GET ke BPS WebAPI (ujung 'list' untuk katalog dan data, 'domain' untuk daftar wilayah).
    Kunci dikirim lewat params; pesan error tidak memuat URL.
    Mengulang untuk timeout, koneksi putus, HTTP 5xx, dan menunggu retry_after saat HTTP 429."""
    p = {"key": BPS_API_KEY, **params}
    r = _get_api(
        f"{BASE_API}/{ujung}", nama_sumber="BPS", params=p, timeout=BATAS_WAKTU, maks_percobaan=MAX_RETRY,
        tunggu_429=_tunggu_429_bps, maks_429=MAKS_429,
    )
    try:
        js = r.json()
    except ValueError:
        js = None
    if not isinstance(js, dict):
        raise RuntimeError(f"[Format] HTTP {r.status_code}, respons bukan JSON yang dikenali.")
    if r.status_code != 200 or str(js.get("status", "")).lower() == "error":
        raise RuntimeError(f"[BPS {r.status_code}] {aman(js.get('message') or 'Permintaan ditolak.')}")
    time.sleep(JEDA_DETIK)
    return js


def semua_halaman(ujung: str = "list", **params) -> list:
    """Mengumpulkan semua halaman daftar. Jumlah baris harus sama dengan total dari API."""
    js = bps_get(ujung, page=1, **params)
    if js.get("data-availability") == "list-not-available":
        return []
    d = js.get("data")
    if not (isinstance(d, list) and len(d) == 2 and isinstance(d[1], list)):
        raise RuntimeError("[Format] Bentuk respons daftar tidak dikenali.")
    meta, baris = d[0], list(d[1])
    for halaman in range(2, int(meta.get("pages", 1)) + 1):
        jh = bps_get(ujung, page=halaman, **params)
        dh = jh.get("data")
        if not (isinstance(dh, list) and len(dh) == 2 and isinstance(dh[1], list)):
            raise RuntimeError(f"[Format] Halaman {halaman} tidak dikenali.")
        baris.extend(dh[1])
    total = meta.get("total")
    if total is not None and len(baris) != int(total):
        raise RuntimeError(f"Jumlah baris terkumpul ({len(baris)}) tidak sama dengan total di API ({total}). Data ditolak.")
    return baris


@st.cache_data(ttl=86400, show_spinner=False)
def muat_wilayah(jenis: str) -> list:
    """Daftar wilayah live dari API domain BPS. jenis: 'prov' atau 'kab' (kabupaten dan kota).
    Kode domain harus 4 angka; bila tidak, daftar ditolak, bukan ditebak."""
    baris = semua_halaman("domain", type=jenis)
    hasil = []
    for b in baris:
        kode = str(b.get("domain_id") or "")
        if not (len(kode) == 4 and kode.isdigit()):
            raise RuntimeError(f"Kode wilayah '{kode}' dari API tidak berbentuk 4 angka. Daftar wilayah ditolak.")
        hasil.append({"kode": kode, "nama": b.get("domain_name") or kode, "url": b.get("domain_url") or ""})
    if not hasil:
        raise RuntimeError("Daftar wilayah BPS kosong.")
    return hasil


@st.cache_data(ttl=86400, show_spinner=False)
def muat_subjek(domain: str) -> list:
    """Daftar subjek live untuk satu wilayah. Gagal = exception (tidak ikut di-cache)."""
    baris = semua_halaman(model="subject", domain=domain)
    hasil = [
        {"id": b["sub_id"], "judul": b.get("title") or str(b["sub_id"]), "kategori": b.get("subcat")}
        for b in baris if b.get("sub_id") is not None
    ]
    if not hasil:
        raise RuntimeError("Daftar subjek BPS kosong.")
    return hasil


@st.cache_data(ttl=3600, show_spinner=False)
def cari_variabel(domain: str, subjek_id: int, keyword: str) -> list:
    """Katalog variabel (tabel dinamis) live satu wilayah, disaring oleh API menurut subjek dan kata kunci."""
    prm = {"model": "var", "domain": domain}
    if subjek_id:
        prm["subject"] = subjek_id
    if keyword:
        prm["keyword"] = keyword
    baris = semua_halaman(**prm)
    hasil = [
        {k: b.get(k) for k in ("var_id", "title", "sub_id", "sub_name", "notes", "unit")}
        for b in baris if b.get("var_id") is not None
    ]
    for h in hasil:
        h["title"] = bersihkan_html(h["title"])
    return hasil


@st.cache_data(ttl=3600, show_spinner=False)
def daftar_periode(domain: str, var_id: int) -> list:
    """Semua periode (th_id, label) yang tersedia untuk satu variabel, urut dari terlama."""
    baris = semua_halaman(model="th", domain=domain, var=var_id)
    periode = sorted(((b["th_id"], str(b.get("th"))) for b in baris if b.get("th_id") is not None))
    return periode


def bongkar(js: dict, var_id: int) -> dict:
    """Memecah datacontent menjadi baris. Kunci dibentuk dari semua kombinasi dimensi dan dicocokkan persis;
    kunci yang tidak dikenali atau bertabrakan menyebabkan data ditolak, bukan ditebak."""
    info = (js.get("var") or [{}])[0]
    if info and info.get("val") is not None and int(info["val"]) != int(var_id):
        raise RuntimeError(f"Respons untuk variabel {info.get('val')} muncul pada penarikan variabel {var_id}. Data ditolak.")
    meta = {
        "var": info,
        "last_update": js.get("last_update"),
        "labelvervar": bersihkan_html(js.get("labelvervar")),
    }
    dc = js.get("datacontent")
    if not dc:
        return {"meta": meta, "rows": []}
    if not isinstance(dc, dict):
        raise RuntimeError("[Format] datacontent bukan kamus. Data ditolak.")
    ver = js.get("vervar") or [{"val": 0, "label": "(tidak ada)"}]
    tur = js.get("turvar") or [{"val": 0, "label": "(tidak ada)"}]
    thn = js.get("tahun") or []
    tth = js.get("turtahun") or [{"val": 0, "label": "(tidak ada)"}]
    peta = {}
    for v in ver:
        for t in tur:
            for y in thn:
                for urut, z in enumerate(tth):
                    kunci = f"{v['val']}{var_id}{t['val']}{y['val']}{z['val']}"
                    if kunci in peta:
                        raise RuntimeError("Kunci data bertabrakan antar kombinasi dimensi. Data ditolak.")
                    peta[kunci] = (v, t, y, z, urut)
    baris = []
    for kunci, nilai in dc.items():
        if kunci not in peta:
            raise RuntimeError(f"Kunci data {kunci} tidak dapat dipetakan ke dimensi. Data ditolak.")
        v, t, y, z, urut = peta[kunci]
        baris.append({
            "kode_vervar": v["val"], "vervar": bersihkan_html(v.get("label")),
            "kode_turvar": t["val"], "turvar": bersihkan_html(t.get("label")),
            "th_id": y["val"], "tahun": bersihkan_html(y.get("label")),
            "kode_turth": z["val"], "turtahun": bersihkan_html(z.get("label")), "urut_turth": urut,
            "nilai": nilai,
        })
    return {"meta": meta, "rows": baris}


@st.cache_data(ttl=3600, show_spinner=False)
def tarik_data(domain: str, var_id: int, th_ids: tuple) -> dict:
    """Satu panggilan data: maksimal MAKS_TAHUN periode. Gagal = exception (tidak ikut di-cache)."""
    if len(th_ids) > MAKS_TAHUN:
        raise RuntimeError(f"Maksimal {MAKS_TAHUN} periode per panggilan.")
    js = bps_get(model="data", domain=domain, var=var_id, th=";".join(str(t) for t in th_ids))
    return bongkar(js, var_id)


def bersihkan_html(teks) -> str:
    """Mengubah HTML catatan BPS menjadi teks biasa. Isinya tidak diubah, hanya tag yang dibuang."""
    if not teks:
        return ""
    t = re.sub(r"(?i)<\s*li[^>]*>", "- ", str(teks))
    t = re.sub(r"(?i)<\s*br\s*/?>|</\s*p\s*>|</\s*li\s*>|</\s*ul\s*>|</\s*div\s*>", "\n", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t)
    t = re.sub(r"[ \t\u00a0]+", " ", t)
    t = re.sub(r"\s*\n\s*", "\n", t)
    return t.strip()


def url_bps(var_id: int, judul: str, situs: str = URL_NASIONAL) -> str:
    """Tautan halaman tabel dinamis di situs resmi BPS. Kode halaman = base64 dari '<ID variabel>#2';
    bagian akhir (slug) hanya hiasan dan tidak menentukan halaman. Situs daerah memakai alamat
    domain_url yang dikirim API domain (contoh: https://jateng.bps.go.id)."""
    kode = base64.b64encode(f"{var_id}#2".encode()).decode()
    slug = re.sub(r"[^a-z0-9]+", "-", str(judul).lower()).strip("-") or "tabel"
    return f"{(situs or URL_NASIONAL).rstrip('/')}/id/statistics-table/2/{kode}/{slug}.html"


def tarik_semua(domain: str, var_id: int):
    """Menarik seluruh periode, tiga periode per panggilan. Mengembalikan (meta, baris, periode, kosong, gagal)."""
    periode = daftar_periode(domain, var_id)
    if not periode:
        return None, [], periode, [], []
    label_th = dict(periode)
    th_ids = [p[0] for p in periode]
    kelompok = [tuple(th_ids[i:i + MAKS_TAHUN]) for i in range(0, len(th_ids), MAKS_TAHUN)]
    meta, baris, kosong, gagal = None, [], [], []
    bar = st.progress(0.0, text="Memulai penarikan...")
    for i, kel in enumerate(kelompok):
        tahun_teks = ", ".join(label_th[t] for t in kel)
        bar.progress(i / len(kelompok), text=f"Menarik periode {tahun_teks} ({i + 1}/{len(kelompok)})...")
        try:
            hasil = tarik_data(domain, var_id, kel)
        except Exception as e:
            gagal.append((tahun_teks, aman(e)[:200]))
            continue
        meta = meta or hasil["meta"]
        baris.extend(hasil["rows"])
        if not hasil["rows"]:
            kosong.append(tahun_teks)
    bar.empty()
    return meta, baris, periode, kosong, gagal


def bedakan_label(label, kode) -> list:
    """Label yang sama untuk kode berbeda diberi kode agar tidak tergabung saat disaring."""
    pasangan = pd.DataFrame({"l": label.fillna("(tidak ada)").astype(str), "k": kode})
    banyak = pasangan.groupby("l")["k"].nunique()
    kembar = set(banyak[banyak > 1].index)
    return [f"{l} [kode {k}]" if l in kembar else l for l, k in zip(pasangan["l"], pasangan["k"])]


def tingkat_wilayah(kode, label) -> str:
    """Tingkat satu baris wilayah menurut kode BPS dan penanda di labelnya; kosong bila tidak terbaca.
    - kode 9999 atau label 'INDONESIA'                          -> Indonesia
    - label diawali 'PROVINSI' (contoh: 1199 PROVINSI ACEH), atau kode 4 angka berakhiran 00 -> Provinsi
    - kode 4 angka, dua angka terakhir 01-69 -> Kabupaten, 71-98 -> Kota (aturan kode wilayah)
    Tabel yang memakai nomor urut biasa (contoh: IHK 150 kab/kota, kode 1-151) hanya terbaca baris Indonesia-nya."""
    k = str(kode).strip()
    teks = re.sub(r"^\d{4}\s+", "", bersihkan_html(label)).strip().upper()
    if k == "9999" or teks == "INDONESIA":
        return "Indonesia"
    angka4 = len(k) == 4 and k.isdigit()
    if teks.startswith("PROVINSI") or (angka4 and k.endswith("00") and k != "0000"):
        return "Provinsi"
    if angka4:
        n = int(k[2:])
        if 1 <= n <= 69:
            return "Kabupaten"
        if 71 <= n <= 98:
            return "Kota"
    return ""


def dimensi_wilayah(nama_ver) -> bool:
    """Dimensi vertikal berisi wilayah bila labelnya dari BPS menyebut wilayah (contoh: 'Kabupaten/Kota',
    '38 Provinsi', 'Provinsi/Kabupaten/Kota/Indonesia'). Hanya untuk dimensi ini kolom Tingkat dibuat,
    agar kode dimensi lain (misalnya lapangan usaha) tidak terbaca sebagai kode wilayah."""
    return bool(re.search(r"kab|kota|provinsi|wilayah|indonesia", str(nama_ver or ""), re.I))


def susun_dataframe(rows: list, meta: dict):
    """Mengembalikan (df, kolom_dimensi). Nilai apa adanya: tanpa pembulatan, tanpa rata-rata."""
    d = pd.DataFrame(rows).sort_values(["th_id", "urut_turth"], kind="stable").reset_index(drop=True)
    nama_ver = (meta or {}).get("labelvervar") or "Dimensi Vertikal"
    df = pd.DataFrame({
        nama_ver: bedakan_label(d["vervar"], d["kode_vervar"]),
        "Variabel Turunan": bedakan_label(d["turvar"], d["kode_turvar"]),
        "Tahun": d["tahun"].astype(str),
        "Periode": bedakan_label(d["turtahun"], d["kode_turth"]),
        "Nilai (angka)": pd.to_numeric(d["nilai"], errors="coerce"),
    })
    if dimensi_wilayah(nama_ver):
        df.insert(1, "Tingkat", [tingkat_wilayah(k, l) for k, l in zip(d["kode_vervar"], d["vervar"])])
    teks_asli = d["nilai"].map(lambda v: v if isinstance(v, str) else None)
    if teks_asli.notna().any():
        df["Nilai (teks asli)"] = teks_asli
    df["Kode Dimensi Vertikal"] = d["kode_vervar"]
    df["Kode Variabel Turunan"] = d["kode_turvar"]
    df["Kode Tahun (th_id)"] = d["th_id"]
    df["Kode Periode"] = d["kode_turth"]
    df["_urut"] = d["urut_turth"]
    return df, [nama_ver, "Variabel Turunan", "Periode"]


# =============================================================================
# 2. KATALOG LIVE & PEMILIHAN VARIABEL
# =============================================================================
# --- Bantuan untuk tabel berisi banyak wilayah ---------------------------------------------------
def teks_cakupan(df: pd.DataFrame) -> str:
    """Ringkasan isi kolom Tingkat: jumlah wilayah unik per tingkat, menurut kode dimensi dari API."""
    unik = df.drop_duplicates("Kode Dimensi Vertikal")
    hitung = unik["Tingkat"].value_counts()
    bagian = [f"{int(hitung[t])} {t.lower()}" for t in ("Kabupaten", "Kota", "Provinsi") if t in hitung]
    bagian.append("Indonesia: " + ("ada" if "Indonesia" in hitung else "tidak ada"))
    if "" in hitung:
        bagian.append(f"{int(hitung[''])} wilayah tanpa kode wilayah standar (kolom Tingkat dikosongkan)")
    return " · ".join(bagian)


def tambah_indonesia(kunci: str, nama_ver: str):
    """Pilihan opsional: angka Indonesia dari tabel nasional BPS lain yang dipilih pengguna sendiri.
    Hanya baris Indonesia (kode 9999 atau label INDONESIA) yang diambil, nilainya apa adanya.
    Mengembalikan (DataFrame, info tabel) atau (None, None)."""
    simpan = st.session_state.setdefault("bps_indo", {})
    with st.expander("➕ Tambah angka Indonesia dari tabel BPS lain (opsional)"):
        st.caption("Aplikasi tidak memilih tabel pembanding secara otomatis. Pastikan judul, satuan, dan metodenya "
                   "sama dengan tabel utama sebelum membandingkan.")
        kw = st.text_input("Kata kunci tabel nasional:", key=f"bps_indo_kw_{kunci}",
                           placeholder="Contoh: garis kemiskinan").strip()
        if kw:
            try:
                daftar = sorted(cari_variabel(DOMAIN_NASIONAL, 0, kw), key=lambda v: (v["title"] or "").lower())
            except Exception as e:
                st.error(f"Gagal memuat katalog tabel BPS: {aman(e)}")
                daftar = None
            if daftar == []:
                st.info("Tidak ada tabel nasional yang cocok.")
            if daftar:
                v = st.selectbox("Tabel nasional:", daftar, key=f"bps_indo_var_{kunci}",
                                 format_func=lambda v: f"{v['title']} | ID {v['var_id']}")
                if st.button("Ambil angka Indonesia", key=f"bps_indo_tarik_{kunci}"):
                    try:
                        meta, baris, _, _, gagal = tarik_semua(DOMAIN_NASIONAL, int(v["var_id"]))
                    except Exception as e:
                        st.error(f"Gagal menarik tabel {v['var_id']}: {aman(e)}")
                    else:
                        indo = [b for b in baris if tingkat_wilayah(b["kode_vervar"], b["vervar"]) == "Indonesia"]
                        if indo:
                            simpan[kunci] = {"var_id": int(v["var_id"]), "judul": v["title"], "meta": meta,
                                             "rows": indo, "gagal": gagal}
                        else:
                            simpan.pop(kunci, None)
                            st.warning("Tabel ini tidak memuat baris Indonesia. Tidak ada yang ditambahkan.")
        ada = simpan.get(kunci)
        if ada:
            st.success(f"Angka Indonesia ditambahkan dari tabel {ada['var_id']}: {ada['judul']}")
            if ada["gagal"]:
                st.warning("Sebagian periode tabel pembanding gagal ditarik: "
                           + "; ".join(t for t, _ in ada["gagal"]))
            if st.button("Hapus angka Indonesia tambahan", key=f"bps_indo_hapus_{kunci}"):
                simpan.pop(kunci, None)
                st.rerun()
    ada = simpan.get(kunci)
    if not ada:
        return None, None
    d, dims = susun_dataframe(ada["rows"], ada["meta"])
    d = d.rename(columns={dims[0]: nama_ver})
    d[nama_ver] = f"INDONESIA (tabel {ada['var_id']})"   # label penanda asal; nilai tidak diubah
    d["Tingkat"] = "Indonesia"
    d["Indikator"] = ada["judul"]
    d["ID Variabel"] = ada["var_id"]
    return d, ada


def halaman_gabung(provinsi: list) -> None:
    """Opsi gabung: cari satu kata kunci di setiap provinsi, pengguna memilih satu tabel per provinsi,
    lalu semua tabel ditarik penuh dan ditumpuk. Tidak ada tabel yang dipilih otomatis; tiap baris
    menyimpan domain, ID tabel, judul, dan satuan asalnya. Nilai tidak diubah."""
    st.subheader("1. Gabung Tabel Kabupaten/Kota dari Setiap Provinsi")
    st.markdown(
        "Untuk indikator yang tidak punya tabel nasional per kab/kota (contoh: IPM metode baru), setiap "
        f"BPS provinsi menerbitkan tabelnya sendiri. Kata kunci dicari di {len(provinsi)} provinsi, lalu "
        "**Anda memilih sendiri** satu tabel untuk tiap provinsi."
    )
    st.warning(
        "Judul, metode, satuan, dan rentang tahun tabel tiap provinsi bisa berbeda (contoh: *Metode Lama* vs "
        "*Metode Baru*, atau UHH hasil SP2020). Aplikasi tidak menyamakan apa pun; periksa tabel ringkasan "
        "setelah penarikan."
    )
    kw = st.text_input("🔍 Kata kunci judul (dicari di setiap provinsi):", key="bps_gabung_kw",
                       placeholder="Contoh: indeks pembangunan manusia").strip()
    if not kw:
        st.info("Ketik kata kunci untuk mulai.")
        return
    if st.button(f"🔎 Cari di {len(provinsi)} provinsi", key="bps_gabung_cari_btn"):
        per, gagal = {}, []
        bar = st.progress(0.0, text="Memulai pencarian...")
        for i, prov in enumerate(provinsi):
            bar.progress(i / len(provinsi), text=f"Mencari di {prov['nama']} ({i + 1}/{len(provinsi)})...")
            try:
                per[prov["kode"]] = sorted(cari_variabel(prov["kode"], 0, kw), key=lambda v: (v["title"] or "").lower())
            except Exception as e:
                gagal.append((prov["nama"], aman(e)[:200]))
        bar.empty()
        st.session_state["bps_gabung_cari"] = {"kw": kw, "per": per, "gagal": gagal}
    cari = st.session_state.get("bps_gabung_cari")
    if not cari or cari["kw"] != kw:
        st.info(f"Klik tombol cari untuk mencari \"{kw}\" di setiap provinsi.")
        return
    if cari["gagal"]:
        st.error("Pencarian gagal di provinsi berikut; klik cari lagi untuk mencoba ulang:\n\n"
                 + "\n".join(f"- {n}: {m}" for n, m in cari["gagal"]))
    ada_tabel = sum(1 for v in cari["per"].values() if v)
    st.success(f"Ditemukan tabel di **{ada_tabel}** dari {len(provinsi)} provinsi.")
    saring = st.text_input("Saring judul hasil (opsional, contoh: metode baru):", key="bps_gabung_saring").strip().lower()

    st.markdown("**Pilih satu tabel per provinsi** (biarkan *(lewati)* bila tidak ada yang sesuai):")
    pilihan = {}
    kolom = st.columns(2)
    for i, prov in enumerate(provinsi):
        daftar = [v for v in cari["per"].get(prov["kode"], []) if saring in (v["title"] or "").lower()]
        with kolom[i % 2]:
            if not daftar:
                st.caption(f"**{prov['nama']}**: tidak ada tabel yang cocok.")
                continue
            v = st.selectbox(
                f"{prov['nama']} ({prov['kode']})", [None] + daftar, key=f"bps_gabung_{prov['kode']}",
                format_func=lambda v: "(lewati)" if v is None else f"{v['title']} | ID {v['var_id']}",
            )
            if v is not None:
                pilihan[prov["kode"]] = (prov, v)

    st.subheader("2. Penarikan dan Penggabungan")
    st.caption("Setiap tabel ditarik penuh, seluruh periode yang tersedia. Penarikan bisa beberapa menit karena "
               "batas laju API BPS (sekitar 60 panggilan per menit).")
    if st.button(f"📊 Tarik & gabung {len(pilihan)} tabel (Live API)", type="primary",
                 disabled=not pilihan, key="bps_gabung_tarik"):
        bagian, ringkas, sumber = [], [], []
        status = st.empty()
        for j, (kode, (prov, v)) in enumerate(pilihan.items()):
            status.caption(f"Tabel {j + 1}/{len(pilihan)}: {prov['nama']} · ID {v['var_id']}")
            baris_ringkas = {"Provinsi": prov["nama"], "Domain": kode, "ID Variabel": int(v["var_id"]),
                             "Judul tabel": v["title"], "Satuan": v.get("unit") or "-"}
            try:
                meta, baris, periode, kosong, gagal = tarik_semua(kode, int(v["var_id"]))
            except Exception as e:
                ringkas.append({**baris_ringkas, "Periode": "-", "Observasi": 0, "Catatan": f"Gagal: {aman(e)[:150]}"})
                continue
            satuan = ((meta or {}).get("var") or {}).get("unit") or v.get("unit") or "-"
            catatan = "; ".join([f"periode gagal: {t}" for t, _ in gagal] + [f"tanpa data: {t}" for t in kosong])
            ringkas.append({**baris_ringkas, "Satuan": satuan,
                            "Periode": f"{periode[0][1]}–{periode[-1][1]}" if periode else "-",
                            "Observasi": len(baris), "Catatan": catatan or "lengkap"})
            if not baris:
                continue
            d, dims = susun_dataframe(baris, meta)
            d = d.rename(columns={dims[0]: "Wilayah / Dimensi Vertikal"})
            d.insert(1, "Label Dimensi Vertikal (asli BPS)", dims[0])
            if "Tingkat" not in d.columns:
                d.insert(2, "Tingkat", "")
            d["Satuan"] = satuan
            d["Indikator"] = v["title"]
            d["ID Variabel"] = int(v["var_id"])
            d["Domain Sumber"] = kode
            d["Provinsi Sumber"] = prov["nama"]
            d["URL Tabel"] = url_bps(int(v["var_id"]), v["title"], prov["url"])
            bagian.append(d)
            sumber.append({"judul": v["title"], "kode": f"{kode}-{v['var_id']}", "url": d["URL Tabel"].iloc[0],
                           "tahun_sumber": (meta or {}).get("last_update"), "provinsi": prov["nama"]})
        status.empty()
        st.session_state["bps_gabung"] = {
            "kw": kw, "ringkas": ringkas, "sumber": sumber,
            "df": pd.concat(bagian, ignore_index=True) if bagian else None,
        }

    hasil = st.session_state.get("bps_gabung")
    if not hasil:
        return
    st.divider()
    st.markdown(f"**Hasil gabungan untuk kata kunci** \"{hasil['kw']}\"")
    st.dataframe(pd.DataFrame(hasil["ringkas"]), width="stretch", hide_index=True)
    df = hasil["df"]
    if df is None:
        st.warning("Tidak ada observasi yang berhasil ditarik.")
        return
    satuan_unik = sorted(df["Satuan"].astype(str).unique())
    if len(satuan_unik) > 1:
        st.warning("Satuan berbeda antar tabel: " + ", ".join(satuan_unik) + ". Jangan dibandingkan langsung.")
    st.caption("Cakupan wilayah gabungan menurut kode BPS: " + teks_cakupan(
        df.assign(**{"Kode Dimensi Vertikal": df["Domain Sumber"] + ":" + df["Kode Dimensi Vertikal"].astype(str)})))
    df_indo, info_indo = tambah_indonesia("gabung", "Wilayah / Dimensi Vertikal")
    if not (df["Tingkat"] == "Indonesia").any() and df_indo is None:
        st.caption("Tabel provinsi tidak memuat angka Indonesia. Aplikasi tidak menghitungnya sendiri.")
    semua = pd.concat([df, df_indo], ignore_index=True) if df_indo is not None else df
    semua = semua[[c for c in semua.columns if c != "_urut"]]

    c1, c2 = st.columns(2)
    c1.download_button("📥 Unduh CSV gabungan", semua.to_csv(index=False).encode("utf-8"),
                       "BPS_gabung_kabkota.csv", "text/csv", key="dl_bps_gabung_csv", on_click="ignore")
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        semua.to_excel(w, index=False, sheet_name="Data")
        pd.DataFrame(hasil["ringkas"]).to_excel(w, index=False, sheet_name="Sumber")
    c2.download_button("📊 Unduh Excel gabungan (dengan lembar Sumber)", buf.getvalue(), "BPS_gabung_kabkota.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       key="dl_bps_gabung_xl", on_click="ignore")

    with st.expander(f"📚 Sitasi semua tabel ({len(hasil['sumber']) + (1 if info_indo else 0)} tabel)"):
        daftar_sitasi = [dict(penulis="Badan Pusat Statistik", judul=s["judul"], kode=s["kode"],
                              tahun_sumber=s["tahun_sumber"], url=s["url"]) for s in hasil["sumber"]]
        if info_indo:
            daftar_sitasi.append(dict(penulis="Badan Pusat Statistik", judul=info_indo["judul"],
                                      kode=str(info_indo["var_id"]),
                                      tahun_sumber=(info_indo["meta"] or {}).get("last_update"),
                                      url=url_bps(info_indo["var_id"], info_indo["judul"])))
        teks = [buat_sitasi(**x) for x in daftar_sitasi]
        teks = [t for t in teks if t]
        t_apa, t_bib = st.tabs(["APA (Indonesia)", "BibTeX"])
        t_apa.code("\n\n".join(t[0] for t in teks), language=None, wrap_lines=True)
        t_bib.code("\n\n".join(t[2] for t in teks), language="latex")

    st.caption("Grafik tidak dibuat untuk gabungan karena variabel turunan dan satuan tiap provinsi bisa berbeda. "
               "Gunakan unduhan untuk analisis.")
    with st.expander("📋 Tabel gabungan lengkap"):
        tampil = semua.copy()
        tampil["Nilai (angka)"] = tampil["Nilai (angka)"].map(lambda v: "" if pd.isna(v) else repr(float(v)))
        st.dataframe(tampil, width="stretch", hide_index=True)


# --- Pilihan wilayah: nasional (bawaan), provinsi, atau kabupaten/kota. Daftar wilayah dari API domain BPS.
def jenis_kabkota(kode: str, situs: str) -> str:
    """'Kabupaten' atau 'Kota' untuk satu kode wilayah. API domain BPS hanya mengirim nama (contoh: 'Bandung'
    untuk Kabupaten Bandung 3204 dan Kota Bandung 3273), jadi jenisnya dibaca dari dua penanda resmi BPS:
    1) kode wilayah: dua angka terakhir 01-69 kabupaten, 71-99 kota;
    2) alamat situs BPS daerahnya: ...kab.bps.go.id atau ...kota.bps.go.id.
    Jenis hanya ditulis bila keduanya sepakat; bila tidak, dikosongkan, bukan ditebak."""
    if len(kode) != 4 or not kode.isdigit() or kode.endswith("00"):
        return ""
    menurut_kode = "Kota" if int(kode[2:]) >= 71 else "Kabupaten"
    host = re.sub(r"^https?://", "", situs or "").split("/")[0].split(".")[0].lower()
    menurut_situs = "Kota" if host.endswith("kota") else ("Kabupaten" if host.endswith("kab") else "")
    return menurut_kode if menurut_kode == menurut_situs else ""


def nama_lengkap(w: dict) -> str:
    """Nama dari API, diawali jenis kabupaten/kota bila diketahui (tidak diulang bila nama sudah memuatnya)."""
    jenis = jenis_kabkota(w["kode"], w["url"])
    if not jenis or w["nama"].lower().startswith(jenis.lower() + " "):
        return w["nama"]
    return f"{jenis} {w['nama']}"


def _label_wilayah(w: dict) -> str:
    """Nama lengkap, kode, dan alamat situs, agar nama kembar tetap terbedakan
    (contoh: Kabupaten Bandung 3204 bandungkab vs Kota Bandung 3273 bandungkota)."""
    situs = re.sub(r"^https?://", "", w["url"]).rstrip("/")
    return f"{nama_lengkap(w)} ({w['kode']} · {situs})" if situs else f"{nama_lengkap(w)} ({w['kode']})"


TINGKAT = ["Nasional", "Provinsi", "Kabupaten/Kota", "Seluruh Kab/Kota"]
CARA = ["Tabel nasional BPS", "Gabung tabel 34 provinsi"]
tingkat = st.radio("Tingkat wilayah:", TINGKAT, horizontal=True, key="bps_tingkat")
semua_kab = tingkat == "Seluruh Kab/Kota"
if semua_kab:
    cara = st.radio(
        "Sumber data seluruh kab/kota:", CARA, horizontal=True, key="bps_cara",
        captions=["Satu tabel resmi berisi semua kab/kota. Paling aman.",
                  "Anda memilih sendiri satu tabel per provinsi, lalu digabung."],
    )
    if cara == CARA[1]:
        try:
            with st.spinner("Memuat daftar provinsi BPS..."):
                daftar_prov = sorted(muat_wilayah("prov"), key=lambda w: w["kode"])
        except Exception as e:
            st.error(f"Gagal memuat daftar wilayah BPS: {aman(e)}")
            st.stop()
        halaman_gabung(daftar_prov)
        st.stop()
wilayah = {"kode": DOMAIN_NASIONAL, "nama": "Indonesia", "url": URL_NASIONAL}
if tingkat in ("Provinsi", "Kabupaten/Kota"):
    try:
        with st.spinner("Memuat daftar wilayah BPS..."):
            provinsi = muat_wilayah("prov")
            kabkota = muat_wilayah("kab") if tingkat == "Kabupaten/Kota" else []
    except Exception as e:
        st.error(f"Gagal memuat daftar wilayah BPS: {aman(e)}")
        st.stop()
    provinsi = sorted(provinsi, key=lambda w: w["kode"])
    c_prov, c_kab = st.columns(2)
    prov = c_prov.selectbox("Provinsi:", provinsi, format_func=_label_wilayah, key="bps_prov")
    wilayah = prov
    if tingkat == "Kabupaten/Kota":
        # Dua angka pertama kode kab/kota adalah kode provinsinya (aturan kode wilayah BPS).
        # Filter provinsi milik API domain (type=kabbyprov) tidak dipakai: saat diuji ia selalu
        # mengirim daftar Bali, apa pun provinsinya.
        anggota = sorted((w for w in kabkota if w["kode"][:2] == prov["kode"][:2]), key=lambda w: w["kode"])
        if not anggota:
            c_kab.warning("API tidak mencantumkan kabupaten/kota untuk provinsi ini.")
            st.stop()
        wilayah = c_kab.selectbox("Kabupaten/Kota:", anggota, format_func=_label_wilayah, key="bps_kab")
domain = wilayah["kode"]
nasional = domain == DOMAIN_NASIONAL
nama_wilayah = "Nasional" if nasional else _label_wilayah(wilayah)
if not nasional:
    st.caption(
        "Setiap kantor BPS daerah punya katalog tabel sendiri. Isi dan panjang deretnya bisa berbeda dari "
        "tabel nasional, dan sebagian wilayah hanya punya sedikit tabel dinamis."
    )

try:
    with st.spinner("Memuat daftar subjek BPS..."):
        subjek = muat_subjek(domain)
except Exception as e:
    st.error(f"Gagal memuat daftar subjek BPS: {aman(e)}")
    st.stop()

if semua_kab:
    st.subheader("1. Pencarian Tabel Nasional BPS Berisi Kabupaten/Kota")
    st.markdown(
        "Daftar berisi tabel **nasional** BPS yang judulnya memuat kata *kab* (kabupaten, kab/kota), dicari oleh "
        "server BPS. Kata kunci di bawah menyaring judul daftar itu (contoh: *kemiskinan*, *harapan hidup*, "
        "*penduduk*). Cakupan wilayah tiap tabel ditampilkan setelah data ditarik."
    )
else:
    st.subheader(f"1. Pencarian Tabel Dinamis BPS ({'Nasional' if nasional else nama_lengkap(wilayah)})")
    st.markdown(
        "Pilih subjek, ketik kata kunci, atau keduanya. Pencarian dilakukan oleh server BPS dan hanya mencocokkan "
        "**judul berbahasa Indonesia** (contoh: *inflasi*, *kemiskinan*, *pengangguran*, *penduduk*)."
    )

c_sub, c_kw = st.columns([1.2, 2])
peta_subjek = {s["id"]: s for s in subjek}
subjek_pilih = c_sub.selectbox(
    "Subjek:", [0] + [s["id"] for s in subjek],
    format_func=lambda i: "Semua Subjek" if i == 0 else f"{peta_subjek[i]['judul']} ({peta_subjek[i]['kategori']})",
)
keyword = c_kw.text_input("🔍 Kata kunci judul (Bahasa Indonesia):", placeholder="Contoh: inflasi · kemiskinan · pengangguran").strip()

if not semua_kab and not subjek_pilih and not keyword:
    st.info("Pilih subjek atau ketik kata kunci untuk mulai mencari tabel.")
    st.stop()

try:
    with st.spinner("Mencari tabel di katalog BPS..."):
        hasil_cari = cari_variabel(domain, int(subjek_pilih), "kab" if semua_kab else keyword)
    if semua_kab and keyword:
        hasil_cari = [v for v in hasil_cari if keyword.lower() in (v["title"] or "").lower()]
except Exception as e:
    st.error(f"Gagal memuat katalog tabel BPS: {aman(e)}")
    st.stop()

if not hasil_cari:
    st.warning(
        "Tidak ada tabel yang cocok. Pencarian hanya mencocokkan judul berbahasa Indonesia; "
        "coba kata kunci lain atau ganti subjek."
    )
    st.stop()

hasil_cari = sorted(hasil_cari, key=lambda v: (v["title"] or "").lower())
st.success(f"Ditemukan **{len(hasil_cari)}** tabel dinamis.")

jumlah_judul = {}
for v in hasil_cari:
    jumlah_judul[v["title"]] = jumlah_judul.get(v["title"], 0) + 1
labels = [
    v["title"] if jumlah_judul[v["title"]] == 1 else f"{v['title']} | ID {v['var_id']}"
    for v in hasil_cari
]
idx = st.selectbox("Pilih Tabel:", list(range(len(hasil_cari))), format_func=lambda i: labels[i])
pilih = hasil_cari[idx]
var_id, judul_var = int(pilih["var_id"]), pilih["title"]

link_resmi = url_bps(var_id, judul_var, wilayah["url"])
with st.expander("ℹ️ Definisi & Metodologi Resmi", expanded=False):
    st.markdown(f"**Judul Tabel:** {judul_var}")
    st.markdown(f"**Wilayah (domain BPS):** {nama_wilayah}" + ("" if nasional else f" · kode domain `{domain}`"))
    st.markdown(f"**ID Variabel BPS:** `{var_id}`")
    st.markdown(f"**Subjek:** {pilih.get('sub_name') or '-'}")
    if pilih.get("unit"):
        st.markdown(f"**Satuan:** {pilih['unit']}")
    catatan_katalog = bersihkan_html(pilih.get("notes"))
    if catatan_katalog:
        st.markdown("**Catatan & sumber:**")
        for baris_cat in catatan_katalog.split("\n"):
            st.markdown(f"- {baris_cat}")
    st.markdown(f"🔗 [Lihat di BPS]({link_resmi})")

# =============================================================================
# 3. PENARIKAN DATA (hasil disimpan di session_state)
# =============================================================================
st.subheader(f"2. Penarikan Data Runtun Waktu {'Nasional' if nasional else nama_lengkap(wilayah)}")
st.caption("Seluruh periode yang tersedia ditarik otomatis, tiga periode per panggilan sesuai batas API BPS.")

if st.button("📊 Ambil Data BPS (Live API)", type="primary"):
    try:
        meta, baris, periode, kosong, gagal = tarik_semua(domain, var_id)
        st.session_state["bps_hasil"] = {
            "var_id": var_id, "judul": judul_var, "meta": meta, "rows": baris,
            "domain": domain, "wilayah": nama_wilayah, "nama_singkat": nama_lengkap(wilayah), "situs": wilayah["url"],
            "n_periode": len(periode), "kosong": kosong, "gagal": gagal,
        }
    except Exception as e:
        st.session_state["bps_hasil"] = None
        st.error(f"Gagal menarik data tabel {var_id}: {aman(e)}")

hasil = st.session_state.get("bps_hasil")

if hasil:
    # Hasil tarikan sebelum fitur wilayah (tanpa kunci domain) dianggap nasional.
    h_domain = hasil.get("domain", DOMAIN_NASIONAL)
    h_nasional = h_domain == DOMAIN_NASIONAL
    h_situs = hasil.get("situs", URL_NASIONAL)
    h_nama = hasil.get("nama_singkat", "Indonesia")
    akhiran = "" if h_nasional else f"_{h_domain}"
    st.divider()
    st.markdown(f"**Hasil untuk tabel `{hasil['var_id']}`** · wilayah **{hasil.get('wilayah', 'Nasional')}**: {hasil['judul']}")

    if hasil["gagal"]:
        st.error(
            "⚠️ Deret **tidak lengkap**: periode berikut gagal ditarik dan tidak ada di tabel atau grafik. "
            "Klik tombol tarik lagi untuk mencoba ulang.\n\n"
            + "\n".join(f"- {t}: {m}" for t, m in hasil["gagal"])
        )
    if hasil["kosong"]:
        st.info("Periode tanpa data dari BPS: " + "; ".join(hasil["kosong"]))

    if not hasil["rows"]:
        if not hasil["gagal"]:
            st.warning("Server BPS merespons, tetapi tidak ada data untuk tabel ini pada periode yang tersedia.")
    else:
        meta = hasil["meta"] or {}
        df, dim_cols = susun_dataframe(hasil["rows"], meta)
        df["Indikator"] = hasil["judul"]
        df["ID Variabel"] = hasil["var_id"]
        nama_ver = dim_cols[0]
        st.success(f"Berhasil menarik **{len(df)}** observasi dari {hasil['n_periode']} periode tahun BPS.")
        df_indo = info_indo = None
        if "Tingkat" in df.columns:
            st.caption("Cakupan wilayah menurut kode BPS di tabel ini: " + teks_cakupan(df))
            if not (df["Tingkat"] == "Indonesia").any():
                st.info("Tabel ini tidak memuat angka Indonesia dari BPS. Aplikasi tidak menghitungnya sendiri "
                        "dari kab/kota, karena penjumlahan atau rata-rata biasa bisa salah.")
                df_indo, info_indo = tambah_indonesia(f"{h_domain}_{hasil['var_id']}", nama_ver)
        st.markdown(f"🔗 **Halaman Resmi BPS:** [{hasil['judul']}]({url_bps(hasil['var_id'], hasil['judul'], h_situs)})")

        # --- Pilihan dimensi: tanpa rata-rata ---
        mask = pd.Series(True, index=df.index)
        dim_tetap = []
        kolom_w = st.columns(3)
        for i, c in enumerate(dim_cols):
            nilai = sorted(df[c].unique(), key=lambda x: str(x))
            if len(nilai) == 1:
                dim_tetap.append(f"{c} = {nilai[0]}")
                continue
            bawaan = nilai
            if c == nama_ver:
                if "Tingkat" in df.columns:
                    baris_indonesia = sorted(df.loc[df["Tingkat"] == "Indonesia", c].unique(), key=str)
                else:
                    baris_indonesia = [v for v in nilai if v.strip().upper() == "INDONESIA"]
                if baris_indonesia:
                    bawaan = baris_indonesia
                elif len(nilai) > BATAS_GARIS_BAWAAN:
                    bawaan = nilai[:BATAS_GARIS_BAWAAN]
                    st.caption(f"Grafik awal menampilkan {BATAS_GARIS_BAWAAN} dari {len(nilai)} pilihan {c}. "
                               "Tambah atau hapus di kotak ini; unduhan semua wilayah tetap berisi seluruhnya.")
            with kolom_w[i % 3]:
                pilih_dim = st.multiselect(c, nilai, default=bawaan, key=f"bps_dim_{h_domain}_{hasil['var_id']}_{c}")
            mask &= df[c].isin(pilih_dim)
        if dim_tetap:
            st.caption("Dimensi bernilai tunggal: " + " · ".join(dim_tetap))

        df_utama = df[mask].copy()
        df_view = pd.concat([df_utama, df_indo], ignore_index=True) if df_indo is not None else df_utama
        df_semua = pd.concat([df, df_indo], ignore_index=True) if df_indo is not None else df
        st.caption(f"Menampilkan {len(df_utama)} dari {len(df)} observasi tabel ini"
                   + (f", ditambah {len(df_indo)} observasi Indonesia dari tabel {info_indo['var_id']}."
                      if df_indo is not None else "."))

        if df_view.empty:
            st.warning("Tidak ada observasi untuk kombinasi dimensi yang dipilih.")
        else:
            n_non = int(df_view["Nilai (angka)"].isna().sum())
            if n_non:
                st.warning(
                    f"{n_non} observasi tidak bernilai angka. Barisnya tetap tampil di tabel dan unduhan, "
                    "tetapi tidak digambar di grafik."
                )

            # --- Unduh ---
            kolom_unduh = [c for c in df_view.columns if c != "_urut"]
            c1, c2, c3 = st.columns(3)
            c1.download_button("📥 Unduh CSV (tampilan terpilih)", df_view[kolom_unduh].to_csv(index=False).encode("utf-8"),
                               f"BPS{akhiran}_{hasil['var_id']}.csv", "text/csv", key="dl_bps_csv", on_click="ignore")
            buf = io.BytesIO()
            with pd.ExcelWriter(buf, engine="openpyxl") as w:
                df_view[kolom_unduh].to_excel(w, index=False, sheet_name="BPS")
            c2.download_button("📊 Unduh Excel (tampilan terpilih)", buf.getvalue(), f"BPS{akhiran}_{hasil['var_id']}.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                               key="dl_bps_xl", on_click="ignore")
            c3.download_button("📥 Unduh CSV (semua wilayah & dimensi)",
                               df_semua[[c for c in df_semua.columns if c != "_urut"]].to_csv(index=False).encode("utf-8"),
                               f"BPS{akhiran}_{hasil['var_id']}_semua_dimensi.csv", "text/csv",
                               key="dl_bps_csv_all", on_click="ignore")

            sitasi_bps = dict(
                penulis="Badan Pusat Statistik",
                judul=hasil["judul"],
                kode=str(hasil["var_id"]),
                tahun_sumber=meta.get("last_update"),
                url=url_bps(hasil["var_id"], hasil["judul"], h_situs),
            )
            tampilkan_sitasi(**sitasi_bps)
            if info_indo:
                st.caption(f"Sitasi tabel pembanding Indonesia (ID {info_indo['var_id']}):")
                tampilkan_sitasi(
                    penulis="Badan Pusat Statistik", judul=info_indo["judul"], kode=str(info_indo["var_id"]),
                    tahun_sumber=(info_indo["meta"] or {}).get("last_update"),
                    url=url_bps(info_indo["var_id"], info_indo["judul"]),
                )
                st.caption("Keranjang hanya memuat tabel utama, agar satu seri tetap punya satu sitasi.")
            # Keranjang: periode turunan ikut ke label waktu bila lebih dari satu, seperti di grafik.
            # Dimensi yang tersisa (wilayah dan variabel turunan) digabung jadi satu teks. Nilai tidak diubah.
            banyak_periode = df_utama["Periode"].nunique() > 1
            dim_keranjang = [c for c in dim_cols if c != "Periode"]
            tombol_tambah(
                sumber="BPS", kode=str(hasil["var_id"]) if h_nasional else f"{h_domain}-{hasil['var_id']}",
                indikator=hasil["judul"] if h_nasional else f"{hasil['judul']} [{hasil.get('wilayah')}]",
                frekuensi=("Per periode turunan BPS" if banyak_periode
                           else str(df_utama["Periode"].iloc[0] or "-")),
                data=pd.DataFrame({
                    "Periode": (df_utama["Tahun"] + " " + df_utama["Periode"]) if banyak_periode else df_utama["Tahun"],
                    "Dimensi": (
                        df_utama[dim_keranjang].apply(
                            lambda r: " · ".join(f"{c}={r[c]}" for c in dim_keranjang), axis=1)
                        if dim_keranjang else "(tidak ada)"
                    ),
                    "Nilai": df_utama["Nilai (angka)"],
                }),
                sitasi=sitasi_bps, key="tambah_bps",
            )

            # --- Grafik: satu garis per kombinasi dimensi; periode turunan menjadi bagian sumbu waktu ---
            multi_periode = df_view["Periode"].nunique() > 1
            df_g = df_view[df_view["Nilai (angka)"].notna()].copy()
            if multi_periode:
                df_g["Waktu"] = df_g["Tahun"] + " " + df_g["Periode"]
                urutan = (
                    df_g.sort_values(["Kode Tahun (th_id)", "_urut"], kind="stable")["Waktu"].drop_duplicates().tolist()
                )
            else:
                tahun_angka = pd.to_numeric(df_g["Tahun"], errors="coerce")
                if tahun_angka.notna().all():
                    df_g["Waktu"] = tahun_angka.astype(int)
                    urutan = None
                else:
                    df_g["Waktu"] = df_g["Tahun"]
                    urutan = df_g.sort_values("Kode Tahun (th_id)", kind="stable")["Waktu"].drop_duplicates().tolist()

            beda = [c for c in [nama_ver, "Variabel Turunan"] if df_view[c].nunique() > 1]
            fig = go.Figure()
            kelompok = df_g.groupby(beda, dropna=False) if beda else [((), df_g)]
            for key, g in kelompok:
                key = key if isinstance(key, tuple) else (key,)
                nama_garis = " · ".join(str(k) for k in key) if beda else f"{h_nama} (BPS)"
                g = g.sort_values(["Kode Tahun (th_id)", "_urut"], kind="stable")
                fig.add_trace(go.Scatter(
                    x=g["Waktu"], y=g["Nilai (angka)"], mode="lines+markers", name=nama_garis,
                    line=dict(width=2.5), marker=dict(size=6),
                    hovertemplate=f"{nama_garis}<br>%{{x}}<br>Nilai: %{{y:,}}<extra></extra>",
                ))
            eks = dict(title="Periode" if multi_periode else "Tahun")
            if urutan is not None:
                eks.update(type="category", categoryorder="array", categoryarray=urutan, tickangle=-45)
            else:
                eks.update(tickmode="linear")
            fig.update_layout(
                xaxis=eks, yaxis=dict(title=hasil["judul"]),
                hovermode="x unified", margin=dict(l=20, r=20, t=30, b=20),
            )
            tampilkan_grafik(fig)

            # --- Sumber data: sumber asli diambil dari catatan yang dikirim API ---
            with st.expander("📚 Sumber Data", expanded=False):
                st.markdown(
                    "**Basis data:** BPS WebAPI (webapi.bps.go.id), "
                    + ("domain nasional." if h_nasional else f"domain {h_domain} ({hasil.get('wilayah')}).")
                )
                v_info = meta.get("var") or {}
                if v_info.get("unit"):
                    st.markdown(f"**Satuan:** {v_info['unit']}")
                definisi = bersihkan_html(v_info.get("def"))
                if definisi:
                    st.markdown(f"**Definisi:** {definisi}")
                catatan = bersihkan_html(v_info.get("note"))
                if catatan:
                    st.markdown("**Sumber & catatan asli menurut API:**")
                    for baris_cat in catatan.split("\n"):
                        st.markdown(f"- {baris_cat}")
                else:
                    st.markdown("API tidak mengirim catatan sumber untuk tabel ini.")
                if meta.get("last_update"):
                    st.markdown(f"**Pembaruan data (last_update):** {meta['last_update']}")

            with st.expander("📋 Tabel Runtun Waktu Lengkap"):
                tabel = df_view.sort_values(["Kode Tahun (th_id)", "_urut"], ascending=[False, True], kind="stable")
                tampil = tabel.drop(columns=["_urut", "Indikator", "ID Variabel"]).copy()
                tampil["Nilai (angka)"] = tampil["Nilai (angka)"].map(lambda v: "" if pd.isna(v) else repr(float(v)))
                st.dataframe(tampil, width="stretch", hide_index=True)

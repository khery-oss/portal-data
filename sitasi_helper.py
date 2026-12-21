"""Pembuat sitasi APA 7 (Indonesia & English) dan BibTeX untuk semua modul.

Prinsip: isi sitasi hanya diambil dari metadata yang dikirim API atau dari konstanta resmi
di bawah. Bagian yang tidak diketahui tidak ditebak: tahun kosong menjadi "t.t." / "n.d.",
penulis kosong membuat sitasi tidak ditampilkan.
"""
import datetime
import re
from zoneinfo import ZoneInfo

import streamlit as st

# -----------------------------------------------------------------------------
# Konstanta dataset lokal. WAJIB disamakan dengan versi berkas CSV yang dipakai.
# -----------------------------------------------------------------------------
# Sumber daftar penulis: berkas "Suggested Citations" resmi V-Dem Institute,
# https://github.com/vdeminstitute/vdemdata (bagian "V-Dem Country-Year+Others Dataset"),
# dan https://www.v-dem.net/about/faq. Seluruhnya 38 penulis.
# APA 7 untuk 21 penulis atau lebih: tulis 19 nama pertama, elipsis, lalu nama terakhir.
VDEM_PENULIS_APA = (
    "Coppedge, M., Gerring, J., Knutsen, C. H., Lindberg, S. I., Teorell, J., Altman, D., "
    "Angiolillo, F., Bernhard, M., Cornell, A., Fish, M. S., Fox, L., Gastaldi, L., "
    "Gjerløw, H., Glynn, A., Good God, A., Hicken, A., Kinzelbach, K., Krusell, J., "
    "Marquardt, K. L., ... Ziblatt, D."
)
VDEM_PENULIS_BIBTEX = (
    "Coppedge, Michael and Gerring, John and Knutsen, Carl Henrik and Lindberg, Staffan I. "
    "and Teorell, Jan and Altman, David and Angiolillo, Fabio and Bernhard, Michael "
    "and Cornell, Agnes and Fish, M. Steven and Fox, Linnea and Gastaldi, Lisa "
    "and Gjerløw, Haakon and Glynn, Adam and Good God, Ana and Hicken, Allen "
    "and Kinzelbach, Katrin and Krusell, Joshua and Marquardt, Kyle L. and McMann, Kelly "
    "and Mechkova, Valeriya and Medzihorsky, Juraj and Neundorf, Anja and Paxton, Pamela "
    "and Pemstein, Daniel and Pernes, Josefine and von Römer, Johannes and Seim, Brigitte "
    "and Sigman, Rachel and Skaaning, Svend-Erik and Staton, Jeffrey and Sundström, Aksel "
    "and Tannenberg, Marcus and Tzelgov, Eitan and Wang, Yi-ting and Wig, Tore "
    "and Wilson, Steven and Ziblatt, Daniel"
)
VDEM_VERSI, VDEM_TAHUN, VDEM_DOI = "v16", "2026", "10.23696/vdemds26"

# Sumber: https://digitalsocietyproject.org/data/ (sitasi resmi DSP v8, 2026)
DSP_PENULIS_APA = "Mechkova, V., Pemstein, D., Seim, B., & Wilson, S."
DSP_PENULIS_BIBTEX = "Mechkova, Valeriya and Pemstein, Daniel and Seim, Brigitte and Wilson, Steven"
DSP_VERSI, DSP_TAHUN = "v8", "2026"

BULAN_ID = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
            "Agustus", "September", "Oktober", "November", "Desember"]
BULAN_EN = ["January", "February", "March", "April", "May", "June", "July",
            "August", "September", "October", "November", "December"]

_ESCAPE_BIBTEX = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
    "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
}


def _tahun(teks):
    """Empat digit tahun pertama dalam teks tanggal dari API, atau None."""
    m = re.search(r"(?:19|20)\d{2}", str(teks or ""))
    return m.group(0) if m else None


def _bib(teks) -> str:
    return "".join(_ESCAPE_BIBTEX.get(c, c) for c in str(teks))


def _gabung_apa(nama: list) -> str:
    return nama[0] if len(nama) == 1 else ", ".join(nama[:-1]) + ", & " + nama[-1]


def buat_sitasi(
    judul: str,
    url: str,
    penulis=None,
    penulis_apa: str = None,
    penulis_bibtex: str = None,
    kode: str = None,
    tahun_sumber=None,
    basis_data: str = None,
    versi: str = None,
    doi: str = None,
    akses: bool = True,
):
    """Menyusun teks sitasi. Mengembalikan (apa_indonesia, apa_english, bibtex),
    atau None bila penulis tidak terbaca (sitasi tidak dikarang)."""
    if isinstance(penulis, str):
        penulis = [penulis]
    if penulis:
        penulis_apa = penulis_apa or _gabung_apa(penulis)
        penulis_bibtex = penulis_bibtex or " and ".join("{" + _bib(p) + "}" for p in penulis)
    if not penulis_apa or not penulis_bibtex:
        return None

    tahun = _tahun(tahun_sumber)
    hari_ini = datetime.datetime.now(ZoneInfo("Asia/Jakarta")).date()
    tautan = f"https://doi.org/{doi}" if doi else url
    kurung = "; ".join(x for x in (kode, versi) if x)
    judul_lengkap = judul + (f" ({kurung})" if kurung else "")

    def apa(bahasa: str) -> str:
        if bahasa == "id":
            th, jenis, bulan = tahun or "t.t.", "Set data", BULAN_ID
            akhir = f"Diakses {hari_ini.day} {bulan[hari_ini.month - 1]} {hari_ini.year}, dari {tautan}"
        else:
            th, jenis, bulan = tahun or "n.d.", "Data set", BULAN_EN
            akhir = f"Retrieved {bulan[hari_ini.month - 1]} {hari_ini.day}, {hari_ini.year}, from {tautan}"
        if not akses:
            akhir = tautan
        nama = penulis_apa if penulis_apa.endswith(".") else penulis_apa + "."
        bagian = [f"{nama} ({th}). {judul_lengkap} [{jenis}]."]
        if basis_data:
            bagian.append(f"{basis_data}.")
        bagian.append(akhir)
        return " ".join(bagian)

    bib_kunci = re.sub(
        r"_+", "_",
        re.sub(r"\W+", "_", f"{penulis_apa.split(',')[0]}_{kode or versi or ''}_{tahun or 'tt'}"),
    ).strip("_")
    baris = [f"@misc{{{bib_kunci},", f"  author = {{{penulis_bibtex}}},",
             f"  title = {{{{{_bib(judul_lengkap)}}}}},"]
    if tahun:
        baris.append(f"  year = {{{tahun}}},")
    if basis_data:
        baris.append(f"  howpublished = {{{_bib(basis_data)}}},")
    if doi:
        baris.append(f"  doi = {{{doi}}},")
    baris.append(f"  url = {{{tautan}}},")
    if akses:
        baris.append(f"  urldate = {{{hari_ini.isoformat()}}},")
    baris.append("}")

    return apa("id"), apa("en"), "\n".join(baris)


def tampilkan_sitasi(**kwargs) -> None:
    """Menampilkan sitasi siap salin. Argumen sama dengan buat_sitasi().

    penulis        : nama lembaga (teks) atau daftar nama lembaga.
    penulis_apa/_bibtex : dipakai untuk penulis perorangan (V-Dem, DSP).
    tahun_sumber   : teks tanggal pembaruan dari API; tahunnya diambil apa adanya.
    akses=False    : untuk dataset berversi tetap (V-Dem, DSP), tanggal akses tidak dicantumkan.
    """
    with st.expander(":material/format_quote: Sitasi Data (APA 7 & BibTeX)", expanded=False):
        hasil = buat_sitasi(**kwargs)
        if hasil is None:
            st.warning("Penulis atau lembaga sumber tidak terbaca, jadi sitasi tidak dibuat. "
                       f"Rujuk halaman resmi: {kwargs.get('url')}")
            return
        apa_id, apa_en, bibtex = hasil
        t_id, t_en, t_bib = st.tabs(["APA (Indonesia)", "APA (English)", "BibTeX"])
        t_id.code(apa_id, language=None, wrap_lines=True)
        t_en.code(apa_en, language=None, wrap_lines=True)
        t_bib.code(bibtex, language="latex")

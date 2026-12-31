"""SEMENTARA: memeriksa API domain BPS dan tautan situs daerah. Kunci tidak pernah dicetak."""
import base64, os
import requests
K = os.environ["BPS_API_KEY"].strip()
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130 Safari/537.36"}
for prm in [{"type": "kabbyprov", "prov": "33"}, {"type": "kabbyprov", "prov": "3300"}, {"type": "kabbyprov", "prov": "1100"}]:
    js = requests.get("https://webapi.bps.go.id/v1/api/domain", params={**prm, "key": K}, timeout=90, headers=H).json()
    d = js.get("data")
    rows = d[1] if isinstance(d, list) and len(d) == 2 else []
    print(prm, js.get("status"), str(js.get("message"))[:100], len(rows), [r["domain_id"] for r in rows][:6])
js = requests.get("https://webapi.bps.go.id/v1/api/domain", params={"type": "all", "key": K}, timeout=90, headers=H).json()
rows = js["data"][1]
prov = {r["domain_id"][:2] for r in rows if r["domain_id"].endswith("00") and r["domain_id"] != "0000"}
lain = [r for r in rows if not r["domain_id"].endswith("00") and r["domain_id"][:2] not in prov]
print("prov", len(prov), "kab tanpa prov:", lain[:5])
print("contoh 3374:", [r for r in rows if r["domain_id"] in ("3374", "3171", "3300", "3101")])
print("bentuk id aneh:", [r["domain_id"] for r in rows if not (len(r["domain_id"]) == 4 and r["domain_id"].isdigit())])
for dom, url, v in [("0000", "https://www.bps.go.id", 1), ("3374", "https://semarangkota.bps.go.id", 275), ("3300", "https://jateng.bps.go.id", 1129)]:
    kode = base64.b64encode(f"{v}#2".encode()).decode()
    u = f"{url}/id/statistics-table/2/{kode}/tabel.html"
    try:
        r = requests.get(u, timeout=60, headers=H, allow_redirects=True)
        print(dom, r.status_code, r.url[:120], len(r.text), ("statistics-table" in r.text), r.text[:0])
        import re
        m = re.search(r"<title>(.*?)</title>", r.text, re.S); print("  title:", (m.group(1).strip()[:150] if m else None))
    except Exception as e:
        print(dom, "GAGAL", type(e).__name__)

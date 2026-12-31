"""SEMENTARA: apakah ada tabel BPS berisi seluruh kab/kota? Kunci tidak pernah dicetak."""
import os, time
import requests
K = os.environ["BPS_API_KEY"].strip()
H = {"User-Agent": "Mozilla/5.0"}
def get(ujung, **p):
    for _ in range(3):
        r = requests.get(f"https://webapi.bps.go.id/v1/api/{ujung}", params={**p, "key": K}, timeout=90, headers=H)
        time.sleep(1.1)
        if r.status_code == 429:
            time.sleep(60); continue
        return r.json()
def semua(**p):
    js = get("list", page=1, **p); d = js.get("data")
    if not (isinstance(d, list) and len(d) == 2): return []
    rows = list(d[1])
    for h in range(2, int(d[0].get("pages", 1)) + 1):
        rows += get("list", page=h, **p)["data"][1]
    return rows
# 1. Tabel nasional dengan kata kunci kabupaten
for kw in ["kabupaten", "kota"]:
    rows = semua(model="var", domain="0000", keyword=kw)
    print(f"\n### nasional keyword={kw}: {len(rows)} tabel")
    for v in rows[:40]:
        th = semua(model="th", domain="0000", var=v["var_id"])
        if not th: print(" ", v["var_id"], "tanpa periode", v["title"][:90]); continue
        th = sorted(th, key=lambda x: x["th_id"])
        js = get("list", model="data", domain="0000", var=v["var_id"], th=th[-1]["th_id"])
        print(f"  {v['var_id']} vervar={len(js.get('vervar') or [])} periode={len(th)} {th[0]['th']}-{th[-1]['th']} | {v['title'][:100]}")
# 2. Satu konsep di semua provinsi
prov = get("domain", type="prov")["data"][1]
for kw in ["indeks pembangunan manusia", "jumlah penduduk"]:
    print(f"\n### '{kw}' di 34 provinsi")
    for p in prov:
        rows = semua(model="var", domain=p["domain_id"], keyword=kw)
        print(f"  {p['domain_id']} {p['domain_name']}: {len(rows)} tabel; contoh: " + " || ".join(f"{v['var_id']}:{v['title'][:70]}" for v in rows[:2]))

"""SEMENTARA: bentuk vervar tabel kab/kota BPS. Kunci tidak pernah dicetak."""
import os, time
import requests
K = os.environ["BPS_API_KEY"].strip()
def get(ujung, **p):
    for _ in range(4):
        r = requests.get(f"https://webapi.bps.go.id/v1/api/{ujung}", params={**p, "key": K}, timeout=90)
        time.sleep(1.1)
        if r.status_code == 429:
            time.sleep(61); continue
        return r.json()
def semua(**p):
    js = get("list", page=1, **p); d = js.get("data")
    if not (isinstance(d, list) and len(d) == 2): return []
    rows = list(d[1])
    for h in range(2, int(d[0].get("pages", 1)) + 1):
        rows += get("list", page=h, **p)["data"][1]
    return rows
kab = {r["domain_id"] for r in get("domain", type="kab")["data"][1]}
for kw in ["kab", "kab/kota", "kabupaten/kota", "kabupaten"]:
    print("keyword", kw, len(semua(model="var", domain="0000", keyword=kw)))
def info(dom, v, judul=""):
    th = sorted(semua(model="th", domain=dom, var=v), key=lambda x: x["th_id"])
    if not th: print(dom, v, "tanpa periode"); return
    js = get("list", model="data", domain=dom, var=v, th=th[-1]["th_id"])
    vv = js.get("vervar") or []
    vals = [str(x["val"]) for x in vv]
    indo = [x for x in vv if str(x.get("label", "")).strip().upper() == "INDONESIA"]
    cocok = sum(1 for x in vals if x in kab)
    print(f"{dom} {v} n={len(vv)} kodeKab={cocok} indo={indo[:1]} th={th[0]['th']}-{th[-1]['th']} lvv={js.get('labelvervar')!r} awal={vv[:3]} akhir={vv[-2:]} | {judul[:70]}")
for v in semua(model="var", domain="0000", keyword="kabupaten"):
    info("0000", v["var_id"], v["title"])
for dom, v in [("3300", 1129), ("3300", 83), ("3200", 123), ("1100", 34)]:
    info(dom, v)

"""SEMENTARA: memeriksa bentuk respons API domain BPS. Kunci tidak pernah dicetak."""
import base64, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import requests
K = os.environ["BPS_API_KEY"].strip()
def tampil(nama, url, params):
    p = {**params, "key": K}
    try:
        r = requests.get(url, params=p, timeout=90, headers={"User-Agent": "Mozilla/5.0"})
    except Exception as e:
        print(nama, "GAGAL", type(e).__name__); return None
    t = r.text.replace(K, "***")
    print(f"\n=== {nama} HTTP {r.status_code} len={len(t)}")
    try:
        js = r.json()
    except ValueError:
        print(t[:300]); return None
    if isinstance(js, dict):
        print("keys:", list(js.keys()), "status:", js.get("status"), "avail:", js.get("data-availability"), "msg:", str(js.get("message"))[:200].replace(K,"***"))
        d = js.get("data")
        if isinstance(d, list) and len(d) == 2 and isinstance(d[1], list):
            print("meta:", d[0]); print("n rows:", len(d[1])); print("rows[:4]:", json.dumps(d[1][:4], ensure_ascii=False)[:900])
        else:
            print("data:", json.dumps(d, ensure_ascii=False)[:600])
        return js
    print(t[:300]); return None
D = "https://webapi.bps.go.id/v1/api/domain"
for prm in [{"type": "all"}, {"type": "prov"}, {"type": "kab"}, {"type": "kabbyprov", "prov": "3300"}, {"type": "kabbylist", "prov": "3300"}]:
    tampil(f"domain {prm}", D, prm)
L = "https://webapi.bps.go.id/v1/api/list"
for dom in ["3300", "3374", "3171"]:
    tampil(f"subject {dom}", L, {"model": "subject", "domain": dom})
    js = tampil(f"var {dom} penduduk", L, {"model": "var", "domain": dom, "keyword": "penduduk"})
    try:
        v = js["data"][1][0]["var_id"]
    except Exception:
        continue
    th = tampil(f"th {dom} {v}", L, {"model": "th", "domain": dom, "var": v})
    try:
        t0 = th["data"][1][-1]["th_id"]
    except Exception:
        continue
    r = tampil(f"data {dom} {v} {t0}", L, {"model": "data", "domain": dom, "var": v, "th": t0})
    if r:
        print("data keys detail: vervar n", len(r.get("vervar") or []), "datacontent n", len(r.get("datacontent") or {}), "var[0]", json.dumps((r.get("var") or [{}])[0], ensure_ascii=False)[:300])
        ks = list((r.get("datacontent") or {}).items())[:3]; print("dc sample", ks)

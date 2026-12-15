"""Validator-weight features per (block, netuid) from table wsnap."""
import sys, json, zlib, sqlite3; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np
_cache = {}
def blocks():
    con = sqlite3.connect("/home/user/Documents/sn82-forecast/data/chain.sqlite", timeout=60)
    return sorted(r[0] for r in con.execute("select block from wsnap"))
def load(block):
    if block not in _cache:
        con = sqlite3.connect("/home/user/Documents/sn82-forecast/data/chain.sqlite", timeout=60)
        r = con.execute("select data from wsnap where block=?", (block,)).fetchone()
        _cache[block] = json.loads(zlib.decompress(r[0])) if r else None
    return _cache[block]
def wquant(x, w, q):
    o = np.argsort(x); c = np.cumsum(w[o]) / w.sum(); return float(x[o][np.searchsorted(c, q)])
def feats(block, n):
    d = load(block)
    if d is None or str(n) not in d: return None
    d = d[str(n)]; v = np.array(d["v"], float)
    v = v[v[:, 1] > 0]
    if len(v) == 0: return None
    sw, w = v[:, 1], v[:, 2]; top = np.argmax(sw)
    return dict(inc_owner=d["inc_owner"] / max(d["inc_total"], 1), wmean=float((sw * w).sum() / sw.sum()), wmed=wquant(w, sw, 0.5), wq25=wquant(w, sw, 0.25), wq75=wquant(w, sw, 0.75),
                frac_zero=float(sw[w < 0.02].sum() / sw.sum()), frac_full=float(sw[w > 0.98].sum() / sw.sum()), top_w=float(w[top]), top_share=float(sw[top] / sw.sum()), nval=len(v),
                wmin=float(w.min()), wmax=float(w.max()), n_owner=len(d["owner_uids"]))

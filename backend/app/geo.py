import re, math, httpx
_c = {}
def _oc(pc):
    m = re.match(r"\s*([A-Za-z]{1,2}\d[A-Za-z\d]?)", pc or "")
    if not m: return None
    k = m[1].upper()
    if k in _c: return _c[k]
    try:
        r = httpx.get(f"https://api.postcodes.io/outcodes/{k}", timeout=8)
        j = r.json().get("result") if r.status_code == 200 else None
        if j: _c[k] = (j["latitude"], j["longitude"]); return _c[k]
    except Exception: pass
    return None

def distance_miles(a, b):
    p, q = _oc(a), _oc(b)
    if not p or not q: return None
    (la1, lo1), (la2, lo2) = [(math.radians(x), math.radians(y)) for x, y in (p, q)]
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return round(3958.8 * 2 * math.asin(math.sqrt(h)), 1)

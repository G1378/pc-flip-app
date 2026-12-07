import re
from .extract import extract
from .catalogue import canon, RAM_T, SSD_T, HDD_T, PSU_T, sz
from .profit import calc, Settings
from . import db, geo

def comps(): return {r["key"]: r for r in db.q("SELECT * FROM components")}
def _floor(v, t): c = [x for x in t if x <= v]; return c[-1] if c else None
def _near(v, t): return min(t, key=lambda x: abs(x - v))

def analyse(d, s, C):
    hw = extract(d["text"]); parts = []
    def add(label, found, key, generic=None, note=""):
        row = C.get(canon(key)) if key else None
        if found and row and row["price"] is not None:
            parts.append(dict(label=label, name=row["name"], value=row["price"], source=row["source"] + note, n=row["n"], postage=row["postage"], assumed=False))
        elif found and row:
            parts.append(dict(label=label, name=row["name"], value=0, source="not priced yet", n=0, postage=row["postage"], assumed=False))
        elif found:
            parts.append(dict(label=label, name=found, value=0, source="not in catalogue", n=0, postage=4, assumed=False))
        elif generic is not None:
            parts.append(dict(label=label, name="not identified", value=generic, source="assumed generic value", n=0, postage=4, assumed=True))
        else:
            parts.append(dict(label=label, name="not identified", value=0, source="not identified", n=0, postage=0, assumed=False))
    add("GPU", hw["gpu"], hw["gpu"]); add("CPU", hw["cpu"], hw["cpu"])
    t = _floor(hw["ram_gb"], RAM_T) if hw["ram_gb"] else None
    if t:
        nm = f"{t}GB {hw['ram_gen'] or 'DDR4'} RAM"; add("RAM", nm, nm, note="" if hw["ram_gen"] else " (DDR4 assumed)")
    else: add("RAM", None, None, s["generic_ram"])
    n0 = len(parts)
    for st in hw["storage"] or []:
        m = re.match(r"(\d+)(GB|TB) (SSD|HDD|NVME)", st)
        kind = "HDD" if m[3] == "HDD" else "SSD"
        tt = _near(int(m[1]) * (1000 if m[2] == "TB" else 1), SSD_T if kind == "SSD" else HDD_T)
        nm = f"{sz(tt)} {kind}"; add("Storage", nm, nm)
    if len(parts) == n0: add("Storage", None, None, s["generic_storage"])
    w = hw["psu_w"]; t = _floor(w, PSU_T) if w else None
    if t: add("PSU", f"{t}W PSU", f"{t}W PSU")
    elif w: add("PSU", f"{w}W PSU", None)
    else: add("PSU", None, None, s["generic_psu"])
    if hw["motherboard"]: nm = f"{hw['motherboard']} MOTHERBOARD"; add("Motherboard", nm, nm)
    else: add("Motherboard", None, None, s["generic_mobo"])
    gross = sum(p["value"] for p in parts)
    purchase = d["price"] + (d.get("shipping") or 0)
    st = Settings(fee_rate=s["fee_pct"] / 100, fee_fixed=s["fee_fixed"], postage=sum(p["postage"] for p in parts), testing=s["testing"],
                  risk=s["risk_pct"] / 100, min_profit=s["min_profit"], min_roi=s["min_roi_pct"] / 100)
    good = sum(p["value"] for p in parts if not p["assumed"] and p["n"] >= s["min_listings"])
    dist = geo.distance_miles(s["postcode"], d.get("location") or "") if d.get("collection_only") and s["postcode"] else None
    return {**{k: d.get(k) for k in ("id", "title", "price", "shipping", "collection_only", "url", "image", "location", "created")},
            "hardware": hw, "parts": parts, "profit": calc(purchase, gross, st), "confidence": round(good / gross, 2) if gross else 0,
            "distance": dist, "too_far": dist is not None and s["max_distance"] > 0 and dist > s["max_distance"],
            "note": "Part values are asking-price estimates (less a discount), not verified sold prices."}

import re
from .extract import extract_listing
from .catalogue import canon, RAM_T, SSD_T, HDD_T, PSU_T, VARIANTS, sz
from .profit import calc, Settings
from . import db, geo, pricing

def comps(): return {r["key"]: r for r in db.q("SELECT * FROM components")}
def _floor(v, t): c = [x for x in t if x <= v]; return c[-1] if c else None
def _near(v, t): return min(t, key=lambda x: abs(x - v))
def _val(C, n): r = C.get(canon(n)); return r["price"] if r and r["price"] is not None else 1e9

def gpu_name(g, vram, C):
    if g not in VARIANTS: return g, ""
    if vram in VARIANTS[g]: return f"{g} {vram}GB", ""
    return min((f"{g} {v}GB" for v in VARIANTS[g]), key=lambda n: _val(C, n)), " (VRAM not stated; lowest variant used)"

def pick(cands, nameof, C):
    if len(cands) <= 1: return (cands or [None])[0], ""
    return min(cands, key=lambda c: _val(C, nameof(c))), f" (ambiguous: {' / '.join(cands[:3])}; lowest used)"

def analyse(d, s, C):
    hw = extract_listing(d); ev = hw["evidence"]; parts = []
    def add(label, found, key, generic=None, note="", e=None):
        row = C.get(canon(key)) if key else None
        base = dict(label=label, evidence=e, n=0, assumed=False, conf=None, flag=None, pending=False)
        if found and row and row["price"] is not None: parts.append({**base, "name": row["name"], "value": row["price"], "source": row["source"] + note, "n": row["n"], "postage": row["postage"],
                                                                      "conf": pricing.conf(row, s["spot_recheck_days"]), "flag": row.get("flag"), "pending": row.get("pending") is not None})
        elif found and row: parts.append({**base, "name": row["name"], "value": 0, "source": "not priced yet", "postage": row["postage"]})
        elif found: parts.append({**base, "name": found, "value": 0, "source": "not in catalogue", "postage": 4})
        elif generic is not None: parts.append({**base, "name": "not identified", "value": generic, "source": "assumed generic value", "postage": 4, "assumed": True})
        else: parts.append({**base, "name": "not identified", "value": 0, "source": "not identified", "postage": 0})
    def none(label, why): parts.append(dict(label=label, name="none", value=0, source=why, n=0, postage=0, assumed=False, evidence=None, conf=None, flag=None, pending=False))
    if hw["gpu"]:
        nm = lambda c: gpu_name(c, hw["gpu_vram"] if c == hw["gpu"] else None, C)[0]
        g, note = pick(hw["gpu_all"], nm, C); name, n2 = gpu_name(g, hw["gpu_vram"] if g == hw["gpu"] else None, C)
        add("GPU", name, name, note=note + n2, e=ev.get("gpu"))
    elif hw["no_gpu"]: none("GPU", "listing says no dedicated GPU")
    else: add("GPU", None, None)
    c, note = pick(hw["cpu_all"], lambda x: x, C); add("CPU", c, c, note=note, e=ev.get("cpu"))
    t = _floor(hw["ram_gb"], RAM_T) if hw["ram_gb"] else None
    if t: nm = f"{t}GB {hw['ram_gen'] or 'DDR4'} RAM"; add("RAM", nm, nm, note="" if hw["ram_gen"] else " (DDR4 assumed)", e=ev.get("ram_gb"))
    else: add("RAM", None, None, s["generic_ram"])
    n0 = len(parts)
    for st in hw["storage"] or []:
        m = re.match(r"(\d+)(GB|TB) (SSD|HDD|NVME)", st); kind = "HDD" if m[3] == "HDD" else "SSD"
        nm = f"{sz(_near(int(m[1]) * (1000 if m[2] == 'TB' else 1), SSD_T if kind == 'SSD' else HDD_T))} {kind}"; add("Storage", nm, nm, e=ev.get("storage"))
    if len(parts) == n0:
        if hw["no_storage"]: none("Storage", "listing says no storage")
        else: add("Storage", None, None, s["generic_storage"])
    w = hw["psu_w"]; t = _floor(w, PSU_T) if w else None
    if t: add("PSU", f"{t}W PSU", f"{t}W PSU", e=ev.get("psu_w"))
    elif w: add("PSU", f"{w}W PSU", None, e=ev.get("psu_w"))
    elif hw["no_psu"]: none("PSU", "listing says no PSU")
    else: add("PSU", None, None, s["generic_psu"])
    if hw["motherboard"]: nm = f"{hw['motherboard']} MOTHERBOARD"; add("Motherboard", nm, nm, e=ev.get("motherboard"))
    else: add("Motherboard", None, None, s["generic_mobo"])
    gross = sum(p["value"] for p in parts)
    purchase = d["price"] + (d.get("shipping") or 0)
    st = Settings(fee_rate=s["fee_pct"] / 100, fee_fixed=s["fee_fixed"], postage=sum(p["postage"] for p in parts), testing=s["testing"],
                  risk=s["risk_pct"] / 100, min_profit=s["min_profit"], min_roi=s["min_roi_pct"] / 100)
    good = sum(p["value"] for p in parts if not p["assumed"] and p["n"] >= s["min_listings"] and "ambiguous" not in p["source"] and "not stated" not in p["source"])
    unc = sum(p["value"] for p in parts if p["assumed"] or "ambiguous" in p["source"] or "not stated" in p["source"]
              or (p["conf"] is not None and (p["conf"] < s["spot_min_conf"] or p["flag"] or p["pending"])))
    dist = geo.distance_miles(s["postcode"], d.get("location") or "") if d.get("collection_only") and s["postcode"] else None
    return {**{k: d.get(k) for k in ("id", "title", "price", "shipping", "collection_only", "url", "image", "location", "created")},
            "hardware": hw, "uncertain_pct": round(100 * unc / gross) if gross else 0, "parts": parts, "profit": calc(purchase, gross, st), "confidence": round(good / gross, 2) if gross else 0,
            "distance": dist, "too_far": dist is not None and s["max_distance"] > 0 and dist > s["max_distance"],
            "note": "Part values are asking-price estimates (less a discount), not verified sold prices."}

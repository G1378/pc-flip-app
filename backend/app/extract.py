import re
from .catalogue import CHIPSETS
P = {
 "gpu": r"\b((?:RTX|GTX|GT)\s?\d{3,4}(?:\s?(?:Ti\s?Super|Super|Ti))?|RX\s?\d{3,4}(?:\s?(?:XTX|XT|GRE))?|Arc\s?A\d{3})\b",
 "cpu": r"\b(Ryzen\s?[3579]\s?\d{4}(?:X3D|XT|X|GT|G)?|(?:Core\s?)?i[3579][- ]?\d{4,5}[A-Z]{0,2})\b",
 "ram": r"\b(\d{1,3})\s?GB\s?(?:of\s)?(?:(DDR[345])\b)?",
 "psu": r"\b(\d{3,4})\s?W(?:att)?\b",
}
FIELDS = ("gpu", "cpu", "ram_gb", "ram_gen", "storage", "psu_w", "motherboard")
# Sentences about upgrades/options describe things that are NOT in the PC being sold.
HYPO = re.compile(r"[^.!?\n]*\b(?:upgrad\w*|compatible|supports?|will fit|suitable for|optional|extra|add(?:ed)? (?:£|a |an )|available (?:with|for|in)|can be (?:fitted|added|changed)|ask (?:for|about)|other specs?|similar|alternatively)\b[^.!?\n]*[.!?\n]?", re.I)
def _norm(s): return re.sub(r"\s+", " ", s.strip()).upper().replace("-", " ")
def _uniq(p, t):
    out = []
    for m in re.finditer(p, t, re.I):
        n = _norm(m.group(1))
        if n not in out: out.append(n)
    return out

def _scan(t):
    o = {k: None for k in FIELDS}
    o["gpu_all"], o["cpu_all"] = _uniq(P["gpu"], t), _uniq(P["cpu"], t)
    o["gpu"], o["cpu"] = (o["gpu_all"] or [None])[0], (o["cpu_all"] or [None])[0]
    for m in re.finditer(P["ram"], t, re.I):
        n = int(m.group(1))
        if n in (4, 8, 16, 32, 64, 128) and (m.group(2) or "ram" in t[m.end():m.end() + 8].lower()):
            o["ram_gb"], o["ram_gen"] = n, (m.group(2) or "").upper() or None; break
    if not o["ram_gb"] and (m := re.search(r"(DDR[345])\W{0,3}(\d{1,3})\s?GB", t, re.I)) and int(m.group(2)) in (4, 8, 16, 32, 64, 128):
        o["ram_gb"], o["ram_gen"] = int(m.group(2)), m.group(1).upper()
    if m := re.search(P["psu"], t, re.I): o["psu_w"] = int(m.group(1))
    st = re.findall(r"\b(\d{3,4}\s?GB|\d\s?TB)\s?(NVME|SSD|HDD)\b", t, re.I)
    st += [(b, a) for a, b in re.findall(r"\b(NVME|SSD|HDD)\W{0,3}(\d{3,4}\s?GB|\d\s?TB)\b", t, re.I)]
    if st: o["storage"] = list(dict.fromkeys(f"{a.upper().replace(' ', '')} {b.upper()}" for a, b in st))
    if m := re.search(r"\b(" + "|".join(CHIPSETS) + r")\b", t, re.I): o["motherboard"] = m.group(1).upper()
    o["no_gpu"] = bool(re.search(r"\b(?:no|without|missing)\s(?:dedicated\s)?(?:gpu|graphics(?:\scard)?)\b|\b(?:integrated|onboard)\sgraphics\b|\bgpu\snot\sincluded\b|\bbarebones?\b", t, re.I))
    o["no_storage"] = bool(re.search(r"\b(?:no|without)\s(?:ssd|hdd|hard\s?drive|storage|drive)\b|\b(?:ssd|hdd|storage)\snot\sincluded\b", t, re.I))
    o["no_psu"] = bool(re.search(r"\b(?:no|without)\s(?:psu|power\ssupply)\b|\bpsu\snot\sincluded\b", t, re.I))
    return o

def _aspects_text(a):
    """Turn eBay item specifics into canonical phrases the scanner understands."""
    ln = []; size = typ = ""
    for k, v in a.items():
        k = k.lower(); v = str(v)
        if "graphic" in k or "gpu" in k or "video" in k: ln.append(v)
        elif "process" in k or "cpu" in k: ln.append(v)
        elif k in ("ram size", "memory", "memory size", "installed memory"): size = v
        elif k in ("memory type", "ram type"): typ = v
        elif "ssd capacity" in k: ln.append(f"SSD {v}")
        elif "hard drive capacity" in k or "hdd capacity" in k: ln.append(f"HDD {v}")
        elif "power supply" in k or "psu" in k: ln.append(f"{v} PSU")
        elif "motherboard" in k: ln.append(v)
    if size: ln.append(f"{size} {typ} RAM")
    return ". ".join(ln)

def _vram(g, texts):
    core = r"[\s-]?".join(map(re.escape, g.split()))
    for t in texts:
        for pat in (core + r"\W{0,3}(\d{1,2})\s?GB(?!\s?(?:DDR|RAM|SSD|HDD|NVME|MEMORY|STORAGE))", r"(?<!\d)(\d{1,2})\s?GB\W{0,3}" + core):
            if m := re.search(pat, t, re.I): return int(m.group(1))

def extract_listing(d: dict) -> dict:
    """Title first, then item specifics, then description (with upgrade/option sentences removed). Records where each value came from."""
    title, spec = d.get("title", ""), _aspects_text(d.get("aspects") or {})
    desc = HYPO.sub(" ", d["desc"] if d.get("desc") is not None else d.get("text", ""))
    srcs = [("title", _scan(title)), ("specs", _scan(spec)), ("description", _scan(desc))]
    out, ev = {k: None for k in FIELDS}, {}
    for name, h in srcs:
        for k in FIELDS:
            if out[k] is None and h[k]: out[k], ev[k] = h[k], name
    for k in ("gpu", "cpu"): out[k + "_all"] = next((h[k + "_all"] for _, h in srcs if h[k + "_all"]), [])
    for k in ("no_gpu", "no_storage", "no_psu"): out[k] = any(h[k] for _, h in srcs)
    out["gpu_vram"] = _vram(out["gpu"], [title, spec, desc]) if out["gpu"] else None
    out["evidence"] = ev
    out["unidentified"] = [k for k in ("gpu", "cpu", "ram_gb", "storage", "psu_w", "motherboard") if not out[k]]
    return out

def extract(text: str) -> dict:
    return extract_listing({"title": text, "desc": ""})

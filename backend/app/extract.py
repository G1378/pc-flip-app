import re
from .catalogue import CHIPSETS
P = {
 "gpu": r"\b((?:RTX|GTX|GT)\s?\d{3,4}(?:\s?(?:Ti\s?Super|Super|Ti))?|RX\s?\d{3,4}(?:\s?(?:XTX|XT|GRE))?|Arc\s?A\d{3})\b",
 "cpu": r"\b(Ryzen\s?[3579]\s?\d{4}(?:X3D|XT|X|GT|G)?|(?:Core\s?)?i[3579][- ]?\d{4,5}[A-Z]{0,2})\b",
 "ram": r"\b(\d{1,3})\s?GB\s?(?:of\s)?(?:(DDR[345])\b)?",
 "psu": r"\b(\d{3,4})\s?W(?:att)?\b",
}
def _norm(s): return re.sub(r"\s+", " ", s.strip()).upper().replace("-", " ")

def extract(text: str) -> dict:
    """Regex extraction. Anything not found stays None and is flagged; nothing is guessed."""
    out = {k: None for k in ("gpu", "cpu", "ram_gb", "ram_gen", "storage", "psu_w", "motherboard", "case", "cooler")}
    if m := re.search(P["gpu"], text, re.I): out["gpu"] = _norm(m.group(1))
    if m := re.search(P["cpu"], text, re.I): out["cpu"] = _norm(m.group(1))
    for m in re.finditer(P["ram"], text, re.I):
        n = int(m.group(1))
        if n in (4, 8, 16, 32, 64, 128) and (m.group(2) or "ram" in text[m.end():m.end() + 8].lower()):
            out["ram_gb"], out["ram_gen"] = n, (m.group(2) or "").upper() or None; break
    if not out["ram_gb"] and (m := re.search(r"(DDR[345])\W{0,3}(\d{1,3})\s?GB", text, re.I)) and int(m.group(2)) in (4, 8, 16, 32, 64, 128):
        out["ram_gb"], out["ram_gen"] = int(m.group(2)), m.group(1).upper()
    if m := re.search(P["psu"], text, re.I): out["psu_w"] = int(m.group(1))
    st = [(a, b) for a, b in re.findall(r"\b(\d{3,4}\s?GB|\d\s?TB)\s?(NVME|SSD|HDD)\b", text, re.I)]
    st += [(b, a) for a, b in re.findall(r"\b(NVME|SSD|HDD)\W{0,3}(\d{3,4}\s?GB|\d\s?TB)\b", text, re.I)]
    if st: out["storage"] = list(dict.fromkeys(f"{a.upper().replace(' ', '')} {b.upper()}" for a, b in st))
    if m := re.search(r"\b(" + "|".join(CHIPSETS) + r")\b", text, re.I): out["motherboard"] = m.group(1).upper()
    out["unidentified"] = [k for k in ("gpu", "cpu", "ram_gb", "storage", "psu_w", "motherboard") if not out[k]]
    return out

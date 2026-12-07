import re, time, statistics
from . import db
EXC = re.compile(r"faulty|spares|repair|broken|for parts|not working|dead|damaged|box only|empty box|laptop|notebook|job lot|water ?block|backplate|fan only|heatsink|bracket|riser|mining rig|bundle|combo|cable", re.I)
MULTI = re.compile(r"\b(2x|x2|4x|x4|pair)\b", re.I)

def title_ok(cat, name, title):
    t = title.lower(); n = name.lower()
    if cat in ("GPU", "CPU"):
        core = r"[\s-]?".join(re.escape(x) for x in n.split())
        tail = r"(?!\s?(?:ti|super|xt|xtx|gre)\b)(?![a-z0-9])" if cat == "GPU" else r"(?![a-z0-9])"
        return bool(re.search(r"(?<![a-z0-9])" + core + tail, t))
    if cat == "RAM":
        g, gen = re.match(r"(\d+)gb (ddr\d)", n).groups()
        return bool(re.search(rf"(?<!\d){g}\s?gb", t)) and gen in t
    if cat in ("SSD", "HDD"):
        m = re.match(r"(\d+)(gb|tb)", n)
        kind = r"ssd|nvme|m\.2" if cat == "SSD" else r"hdd|hard (?:disk|drive)"
        return bool(re.search(rf"(?<!\d){m[1]}\s?{m[2]}", t)) and bool(re.search(kind, t))
    if cat == "PSU":
        w = re.match(r"(\d+)w", n)[1]
        return bool(re.search(rf"(?<!\d){w}\s?w", t)) and bool(re.search(r"psu|power supply", t))
    if cat == "MOBO":
        return n.split()[0] in re.findall(r"[a-z]\d{2,3}", t) and bool(re.search(r"motherboard|mainboard|mobo", t))
    return False

def estimate(prices, discount, min_n):
    """Asking-price estimate: drop the cheapest 10%, median of the cheaper half, minus asking-vs-sold discount."""
    s = sorted(p for p in prices if p > 0)
    if not s: return None
    s = s[len(s) // 10:]; s = s[:max(3, len(s) // 2)]
    v = statistics.median(s) * (1 - discount)
    return round(v * (0.85 if len(prices) < min_n else 1), 2)

def refresh(c, client, s):
    if c["manual"]: return
    try:
        items = client.search(c["query"], limit=50)
        ok = [i["price"] for i in items if title_ok(c["cat"], c["name"], i["title"]) and not EXC.search(i["title"])
              and not (c["cat"] in ("GPU", "CPU") and MULTI.search(i["title"]))]
        v = estimate(ok, s["ask_discount_pct"] / 100, int(s["min_listings"]))
        db.q("UPDATE components SET price=?,n=?,source=?,updated=? WHERE id=?",
             (v, len(ok), "asking-price estimate" if v else "no listings found", time.time(), c["id"]))
    except Exception:
        db.q("UPDATE components SET updated=? WHERE id=?", (time.time() - c["interval_days"] * 86400 + 3 * 3600, c["id"]))
        raise

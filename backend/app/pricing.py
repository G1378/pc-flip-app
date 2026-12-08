import re, time, statistics
from . import db
EXC = re.compile(r"faulty|spares|repair|broken|for parts|not working|dead|damaged|box only|empty box|laptop|notebook|job lot|water ?block|backplate|fan only|heatsink|bracket|riser|mining rig|bundle|combo|cable", re.I)
MULTI = re.compile(r"\b(2x|x2|4x|x4|pair)\b", re.I)

def title_ok(cat, name, title):
    t = title.lower(); n = name.lower()
    if cat == "GPU" and (v := re.match(r"(.+) (\d+)gb$", n)):
        core = r"[\s-]?".join(re.escape(x) for x in v[1].split()); tail = r"(?!\s?(?:ti|super|xt|xtx|gre)\b)"
        return bool(re.search(rf"(?<![a-z0-9]){core}{tail}\W{{0,3}}{v[2]}\s?gb|(?<!\d){v[2]}\s?gb\W{{0,3}}{core}{tail}(?![a-z0-9])", t))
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

def set_price(c, prices, s, force=False):
    """Store a new estimate. A move of more than 40% waits for approval instead of replacing the old price."""
    v = estimate(prices, s["ask_discount_pct"] / 100, int(s["min_listings"])); old = c["price"]; now = time.time()
    hold = bool(v and old and not force and abs(v - old) / old > 0.4)
    src = "asking-price estimate" if v else "no listings found"
    if hold: db.q("UPDATE components SET pending=?,n=?,updated=? WHERE id=?", (v, len(prices), now, c["id"]))
    else: db.q("UPDATE components SET price=?,pending=NULL,n=?,source=?,updated=? WHERE id=?", (v, len(prices), src, now, c["id"]))
    if v: db.q("INSERT INTO history VALUES(?,?,?,?)", (c["id"], now, v, len(prices)))

def refresh(c, client, s):
    if c["manual"]: return
    try:
        bad = {r["item_id"] for r in db.q("SELECT item_id FROM excluded")}
        ok = [i for i in client.search(c["query"], limit=50) if i["id"] not in bad and not i["variation"] and title_ok(c["cat"], c["name"], i["title"])
              and not EXC.search(i["title"]) and not (c["cat"] in ("GPU", "CPU") and MULTI.search(i["title"]))]
        db.q("DELETE FROM evidence WHERE cid=?", (c["id"],))
        db.many("INSERT INTO evidence VALUES(?,?,?,?,?)", [(c["id"], i["id"], i["title"][:120], i["price"], i["url"]) for i in ok])
        set_price(c, [i["price"] for i in ok], s)
    except Exception:
        db.q("UPDATE components SET updated=? WHERE id=?", (time.time() - c["interval_days"] * 86400 + 3 * 3600, c["id"]))
        raise

import re, time, statistics
from datetime import datetime
from . import db
from .catalogue import LADDERS

# --- strict keyword filtering: a listing must be the actual part, in used working condition -----------------------------
EXC = re.compile(r"faulty|spares|repair|broken|for parts|not working|\bdead\b|damaged|box only|empty box|\bbox\b(?! ?(?:and|with|\+))|laptop|notebook|job lot|water ?block|backplate|fan only|heatsink|bracket|riser|mining rig|bundle|combo|cable|"
                 r"untested|unchecked|see photos|read (?:the )?desc\w*|artifact\w*|no post|no display|no video|not post\w*|scrap|gutted|water damage|as is|for spares|sticker|poster|keyring|keychain|ornament|manual only|shroud|\bkit\b(?!.*ddr)|\blot of\b", re.I)
CAT_EXC = {k: re.compile(v, re.I) for k, v in {
 "GPU": r"\b(ryzen|ssd|ram|cpu|processor|computer|prebuilt|pre-built|rig|workstation|tower|gaming pc|desktop pc)\b|\bi[3579][- ]?\d{4,5}\w*\b|cooler|\bfans?\b|thermal|paste|\b2x\b|\bx2\b|\bpair\b",
 "CPU": r"\b(gtx|rtx|ssd|ram|motherboard|mobo|computer|prebuilt|pre-built|rig|tower|gaming pc|desktop pc)\b|\brx ?\d{3,4}\b|cooler|\bfans?\b|paste|\bbent\b|\b2x\b|\bx2\b|\bpair\b",
 "RAM": r"\b(sodimm|so-dimm|server|ecc|registered|reg|fb-?dimm)\b",
 "SSD": r"\b(external|enclosure|caddy|usb|portable|server|sas|enterprise|passport|elements)\b",
 "HDD": r"\b(external|enclosure|caddy|usb|portable|server|sas|enterprise|passport|elements)\b",
 "PSU": r"\b(adapter|adaptor|charger|server|fan|bracket)\b",
 "MOBO": r"\b(cpu|ram|shield|backplate)\b"}.items()}
PROD = {"GPU": re.compile(r"graphics|gpu|video card|geforce|radeon|nvidia|\bamd\b|msi|asus|gigabyte|evga|zotac|palit|gainward|sapphire|powercolor|xfx|asrock|inno3d|pny|colorful|galax|founders|\bfe\b|\boc\b|gaming|ventus|windforce|twin edge|dual|trio|tuf|strix|rog|eagle|aorus|hellhound|pulse|nitro|phantom|challenger|\barc\b|intel", re.I),
        "CPU": re.compile(r"intel|amd|ryzen|core|processor|cpu|socket|am4|am5|lga", re.I)}

def strict_ok(cat, title):
    return not EXC.search(title) and not CAT_EXC[cat].search(title) and (cat not in PROD or bool(PROD[cat].search(title)))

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

# --- estimate and confidence -------------------------------------------------------------------------------------------
def _clean(prices):
    """Drop junk: far from the middle, or a price well above all the rest (anomalous high)."""
    s = sorted(p for p in prices if p > 0)
    if not s: return []
    med = statistics.median(s); s = [p for p in s if 0.5 * med <= p <= 2 * med]
    if len(s) >= 4:
        keep = []
        for i, p in enumerate(s):
            rest = s[:i] + s[i + 1:]; m = statistics.median(rest)
            iqr = rest[round(.75 * (len(rest) - 1))] - rest[round(.25 * (len(rest) - 1))]
            if p <= max(1.3 * m, m + 3 * iqr): keep.append(p)
        s = keep or s
    return s

def estimate(prices, discount, min_n, pct=25):
    """Low percentile of strictly matched asking prices (default 25th), minus the asking-vs-sold discount."""
    s = _clean(prices)
    if not s: return None
    return round(s[round(pct / 100 * (len(s) - 1))] * (1 - discount) * (0.85 if len(s) < min_n else 1), 2)

def cbase(prices):
    """0-70: how many comparable listings, and how tightly their prices agree."""
    s = _clean(prices)
    if not s: return 0
    n = min(len(s) / 10, 1) * 40
    if len(s) < 3: return round(n)
    spread = (s[round(.75 * (len(s) - 1))] - s[round(.25 * (len(s) - 1))]) / statistics.median(s)
    return round(n + (1 - min(spread / 0.5, 1)) * 30)

def conf(r, recheck=30):
    """0-100 confidence: evidence (70) + no ladder flag (15) + recently verified by you (15)."""
    if r["price"] is None: return 0
    if r.get("manual"): return 95
    c = (r.get("cbase") or 0) + (0 if r.get("flag") else 15)
    if r.get("verified_at") and time.time() - r["verified_at"] < recheck * 86400: c += 15
    return min(100, round(c))

def calibration(cat):
    """Learned from your confirmations: median of (your price / raw estimate) for the category, needs 3+."""
    r = [x["verified_price"] / x["raw"] for x in db.q("SELECT verified_price, raw FROM components WHERE cat=? AND verified_price>0 AND raw>0", (cat,))]
    return min(1.05, max(0.6, statistics.median(r))) if len(r) >= 3 else 1.0

def set_price(c, prices, s, force=False):
    """Store a new estimate. A big move waits for your approval: 15% if you verified it recently, otherwise 40%."""
    raw = estimate(prices, s["ask_discount_pct"] / 100, int(s["min_listings"]), s["price_percentile"]); now = time.time()
    v = round(raw * calibration(c["cat"]), 2) if raw else None
    fresh = bool(c.get("verified_at") and now - c["verified_at"] < s["spot_recheck_days"] * 86400)
    old = c["price"]; hold = bool(v and old and not force and abs(v - old) / old > (0.15 if fresh else 0.40))
    if hold: db.q("UPDATE components SET pending=?,n=?,updated=? WHERE id=?", (v, len(prices), now, c["id"]))
    else: db.q("UPDATE components SET price=?,pending=NULL,n=?,source=?,updated=?,raw=?,cbase=? WHERE id=?",
               (v, len(prices), "asking-price estimate" if v else "no listings found", now, raw, cbase(prices), c["id"]))
    if v: db.q("INSERT INTO history VALUES(?,?,?,?)", (c["id"], now, v, len(prices)))

def _age(i):
    try: return (time.time() - datetime.fromisoformat(i["created"].replace("Z", "+00:00")).timestamp()) / 86400
    except Exception: return 0

def refresh(c, client, s):
    if c["manual"]: return
    try:
        bad = {r["item_id"] for r in db.q("SELECT item_id FROM excluded")}
        ok = [i for i in client.search(c["query"], limit=100, condition="3000")
              if i["id"] not in bad and not i["variation"] and _age(i) <= s["max_listing_age_days"] and title_ok(c["cat"], c["name"], i["title"]) and strict_ok(c["cat"], i["title"])]
        db.q("DELETE FROM evidence WHERE cid=?", (c["id"],))
        kept = _clean([i["price"] for i in ok]); lo, hi = (min(kept), max(kept)) if kept else (0, 0)
        db.many("INSERT INTO evidence(cid,item_id,title,price,url,anomalous) VALUES(?,?,?,?,?,?)",
                [(c["id"], i["id"], i["title"][:120], i["price"], i["url"], int(not lo <= i["price"] <= hi)) for i in ok])
        set_price(c, [i["price"] for i in ok], s)
    except Exception:
        db.q("UPDATE components SET updated=? WHERE id=?", (time.time() - c["interval_days"] * 86400 + 3 * 3600, c["id"]))
        raise

def ladder_check(recheck=30):
    """Flag neighbouring models whose prices are inverted or whose step looks too big. Flags go to your spot-check list; prices are not changed."""
    rows = {r["name"]: r for r in db.q("SELECT name, price, verified_at FROM components WHERE price IS NOT NULL")}
    flags = {}; now = time.time()
    for names, lo in LADDERS:
        seq = [(n, rows[n]["price"]) for n in names if n in rows and rows[n]["price"]]
        for (a, pa), (b, pb) in zip(seq, seq[1:]):
            r = pb / pa
            msg = f"{b} £{pb:.0f} is cheaper than {a} £{pa:.0f}" if r < lo else f"{b} £{pb:.0f} vs {a} £{pa:.0f}: {r:.1f}x step looks too big" if r > 2.6 else None
            for n in ((a, b) if msg else ()):
                if not (rows[n]["verified_at"] and now - rows[n]["verified_at"] < recheck * 86400): flags.setdefault(n, set()).add(msg)
    db.q("UPDATE components SET flag=NULL")
    db.many("UPDATE components SET flag=? WHERE name=?", [("; ".join(sorted(m))[:240], n) for n, m in flags.items()])

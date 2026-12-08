import time, random
from . import db
from .pricing import conf

def current(s):
    """Spot-check list: flagged and low-confidence prices always, plus a fixed random sample per period."""
    now = time.time(); rc = s["spot_recheck_days"]; rows = {r["id"]: r for r in db.q("SELECT * FROM components WHERE price IS NOT NULL")}
    fresh = lambda r: bool(r["verified_at"] and now - r["verified_at"] < rc * 86400)
    for r in rows.values(): r["conf"] = conf(r, rc)
    bad = sorted((r for r in rows.values() if not fresh(r) and (r["pending"] is not None or r["flag"] or r["conf"] < s["spot_min_conf"])),
                 key=lambda r: (r["pending"] is None, r["conf"]))[:int(s["spot_flagged_max"])]
    for r in bad: r["reason"] = "price change to approve" if r["pending"] is not None else "flagged: " + r["flag"] if r["flag"] else "low confidence"
    period = int(now / 86400 / max(1, s["spot_every_days"])); ids = {r["id"] for r in bad}
    picked = [x["cid"] for x in db.q("SELECT cid FROM spots WHERE period=?", (period,))]
    if not picked and s["spot_random"] > 0:
        pool = sorted(i for i, r in rows.items() if not fresh(r) and i not in ids)
        picked = random.Random(period).sample(pool, min(int(s["spot_random"]), len(pool)))
        db.many("INSERT INTO spots VALUES(?,?)", [(period, i) for i in picked])
    rnd = [rows[i] for i in picked if i in rows and i not in ids and not fresh(rows[i])]
    for r in rnd: r["reason"] = "random check"
    return bad + rnd

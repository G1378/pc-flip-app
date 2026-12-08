import json, os, time
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from . import updater, db, catalogue, analysis, jobs, pricing, spots

@asynccontextmanager
async def lifespan(app):
    db.init(); catalogue.seed()
    if not os.getenv("NO_JOBS"): jobs.start()
    yield

app = FastAPI(title="PC Flip", lifespan=lifespan)

@app.get("/api/status")
def status():
    t = db.q("SELECT COUNT(*) n, SUM(price IS NOT NULL) p FROM components")[0]
    return {"components": t["n"], "priced": t["p"] or 0, "review": db.q("SELECT COUNT(*) n FROM components WHERE pending IS NOT NULL")[0]["n"], "deals": db.q("SELECT COUNT(*) n FROM deals")[0]["n"], **jobs.state}

@app.get("/api/settings")
def get_settings(): return db.settings()

@app.put("/api/settings")
def put_settings(d: dict): return db.save_settings(d)

@app.get("/api/deals")
def deals(view: str = "new"):
    s = db.settings(); C = analysis.comps(); out = []
    where = "status IN ('saved','purchased')" if view == "saved" else "status='new'"
    for r in db.q(f"SELECT * FROM deals WHERE {where} ORDER BY first_seen DESC LIMIT 600"):
        a = analysis.analyse(json.loads(r["data"]), s, C); a["status"] = r["status"]; p = a["profit"]
        if view != "saved" and a["too_far"]: continue
        unc = a["uncertain_pct"] > s["max_unverified_pct"]
        if view == "new" and (not p["meets_targets"] or unc): continue
        if view == "unv" and (not p["meets_targets"] or not unc): continue
        if view == "near" and (p["meets_targets"] or p["profit"] <= 0.5 * s["min_profit"]): continue
        out.append(a)
    return sorted(out, key=lambda x: -x["profit"]["profit"])[:100]

@app.post("/api/deals/status")
def deal_status(id: str, status: str):
    if status in ("new", "saved", "dismissed", "purchased"): db.q("UPDATE deals SET status=? WHERE id=?", (status, id))
    return {"ok": True}

@app.get("/api/components")
def components(cat: str = "", q: str = ""):
    rc = db.settings()["spot_recheck_days"]
    return [{**r, "conf": pricing.conf(r, rc)} for r in db.q("SELECT * FROM components WHERE (?='' OR cat=?) AND name LIKE ? ORDER BY cat, name LIMIT 300", (cat, cat, f"%{q}%"))]

@app.get("/api/spots")
def get_spots(): return spots.current(db.settings())

@app.post("/api/components/{cid}/verify")
def verify(cid: int, d: dict):
    """Confirm the current price (no body price) or set the price you checked on eBay."""
    p = d.get("price")
    if p not in (None, ""): db.q("UPDATE components SET price=?, pending=NULL, source='verified by you', manual=0 WHERE id=?", (float(p), cid))
    db.q("UPDATE components SET verified_at=?, verified_price=price WHERE id=?", (time.time(), cid))
    pricing.ladder_check(db.settings()["spot_recheck_days"])
    return db.q("SELECT * FROM components WHERE id=?", (cid,))[0]

@app.put("/api/components/{cid}")
def edit_component(cid: int, d: dict):
    if d.get("approve"): db.q("UPDATE components SET price=pending, pending=NULL, updated=? WHERE id=? AND pending IS NOT NULL", (time.time(), cid))
    elif d.get("auto"): db.q("UPDATE components SET manual=0, updated=0 WHERE id=?", (cid,))
    elif d.get("price") not in (None, ""): db.q("UPDATE components SET price=?, manual=1, source='manual', updated=? WHERE id=?", (float(d["price"]), time.time(), cid))
    for k in ("interval_days", "postage"):
        if d.get(k) not in (None, ""): db.q(f"UPDATE components SET {k}=? WHERE id=?", (float(d[k]), cid))
    return db.q("SELECT * FROM components WHERE id=?", (cid,))[0]

@app.get("/api/components/{cid}/evidence")
def evidence(cid: int):
    return {"listings": db.q("SELECT item_id,title,price,url,anomalous FROM evidence WHERE cid=? ORDER BY price", (cid,)),
            "history": db.q("SELECT ts,price,n FROM history WHERE cid=? ORDER BY ts DESC LIMIT 6", (cid,))}

@app.post("/api/evidence/exclude")
def exclude(cid: int, item_id: str):
    """Mark a listing as wrong (different item, faulty, etc.). It is ignored from now on and the price is recalculated."""
    db.q("INSERT OR IGNORE INTO excluded VALUES(?)", (item_id,)); db.q("DELETE FROM evidence WHERE cid=? AND item_id=?", (cid, item_id))
    c = db.q("SELECT * FROM components WHERE id=?", (cid,))[0]
    pricing.set_price(c, [r["price"] for r in db.q("SELECT price FROM evidence WHERE cid=?", (cid,))], db.settings(), force=True)
    return evidence(cid)

@app.post("/api/components/{cid}/refresh")
def refresh_component(cid: int):
    from .ebay import EbayClient
    pricing.refresh(db.q("SELECT * FROM components WHERE id=?", (cid,))[0], EbayClient(), db.settings())
    return db.q("SELECT * FROM components WHERE id=?", (cid,))[0]

@app.get("/api/health")
def health(): return {"ok": True, "commit": updater.current()}

@app.get("/api/update/check")
def update_check(): return updater.status()

@app.post("/api/update/apply")
def update_apply(): return updater.apply()

app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[2] / "frontend", html=True), name="ui")

import json, os, time
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from . import updater, db, catalogue, analysis, jobs, pricing

@asynccontextmanager
async def lifespan(app):
    db.init(); catalogue.seed()
    if not os.getenv("NO_JOBS"): jobs.start()
    yield

app = FastAPI(title="PC Flip", lifespan=lifespan)

@app.get("/api/status")
def status():
    t = db.q("SELECT COUNT(*) n, SUM(price IS NOT NULL) p FROM components")[0]
    return {"components": t["n"], "priced": t["p"] or 0, "deals": db.q("SELECT COUNT(*) n FROM deals")[0]["n"], **jobs.state}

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
        if view == "new" and not p["meets_targets"]: continue
        if view == "near" and (p["meets_targets"] or p["profit"] <= 0.5 * s["min_profit"]): continue
        out.append(a)
    return sorted(out, key=lambda x: -x["profit"]["profit"])[:100]

@app.post("/api/deals/status")
def deal_status(id: str, status: str):
    if status in ("new", "saved", "dismissed", "purchased"): db.q("UPDATE deals SET status=? WHERE id=?", (status, id))
    return {"ok": True}

@app.get("/api/components")
def components(cat: str = "", q: str = ""):
    return db.q("SELECT * FROM components WHERE (?='' OR cat=?) AND name LIKE ? ORDER BY cat, name LIMIT 300", (cat, cat, f"%{q}%"))

@app.put("/api/components/{cid}")
def edit_component(cid: int, d: dict):
    if d.get("auto"): db.q("UPDATE components SET manual=0, updated=0 WHERE id=?", (cid,))
    elif d.get("price") not in (None, ""): db.q("UPDATE components SET price=?, manual=1, source='manual', updated=? WHERE id=?", (float(d["price"]), time.time(), cid))
    for k in ("interval_days", "postage"):
        if d.get(k) not in (None, ""): db.q(f"UPDATE components SET {k}=? WHERE id=?", (float(d[k]), cid))
    return db.q("SELECT * FROM components WHERE id=?", (cid,))[0]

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

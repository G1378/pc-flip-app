import json, time, logging, threading, httpx
from . import db, pricing, analysis
from .ebay import EbayClient
log = logging.getLogger("jobs")
state = {"last_search": 0, "last_error": None, "new_last": 0}

def ntfy(a, s):
    p = a["profit"]
    try:
        httpx.post(f"{s['ntfy_url'].rstrip('/')}/{s['ntfy_topic']}", timeout=15, headers={"Title": f"Deal: +GBP {p['profit']:.0f} profit", "Click": a["url"], "Priority": "high", "Tags": "moneybag"},
                   content=f"£{a['price']:.0f} → est. £{p['gross']:.0f} parts, {p['roi']*100:.0f}% ROI. {a['title'][:90]}".encode()).raise_for_status()
        return True
    except Exception as e: log.warning("ntfy failed: %s", e); return False

def notify_new(s):
    if not s["ntfy_topic"]: return
    C = analysis.comps()
    for r in db.q("SELECT * FROM deals WHERE status='new' AND notified=0 AND first_seen>? ORDER BY first_seen DESC LIMIT 200", (time.time() - 6 * 3600,)):
        a = analysis.analyse(json.loads(r["data"]), s, C)
        if a["profit"]["meets_targets"] and not a["too_far"] and ntfy(a, s):
            db.q("UPDATE deals SET notified=1 WHERE id=?", (r["id"],))

def search_cycle(client, s):
    new = 0
    for page in range(int(s["search_pages"])):
        items = client.search(s["search_query"], category="179", limit=50, offset=page * 50)
        for i in items:
            if i["variation"]:
                db.q("DELETE FROM deals WHERE id=? AND status='new'", (i["id"],)); continue
            if db.q("SELECT 1 FROM deals WHERE id=?", (i["id"],)): continue
            try: i.update(client.text(i))
            except Exception: i.update(aspects={}, desc="")
            db.q("INSERT INTO deals(id,data,first_seen) VALUES(?,?,?)", (i["id"], json.dumps(i), time.time())); new += 1
        if len(items) < 50: break
    state.update(last_search=time.time(), new_last=new); notify_new(s)

def refresh_due(client, s, limit=15):
    for c in db.q("SELECT * FROM components WHERE manual=0 AND updated + interval_days*86400 < ? ORDER BY updated LIMIT ?", (time.time(), limit)):
        try: pricing.refresh(c, client, s)
        except Exception as e: state["last_error"] = f"{c['name']}: {e}"[:200]
        time.sleep(1)

def loop():
    client = None
    while True:
        try:
            s = db.settings(); client = client or EbayClient()
            if time.time() - state["last_search"] >= s["search_minutes"] * 60: search_cycle(client, s)
            refresh_due(client, s); pricing.ladder_check(s['spot_recheck_days']); state["last_error"] = None if not state["last_error"] or "Error" not in state["last_error"] else state["last_error"]
        except Exception as e: state["last_error"] = str(e)[:200]; log.exception("job loop")
        time.sleep(60)

def start(): threading.Thread(target=loop, daemon=True).start()

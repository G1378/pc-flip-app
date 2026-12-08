import sqlite3, json, os, threading
PATH = os.getenv("DB_PATH", os.path.join(os.getenv("REPO_DIR", "/repo"), "data", "app.db"))
_l = threading.Lock()
SCHEMA = """CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS components(id INTEGER PRIMARY KEY, cat TEXT, name TEXT, key TEXT UNIQUE, query TEXT, price REAL,
  n INTEGER DEFAULT 0, source TEXT DEFAULT 'none', updated REAL DEFAULT 0, interval_days INTEGER, postage REAL, manual INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS evidence(cid INTEGER, item_id TEXT, title TEXT, price REAL, url TEXT);
CREATE INDEX IF NOT EXISTS ev_c ON evidence(cid);
CREATE TABLE IF NOT EXISTS history(cid INTEGER, ts REAL, price REAL, n INTEGER);
CREATE TABLE IF NOT EXISTS excluded(item_id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS spots(period INTEGER, cid INTEGER);
CREATE TABLE IF NOT EXISTS deals(id TEXT PRIMARY KEY, data TEXT, first_seen REAL, status TEXT DEFAULT 'new', notified INTEGER DEFAULT 0);"""
DEFAULTS = dict(min_profit=50, min_roi_pct=25, max_distance=50, postcode="", search_query="gaming pc", search_pages=2, search_minutes=10,
    fee_pct=0, fee_fixed=0, testing=10, risk_pct=0, ask_discount_pct=15, price_percentile=25, max_listing_age_days=21, spot_flagged_max=10, spot_random=3, spot_every_days=1, spot_recheck_days=30, spot_min_conf=60, max_unverified_pct=30, min_listings=5,
    generic_ram=15, generic_storage=10, generic_psu=15, generic_mobo=25, ntfy_url="https://ntfy.sh", ntfy_topic="")

def _conn():
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    c = sqlite3.connect(PATH, timeout=30); c.row_factory = sqlite3.Row; return c

def q(sql, a=()):
    with _l:
        c = _conn()
        try:
            r = c.execute(sql, a); rows = [dict(x) for x in r.fetchall()] if r.description else []
            c.commit(); return rows
        finally: c.close()

def init():
    with _l:
        c = _conn(); c.executescript(SCHEMA)
        for col in ("pending REAL", "raw REAL", "cbase REAL", "flag TEXT", "verified_at REAL", "verified_price REAL"):
            try: c.execute("ALTER TABLE components ADD COLUMN " + col)
            except sqlite3.OperationalError: pass
        try: c.execute("ALTER TABLE evidence ADD COLUMN anomalous INTEGER DEFAULT 0")
        except sqlite3.OperationalError: pass
        c.execute("UPDATE components SET updated=0 WHERE cbase IS NULL AND manual=0")  # prices from before confidence existed: re-price them
        c.commit(); c.close()

def settings():
    s = dict(DEFAULTS)
    for r in q("SELECT k,v FROM settings"):
        if r["k"] in s: s[r["k"]] = json.loads(r["v"])
    return s

def save_settings(d):
    for k, v in d.items():
        if k not in DEFAULTS: continue
        try: v = str(v).strip() if isinstance(DEFAULTS[k], str) else float(v)
        except (TypeError, ValueError): continue
        q("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, json.dumps(v)))
    return settings()

def many(sql, rows):
    with _l:
        c = _conn()
        try: c.executemany(sql, rows); c.commit()
        finally: c.close()

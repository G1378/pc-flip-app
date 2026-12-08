import os
os.environ["NO_JOBS"] = "1"
from fastapi.testclient import TestClient
from app import pricing, analysis, db, extract as ex
from app.catalogue import canon
from app.profit import calc, Settings

def test_extract():
    h = ex.extract("Gaming PC Ryzen 5 5600X RTX 3060 16GB DDR4 SSD 500GB 650W B450 motherboard")
    assert (h["gpu"], h["cpu"], h["ram_gb"], h["psu_w"], h["motherboard"]) == ("RTX 3060", "RYZEN 5 5600X", 16, 650, "B450")
    assert h["storage"] == ["500GB SSD"] and ex.extract("Gaming PC")["gpu"] is None

def test_listing_extraction():
    d = {"title": "Gaming PC RTX 3060", "aspects": {"Processor": "AMD Ryzen 5 5600X", "RAM Size": "16 GB", "Memory Type": "DDR4", "SSD Capacity": "500 GB"},
         "desc": "Can be upgraded to RTX 3080. 2 year warranty."}
    h = ex.extract_listing(d)
    assert h["gpu_all"] == ["RTX 3060"] and h["cpu"] == "RYZEN 5 5600X" and (h["ram_gb"], h["ram_gen"]) == (16, "DDR4")
    assert h["storage"] == ["500GB SSD"] and h["evidence"]["cpu"] == "specs"
    assert ex.extract_listing({"title": "PC i5 12400F RTX 3060 12GB", "desc": ""})["gpu_vram"] == 12
    assert ex.extract_listing({"title": "Office PC i5 12400F no GPU", "desc": ""})["no_gpu"]

def test_variants_and_ambiguity():
    row = lambda n, p: dict(name=n, price=p, source="asking-price estimate", n=10, postage=5)
    C = {canon("RTX 3060 12GB"): row("RTX 3060 12GB", 200), canon("RTX 3060 8GB"): row("RTX 3060 8GB", 150),
         canon("RTX 3070"): row("RTX 3070", 250), canon("RTX 3080"): row("RTX 3080", 350)}
    S = dict(db.DEFAULTS)
    a = analysis.analyse({"id": "1", "title": "PC RTX 3060 12GB", "price": 100, "desc": ""}, S, C)
    assert a["parts"][0]["name"] == "RTX 3060 12GB" and a["parts"][0]["value"] == 200
    a = analysis.analyse({"id": "2", "title": "PC RTX 3060", "price": 100, "desc": ""}, S, C)
    assert a["parts"][0]["value"] == 150 and "not stated" in a["parts"][0]["source"]
    a = analysis.analyse({"id": "3", "title": "PC RTX 3070 or RTX 3080", "price": 100, "desc": ""}, S, C)
    assert a["parts"][0]["value"] == 250 and "ambiguous" in a["parts"][0]["source"]

def test_variation_filter():
    from app.ebay import is_variation
    assert is_variation({"title": "PC", "itemGroupType": "SELLER_DEFINED_VARIATIONS"}) and is_variation({"title": "Gaming PC choose your spec"})
    assert not is_variation({"title": "Gaming PC RTX 3060"})
    assert pricing.title_ok("GPU", "RTX 3060 12GB", "MSI RTX 3060 12GB") and not pricing.title_ok("GPU", "RTX 3060 12GB", "RTX 3060 8GB")

def test_title_ok():
    assert pricing.title_ok("GPU", "RTX 3060", "MSI RTX 3060 12GB")
    assert not pricing.title_ok("GPU", "RTX 3060", "RTX 3060 Ti 8GB")
    assert pricing.title_ok("CPU", "i5 12400F", "Intel Core i5-12400F")
    assert not pricing.title_ok("CPU", "Ryzen 5 5600", "Ryzen 5 5600X")
    assert pricing.title_ok("RAM", "16GB DDR4 RAM", "Corsair 16GB (2x8GB) DDR4 3200")

def test_estimate():
    assert pricing.estimate([100] * 10, 0.1, 5) == 90 and pricing.estimate([100], 0.1, 5) == 76.5

def test_analyse():
    row = lambda n, p: dict(name=n, price=p, source="asking-price estimate", n=10, postage=5)
    C = {canon("RTX 3070"): row("RTX 3070", 150), canon("Ryzen 5 5600X"): row("Ryzen 5 5600X", 80)}
    d = {"id": "1", "title": "t", "price": 150, "text": "Ryzen 5 5600X RTX 3070 16GB DDR4 500GB SSD 650W"}
    a = analysis.analyse(d, dict(db.DEFAULTS), C)
    assert a["parts"][0]["value"] == 150 and a["parts"][2]["source"] == "not in catalogue"
    assert a["profit"]["gross"] == 255  # 150 + 80 + 25 assumed motherboard

def test_api(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "PATH", str(tmp_path / "t.db"))
    from app.main import app
    with TestClient(app) as c:
        assert c.get("/api/status").json()["components"] > 150
        assert c.put("/api/settings", json={"min_profit": "80"}).json()["min_profit"] == 80
        cid = c.get("/api/components?q=RTX 3060").json()[0]["id"]
        assert c.put(f"/api/components/{cid}", json={"price": 123}).json()["manual"] == 1
        assert c.get("/api/deals").json() == []

def test_price_hold_and_exclude(tmp_path, monkeypatch):
    from app import catalogue
    monkeypatch.setattr(db, "PATH", str(tmp_path / "h.db")); db.init(); catalogue.seed()
    S = dict(db.DEFAULTS, ask_discount_pct=10); get = lambda: db.q("SELECT * FROM components WHERE name='RTX 3070'")[0]
    pricing.set_price(get(), [100] * 10, S); assert get()["price"] == 90
    pricing.set_price(get(), [200] * 10, S); assert get()["price"] == 90 and get()["pending"] == 180
    pricing.set_price(get(), [200] * 10, S, force=True); assert get()["price"] == 180 and get()["pending"] is None
    assert len(db.q("SELECT * FROM history")) == 3


def test_strict_filter():
    ok = pricing.strict_ok
    assert ok("GPU", "MSI RTX 3060 12GB Gaming X Graphics Card")
    assert not ok("GPU", "Gaming PC Ryzen 5 RTX 3060 16GB RAM SSD") and not ok("GPU", "RTX 3060 12GB empty box only")
    assert not ok("GPU", "RTX 3060 sticker") and not ok("CPU", "Ryzen 5 5600 with RTX 3060 PC")
    assert ok("CPU", "AMD Ryzen 5 5600 Processor AM4") and not ok("RAM", "16GB DDR4 SODIMM laptop memory")

def test_ladder_and_spots(tmp_path, monkeypatch):
    from app import catalogue, spots
    monkeypatch.setattr(db, "PATH", str(tmp_path / "l.db")); db.init(); catalogue.seed()
    db.q("UPDATE components SET price=200, cbase=60 WHERE name='RTX 3060 12GB'")
    db.q("UPDATE components SET price=150, cbase=60 WHERE name='RTX 3060 Ti'")
    db.q("UPDATE components SET price=300, cbase=60 WHERE name='RTX 3070'")
    pricing.ladder_check()
    assert "cheaper" in db.q("SELECT flag FROM components WHERE name='RTX 3060 Ti'")[0]["flag"]
    out = spots.current(dict(db.DEFAULTS, spot_random=1))
    assert {r["name"] for r in out} >= {"RTX 3060 12GB", "RTX 3060 Ti"} and out[0]["reason"].startswith("flagged")
    cid = db.q("SELECT id FROM components WHERE name='RTX 3070'")[0]["id"]
    db.q("UPDATE components SET verified_at=?, verified_price=300 WHERE id=?", (__import__("time").time(), cid))
    assert pricing.conf(db.q("SELECT * FROM components WHERE id=?", (cid,))[0]) == 90


def test_analyse_listing_without_gpu_or_storage():
    d = {"id": "9", "title": "Office PC i5 12400F no GPU no SSD no PSU", "price": 100, "desc": ""}
    a = analysis.analyse(d, dict(db.DEFAULTS), {})
    assert {p["source"] for p in a["parts"]} >= {"listing says no dedicated GPU", "listing says no storage", "listing says no PSU"}
    assert all("conf" in p for p in a["parts"]) and "uncertain_pct" in a


def test_old_prices_requeued(tmp_path, monkeypatch):
    from app import catalogue
    monkeypatch.setattr(db, "PATH", str(tmp_path / "m.db")); db.init(); catalogue.seed()
    db.q("UPDATE components SET price=100, cbase=NULL, updated=999 WHERE name='RTX 3070'")
    db.init()
    assert db.q("SELECT updated FROM components WHERE name='RTX 3070'")[0]["updated"] == 0


def test_anomalous_high_price_ignored():
    prices = [100, 102, 98, 101, 99, 150]
    assert 150 not in pricing._clean(prices) and len(pricing._clean(prices)) == 5
    assert pricing.estimate(prices, 0, 5) == pricing.estimate(prices[:-1], 0, 5)
    assert pricing._clean([100, 120, 140, 160, 180]) == [100, 120, 140, 160, 180]   # a genuine spread is kept

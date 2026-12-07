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
    C = {canon("RTX 3060"): row("RTX 3060", 150), canon("Ryzen 5 5600X"): row("Ryzen 5 5600X", 80)}
    d = {"id": "1", "title": "t", "price": 150, "text": "Ryzen 5 5600X RTX 3060 16GB DDR4 500GB SSD 650W"}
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

from app.extract import extract
from app.valuation import value_component
from app.profit import calc, Settings

def test_extract():
    h = extract("Gaming PC Ryzen 5 5600X RTX 3060 16GB DDR4 500GB NVMe 650W")
    assert h["gpu"] == "RTX 3060" and h["cpu"] == "RYZEN 5 5600X" and h["ram_gb"] == 16
    assert "motherboard" in h["unidentified"]

def test_no_invention():
    assert extract("Gaming PC")["gpu"] is None

def test_valuation_sources():
    assert value_component("RTX 3060")["source"] == "sample_estimate"
    assert value_component("X", overrides={"X": 50})["value"] == 50

def test_profit():
    r = calc(200, 400, Settings(risk=0, fee_rate=0.1, fee_fixed=0, postage=20, testing=10))
    assert r["net_revenue"] == 330 and r["profit"] == 130 and r["max_offer"] == 275

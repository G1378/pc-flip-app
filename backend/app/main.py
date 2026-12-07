from fastapi import FastAPI
from .extract import extract
from .valuation import value_component
from .profit import calc, Settings

app = FastAPI(title="PC Arbitrage Scanner")

def analyse(listing: dict, settings=Settings(), overrides=None):
    hw = extract(listing["title"] + " " + listing.get("description", ""))
    parts = {k: value_component(hw[k], overrides=overrides) for k in ("gpu", "cpu")}
    gross = sum(p["value"] for p in parts.values())
    conf = min((p["confidence"] for p in parts.values()), default=0)
    return {**listing, "hardware": hw, "components": parts, "confidence": conf,
            "profit": calc(listing["price"], gross, settings),
            "note": "Valuations marked sample_estimate are NOT sold prices."}

@app.get("/api/search")
def search(q: str = "gaming pc rtx", max_price: float | None = None):
    from .ebay import EbayClient
    return sorted((analyse(l) for l in EbayClient().search(q, max_price)),
                  key=lambda x: x["profit"]["profit"], reverse=True)

@app.post("/api/analyse")
def analyse_ep(listing: dict, overrides: dict | None = None):
    return analyse(listing, overrides=overrides)

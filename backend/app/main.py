from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from . import updater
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
def search(q: str = "gaming pc rtx", max_price: float | None = None, sample: bool = False):
    if sample:
        L = [("Gaming PC Ryzen 5 5600X RTX 3060 16GB DDR4 500GB NVMe 650W", 260), ("PC i7-10700K RTX 3070 32GB DDR4 1TB SSD", 450),
             ("Office PC i5 8GB", 80)]
        return [{**analyse({"id": f"s{i}", "title": t, "price": p, "location": "Sample", "image": None, "url": "#"}), "sample": True}
                for i, (t, p) in enumerate(L)]
    import httpx
    from .ebay import EbayClient
    try:
        return sorted((analyse(l) for l in EbayClient().search(q, max_price)),
                      key=lambda x: x["profit"]["profit"], reverse=True)
    except KeyError as e:
        raise HTTPException(500, f"{e.args[0]} is not set in .env. Add it, then run: docker compose up -d --force-recreate")
    except httpx.HTTPStatusError as e:
        raise HTTPException(502, f"eBay returned {e.response.status_code}: {e.response.text[:300]}")
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Couldn't reach eBay: {e}")

@app.post("/api/analyse")
def analyse_ep(listing: dict, overrides: dict | None = None):
    return analyse(listing, overrides=overrides)

@app.get("/api/health")
def health(): return {"ok": True, "commit": updater.current()}

@app.get("/api/update/check")
def update_check(): return updater.status()

@app.post("/api/update/apply")
def update_apply(): return updater.apply()

app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[2] / "frontend", html=True), name="ui")

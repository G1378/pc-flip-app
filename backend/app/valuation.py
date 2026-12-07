import statistics, time
# SAMPLE reference prices (GBP) - approximate, NOT sold data. Replace via SoldPriceProvider or manual override.
SAMPLE = {"RTX 3060": 190, "RTX 3070": 270, "RTX 3080": 380, "GTX 1660 SUPER": 110, "RX 6600": 130,
          "RYZEN 5 5600X": 95, "RYZEN 7 5800X": 140, "I5 12400F": 100, "I7 10700K": 110}

class SoldPriceProvider:
    """Plug in real sold data here (eBay Marketplace Insights API needs special eBay approval)."""
    def sold_prices(self, name: str) -> list[float]: return []

def value_component(name, provider=None, overrides=None):
    if not name: return {"value": 0, "n": 0, "confidence": 0, "source": "unidentified"}
    if overrides and name in overrides:
        return {"value": overrides[name], "n": 0, "confidence": 1.0, "source": "manual", "updated": time.time()}
    sold = (provider or SoldPriceProvider()).sold_prices(name)
    if len(sold) >= 5:  # trim outliers, take median
        s = sorted(sold); k = len(s) // 10; s = s[k:len(s) - k] or s
        return {"value": statistics.median(s), "n": len(sold), "confidence": min(1.0, len(sold) / 20),
                "source": "sold", "updated": time.time()}
    if name in SAMPLE:
        return {"value": SAMPLE[name], "n": 0, "confidence": 0.3, "source": "sample_estimate", "updated": time.time()}
    return {"value": 0, "n": 0, "confidence": 0, "source": "no_data"}

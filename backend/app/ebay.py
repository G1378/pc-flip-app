import os, time, base64, re, html, httpx
from urllib.parse import quote

VAR_RE = re.compile(r"\b(?:choose|select|pick) (?:your |a |an |the )?(?:spec|specs|option|options|model|gpu|cpu|config\w*|build)|\b(?:various|multiple|different) (?:specs?|options|configs?|configurations|builds|models)\b|\bbuild your own\b|\bcustomi[sz]e\b|\bconfigurable\b", re.I)
def is_variation(i):
    """Multi-variation listings show only the cheapest option's price, so they are skipped."""
    return bool(i.get("itemGroupHref") or i.get("itemGroupType")) or bool(VAR_RE.search(i.get("title", "")))

class EbayClient:
    """Browse API client (client-credentials OAuth). Credentials come from env only."""
    def __init__(self):
        self.cid = os.environ["EBAY_CLIENT_ID"]; self.sec = os.environ["EBAY_CLIENT_SECRET"]
        host = "api.sandbox.ebay.com" if os.getenv("EBAY_ENV", "").lower() == "sandbox" else "api.ebay.com"
        self.base = f"https://{host}"; self.mkt = os.getenv("EBAY_MARKETPLACE", "EBAY_GB")
        self._tok, self._exp = None, 0

    def _token(self):
        if self._tok and time.time() < self._exp - 60: return self._tok
        auth = base64.b64encode(f"{self.cid}:{self.sec}".encode()).decode()
        r = httpx.post(f"{self.base}/identity/v1/oauth2/token",
            headers={"Authorization": f"Basic {auth}", "Content-Type": "application/x-www-form-urlencoded"},
            data={"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"}, timeout=30)
        r.raise_for_status(); j = r.json()
        self._tok, self._exp = j["access_token"], time.time() + j["expires_in"]
        return self._tok

    def _h(self): return {"Authorization": f"Bearer {self._token()}", "X-EBAY-C-MARKETPLACE-ID": self.mkt}

    def search(self, q, category=None, limit=50, offset=0, condition=None):
        """Fixed-price (no auctions) UK-located listings."""
        p = {"q": q, "limit": limit, "offset": offset, "filter": "buyingOptions:{FIXED_PRICE},itemLocationCountry:GB" + (f",conditionIds:{{{condition}}}" if condition else "")}
        if category: p["category_ids"] = category
        r = httpx.get(f"{self.base}/buy/browse/v1/item_summary/search", headers=self._h(), params=p, timeout=30)
        r.raise_for_status(); out = []
        for i in r.json().get("itemSummaries", []):
            ship = i.get("shippingOptions") or []; cost = None
            if ship: sc = ship[0].get("shippingCost"); cost = float(sc["value"]) if sc else 0.0
            out.append({"id": i["itemId"], "title": i["title"], "price": float(i["price"]["value"]), "shipping": cost,
                "collection_only": not ship, "url": i["itemWebUrl"], "image": i.get("image", {}).get("imageUrl"),
                "location": i.get("itemLocation", {}).get("postalCode"), "created": i.get("itemCreationDate"), "variation": is_variation(i)})
        return out

    def text(self, item):
        """Item specifics (as a dict) and the cleaned description, kept separate so extraction can trust specifics more."""
        r = httpx.get(f"{self.base}/buy/browse/v1/item/{quote(item['id'], safe='')}", headers=self._h(), timeout=30)
        r.raise_for_status(); j = r.json()
        raw = re.sub(r"<(script|style).*?</\1>", " ", j.get("description") or j.get("shortDescription") or "", flags=re.S | re.I)
        desc = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()[:5000]
        return {"aspects": {a["name"]: a["value"] for a in j.get("localizedAspects", [])}, "desc": desc}

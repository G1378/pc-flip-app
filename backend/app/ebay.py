import os, time, base64, httpx

class EbayClient:
    """Browse API client (client-credentials OAuth). Credentials come from env only."""
    def __init__(self):
        self.cid = os.environ["EBAY_CLIENT_ID"]; self.sec = os.environ["EBAY_CLIENT_SECRET"]
        host = "api.sandbox.ebay.com" if os.getenv("EBAY_ENV") == "sandbox" else "api.ebay.com"
        self.base = f"https://{host}"; self.mkt = os.getenv("EBAY_MARKETPLACE", "EBAY_GB")
        self._tok, self._exp = None, 0

    def _token(self):
        if self._tok and time.time() < self._exp - 60: return self._tok
        auth = base64.b64encode(f"{self.cid}:{self.sec}".encode()).decode()
        r = httpx.post(f"{self.base}/identity/v1/oauth2/token",
            headers={"Authorization": f"Basic {auth}", "Content-Type": "application/x-www-form-urlencoded"},
            data={"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"})
        r.raise_for_status(); j = r.json()
        self._tok, self._exp = j["access_token"], time.time() + j["expires_in"]
        return self._tok

    def search(self, q, max_price=None, limit=50):
        flt = ["buyingOptions:{FIXED_PRICE|AUCTION}"]
        if max_price: flt.append(f"price:[..{max_price}],priceCurrency:GBP")
        r = httpx.get(f"{self.base}/buy/browse/v1/item_summary/search",
            headers={"Authorization": f"Bearer {self._token()}", "X-EBAY-C-MARKETPLACE-ID": self.mkt},
            params={"q": q, "category_ids": "179", "limit": limit, "filter": ",".join(flt)})
        r.raise_for_status()
        seen, out = set(), []
        for i in r.json().get("itemSummaries", []):
            if i["itemId"] in seen: continue
            seen.add(i["itemId"])
            out.append({"id": i["itemId"], "title": i["title"], "price": float(i["price"]["value"]),
                "url": i["itemWebUrl"], "image": i.get("image", {}).get("imageUrl"),
                "location": i.get("itemLocation", {}).get("postalCode"), "created": i.get("itemCreationDate")})
        return out

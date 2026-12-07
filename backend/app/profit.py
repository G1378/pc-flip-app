from dataclasses import dataclass

@dataclass
class Settings:
    fee_rate: float = 0.128      # eBay final value fee on item+postage (approx, configurable)
    fee_fixed: float = 0.30
    postage: float = 25.0        # total postage across parts
    testing: float = 15.0
    other: float = 0.0
    risk: float = 0.15           # share of component value assumed non-functional
    min_profit: float = 40.0
    min_roi: float = 0.20

def calc(purchase: float, gross: float, s: Settings = Settings()) -> dict:
    risked = gross * (1 - s.risk)
    fees = risked * s.fee_rate + s.fee_fixed
    net = risked - fees - s.postage - s.testing - s.other
    profit = net - purchase
    roi = profit / purchase if purchase else 0.0
    # highest price still meeting both min profit and min ROI
    max_price = max(0.0, min(net - s.min_profit, net / (1 + s.min_roi)))
    return {"gross": round(gross, 2), "net_revenue": round(net, 2), "fees": round(fees, 2),
            "profit": round(profit, 2), "roi": round(roi, 4), "max_offer": round(max_price, 2),
            "meets_targets": profit >= s.min_profit and roi >= s.min_roi}

def final_price(price_cents, discount_pct, coupon_cents=0):
    if not 0 <= discount_pct <= 100:
        raise ValueError("discount_pct must be within 0..100")
    discounted = price_cents - price_cents * discount_pct // 100
    return max(discounted - coupon_cents, 0)

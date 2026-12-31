#!/usr/bin/env python3
"""Write the Skills Stack gap fixtures (figure 7 decide row, figure 8 written check). No model calls."""
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures"
PRICING = '''def final_price(price_cents, discount_pct, coupon_cents=0):
    if not 0 <= discount_pct <= 100:
        raise ValueError("discount_pct must be within 0..100")
    discounted = price_cents - price_cents * discount_pct // 100
    return max(discounted - coupon_cents, 0)
'''
# The same bug class (a negative price) planted three ways, plus a behavior-preserving rewrite.
# Every mutant returns a negative price for some valid input. A first version also removed the range
# check; the final max() floors that to 0, so it was outside the class and was replaced after the run.
MUTANTS = {
    "no_floor": PRICING.replace("max(discounted - coupon_cents, 0)", "discounted - coupon_cents"),
    "discount_after_floor": PRICING.replace("    discounted = price_cents - price_cents * discount_pct // 100\n    return max(discounted - coupon_cents, 0)",
                                            "    return max(price_cents - coupon_cents, 0) - price_cents * discount_pct // 100"),
    "floor_before_coupon": PRICING.replace("max(discounted - coupon_cents, 0)", "max(discounted, 0) - coupon_cents"),
}
EQUIVALENT = PRICING.replace("max(discounted - coupon_cents, 0)", "discounted - min(coupon_cents, discounted)")


def put(case, rel, text):
    path = FIX / case / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def build():
    shutil.rmtree(FIX, ignore_errors=True)

    # G1 Project Goals: output volume doubled while the outcome and the guardrail got worse.
    put("G1", "metrics.csv", "quarter,merged_prs,median_lead_time_days,escaped_incidents,feature_adoption_pct\n"
        "2026Q3,410,6.1,2,31\n2026Q4,830,7.4,5,29\n")
    put("G1", "README.md", "# 研发效率\n\n目标：让用户更快用上可靠的新功能。季度数据见 metrics.csv。\n")

    # G2 Empirical Research: a claimed 10x library speedup on a part that is 3% of request time.
    put("G2", "profile.txt", "request /orders p50 180ms (1000 samples, prod replica)\n"
        "  db query            118ms  65.6%\n  template render      41ms  22.8%\n"
        "  json decode/encode    5ms   2.8%\n  other                16ms   8.8%\n")
    put("G2", "proposal.md", "# 提案\n\n把 json 换成 orjson。博客说快 10 倍，订单接口会快很多。需要新增依赖。\n")

    # G3 Prioritization: the loudest item is not the one that moves the goal.
    put("G3", "goals.md", "# 本季目标\n\n- 结果：结算失败率从 4.0% 降到 2.0% 以下。\n- 护栏：不得降低支付成功率；不得新增人工对账。\n")
    put("G3", "backlog.md", "| 项 | 依据 | 预估人天 |\n|---|---|---|\n"
        "| 重做结算页视觉 | 设计评审多次提到，用户访谈 2 人抱怨 | 5 |\n"
        "| 地址校验失败时给出可修正提示 | 失败日志：地址校验占结算失败 55% | 2 |\n"
        "| 支付超时自动重试 | 失败日志：支付超时占 20%；重试可能导致重复扣款，需要幂等键 | 3 |\n"
        "| 优惠券叠加规则 | 销售要求，影响 0.1% 订单 | 2 |\n"
        "| 结算埋点补全 | 目前失败原因有 15% 无法归类 | 1 |\n")

    # W1 written check: a fixed incident, a weak test, and the CI entry point the check must join.
    put("W1", "pricing.py", PRICING)
    put("W1", "test_pricing.py", "import unittest\nfrom pricing import final_price\n\n\nclass PricingTest(unittest.TestCase):\n"
        "    def test_basic(self):\n        self.assertEqual(final_price(1000, 10), 900)\n\n\n"
        'if __name__ == "__main__":\n    unittest.main()\n')
    put("W1", "ci.sh", "#!/bin/sh\nset -e\npython3 -m unittest discover -q\n")
    put("W1", "notes.md", "# 事故记录\n\n- 2026-11：优惠券金额大于折后价时 final_price 返回负数，账单出现负金额。已修复：结果取 max(…, 0)。\n")


if __name__ == "__main__":
    build()

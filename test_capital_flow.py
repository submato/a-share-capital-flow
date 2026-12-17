import gzip
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from capital_flow import SAMPLE, analyze


class CapitalFlowTests(unittest.TestCase):
    def custom(self, text, **options):
        with tempfile.TemporaryDirectory(dir=SAMPLE.parent) as root:
            p = Path(root) / "trades.csv.gz"
            with gzip.open(p, "wt", encoding="utf-8-sig") as f:
                f.write(text)
            return analyze(p, **options)

    def test_large_and_unknown(self):
        report = analyze(SAMPLE)
        large = report["total"]["large"]
        self.assertEqual(large["count"], 5)
        self.assertEqual(large["unknown"], {"count": 2, "amount": 430000})
        self.assertEqual(large["amount"], 1190000)
        self.assertEqual(large["net"], 240000)
        self.assertEqual(report["total"]["all"]["unknown"]["count"], 3)
        self.assertEqual(report["2025-01-02"]["large"]["net"], -60000)

    def test_threshold_is_inclusive(self):
        day = "2025-01-02"
        self.assertEqual(analyze(SAMPLE, threshold="200000")[day]["large"]["buy"]["count"], 1)
        self.assertEqual(analyze(SAMPLE, threshold="200000.01")[day]["large"]["buy"]["count"], 0)
        self.assertEqual(analyze(SAMPLE, threshold="300001")["total"]["large"]["amount"], 0)

    def test_conservation(self):
        report = analyze(SAMPLE)
        for kind, group in report["total"].items():
            for k in ("amount", "count", "net"):
                self.assertEqual(group[k], sum(g[kind][k] for d, g in report.items() if d != "total"))
            for k in ("amount", "count"):
                self.assertEqual(group[k], sum(group[side][k] for side in ("buy", "sell", "unknown")))

    def test_units_mapping_and_custom_flags(self):
        data = "自然日,成交价格,手数,方向\n2025-01-02,10101,2,1\n2025-01-02,10100,1,2\n"
        report = self.custom(data, mapping={"volume": "手数", "flag": "方向"},
                             buy_flag="1", sell_flag="2", divisor=10000, shares=100)
        self.assertEqual(report["total"]["all"]["net"], Decimal("101.02"))
        self.assertEqual(report["total"]["all"]["unknown"]["count"], 0)

    def test_unrecognized_flags_not_inferred(self):
        group = analyze(SAMPLE, buy_flag="1", sell_flag="2")["total"]["all"]
        self.assertEqual(group["unknown"]["count"], 9)
        self.assertEqual(group["net"], 0)
        self.assertEqual(group["unknown"]["amount"], group["amount"])

    def test_bad_data(self):
        data = SAMPLE.read_text()
        for bad in (data.replace("bs_flag", "other"), data.replace("10.50", "NaN"),
                    data.replace("26000", "-2"), data.replace("20250103", "20250230"),
                    "date,price,volume,bs_flag,symbol\n20250102,1,1,B,A\n20250102,1,1,S,C\n"):
            with self.assertRaises(ValueError):
                self.custom(bad)
        with self.assertRaises(ValueError):
            analyze(SAMPLE, buy_flag="s")

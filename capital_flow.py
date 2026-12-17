"""Gross turnover by aggressor flag, for all and large individual trades."""
import argparse
import csv
import gzip
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path

SAMPLE = Path(__file__).resolve().with_name("synthetic.csv")
ALIASES = {
    "date": ("date", "自然日"),
    "price": ("price", "成交价格"),
    "volume": ("volume", "成交数量"),
    "flag": ("bs_flag", "BS标志"),
    "symbol": ("wind_code", "万得代码", "symbol", "ex_code", "交易所代码"),
}


@dataclass
class Turnover:
    count: int = 0
    amount: Decimal = Decimal(0)

    def add(self, value):
        self.count += 1
        self.amount += value


@dataclass
class Breakdown:
    buy: Turnover = field(default_factory=Turnover)
    sell: Turnover = field(default_factory=Turnover)
    unknown: Turnover = field(default_factory=Turnover)

    def result(self):
        return dict(asdict(self), net=self.buy.amount - self.sell.amount,
                    amount=self.buy.amount + self.sell.amount + self.unknown.amount,
                    count=self.buy.count + self.sell.count + self.unknown.count)


def positive(value):
    n = Decimal(value)
    if not n.is_finite() or n <= 0:
        raise ValueError("价格、股数、换算单位和门槛须为有限正数")
    return n


def resolve(headers, mapping):
    if not headers or len(headers) != len(set(headers)):
        raise ValueError("表头缺失或重复")
    if not isinstance(mapping, dict) or set(mapping) - ALIASES.keys():
        raise ValueError("未知映射键，请参考 README")
    cols = {}
    for key, names in ALIASES.items():
        name = mapping.get(key, next((n for n in names if n in headers), None))
        if key == "symbol" and name is None:
            continue
        if name not in headers:
            raise ValueError(f"缺少 {key}，请检查 --columns")
        if name in cols.values():
            raise ValueError("列映射重复")
        cols[key] = name
    return cols


def analyze(path, *, threshold="200000", divisor="1", shares="1", mapping=None,
            buy_flag="B", sell_flag="S"):
    threshold, divisor, shares = positive(threshold), positive(divisor), positive(shares)
    buy, sell = buy_flag.strip().upper(), sell_flag.strip().upper()
    if not buy or not sell or buy == sell:
        raise ValueError("主动买卖标志须非空且互不相同")
    buckets = {}
    symbol = None
    opener = gzip.open if path.suffix.lower() == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f, strict=True)
        cols = resolve(rows.fieldnames, {} if mapping is None else mapping)
        for row in rows:
            try:
                if None in row or None in row.values():
                    raise ValueError("列数不匹配")
                item = {k: row[v].strip() for k, v in cols.items()}
                if "symbol" in item:
                    if not item["symbol"] or symbol not in (None, item["symbol"]):
                        raise ValueError("请提供单只证券的数据")
                    symbol = item["symbol"]
                if not re.fullmatch(r"\d{8}|\d{4}-\d\d-\d\d", item["date"]):
                    raise ValueError("日期格式无效")
                day = datetime.strptime(item["date"].replace("-", ""), "%Y%m%d").date().isoformat()
                qty = positive(item["volume"]) * shares
                if qty != int(qty):
                    raise ValueError("换算后股数不是整数")
                value = positive(item["price"]) / divisor * qty
                side = {buy: "buy", sell: "sell"}.get(item["flag"].upper(), "unknown")
                for key in (day, "total"):
                    if key not in buckets:
                        buckets[key] = {"all": Breakdown(), "large": Breakdown()}
                    getattr(buckets[key]["all"], side).add(value)
                    if value >= threshold:
                        getattr(buckets[key]["large"], side).add(value)
            except (ValueError, ArithmeticError) as exc:
                raise ValueError(f"CSV 第 {rows.line_num} 行：{exc}") from exc
    if not buckets:
        raise ValueError("无逐笔成交")
    return {day: {kind: bucket.result() for kind, bucket in buckets[day].items()}
            for day in sorted(buckets)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=SAMPLE)
    parser.add_argument("--columns", type=json.loads, default={})
    parser.add_argument("--price-divisor", default="1")
    parser.add_argument("--shares-per-unit", default="1")
    parser.add_argument("--buy-flag", default="B")
    parser.add_argument("--sell-flag", default="S")
    parser.add_argument("--threshold", default="200000", help="单笔成交金额门槛（元，含）")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        report = analyze(args.csv, threshold=args.threshold, divisor=args.price_divisor,
                         shares=args.shares_per_unit, mapping=args.columns,
                         buy_flag=args.buy_flag, sell_flag=args.sell_flag)
    except (OSError, ValueError, ArithmeticError, csv.Error) as exc:
        parser.error(str(exc))
    source = "确定性合成示例 · 非真实行情" if args.csv.resolve() == SAMPLE else "本地 CSV · 未验证来源"
    if args.json:
        print(json.dumps({"source": source, "threshold_yuan": args.threshold, "report": report},
                         ensure_ascii=False, default=str, indent=2))
        return
    print(f"{source} | 大单 ≥ {args.threshold} 元 | 每项为金额（元）/笔数")
    for day, groups in report.items():
        print("合计" if day == "total" else day)
        for kind, values in groups.items():
            print("  全部" if kind == "all" else "  大单",
                  "总额 {amount:,.2f}/{count} | 主买 {buy[amount]:,.2f}/{buy[count]} | "
                  "主卖 {sell[amount]:,.2f}/{sell[count]} | 未知 {unknown[amount]:,.2f}/{unknown[count]} | "
                  "已知方向净额 {net:,.2f}".format(**values))


if __name__ == "__main__":
    main()

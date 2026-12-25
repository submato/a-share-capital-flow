# A 股大单资金流：区分主动买、主动卖和未知方向

按交易日和全区间分别统计全部成交与大单的笔数、金额、已知方向净额。无需联网或数据库；Python 3.9+ 标准库即可。

## 立即运行

在本目录执行：

```sh
python3 capital_flow.py
python3 capital_flow.py --threshold 250000 --json
python3 -m unittest -v
```

`synthetic.csv` 是手工构造的确定性合成示例，不是真实行情。默认门槛为单笔成交额 **≥ 200000 元**。示例 9 笔中有 5 笔大单，主买 50 万元，主卖 26 万元，未知方向 43 万元。已知方向净额为 24 万元，三类成交额之和为 119 万元。

## 如何读结果

- 单笔金额 = 价格（元）× 成交股数，使用 Decimal。大单指单条成交记录达到门槛，不按委托编号合并，也不识别拆单，不代表机构交易。
- 默认只把 `B` 记为主动买、`S` 记为主动卖，去首尾空格、不区分大小写。空值、`0`、`?` 等未匹配值一律计入未知，不根据涨跌或委托编号猜方向。方向列本身缺失则报错。
- `net = buy.amount - sell.amount`，未知方向不进入净额，但计入总额和总笔数。若全部未知，净额为 0 也不表示买卖均衡。这里的“资金流”是成交方向统计，并非市场真实净入金。
- `--json` 输出的 `report` 包含按日期分组及 `total` 合计，每组含 `all`（全部）与 `large`（其子集，不要重复相加）。金额为十进制字符串、单位元，笔数为整数。

## 换用真实数据

```sh
python3 capital_flow.py --csv trades.csv.gz --price-divisor 10000 --shares-per-unit 1
python3 capital_flow.py --csv local.csv --columns '{"date":"日期","price":"成交价","volume":"手数","flag":"方向","symbol":"代码"}' --buy-flag 1 --sell-flag 2 --shares-per-unit 100
```

输入为 UTF-8（可带 BOM）、逗号分隔的 `.csv` 或 `.csv.gz`。先选取单一证券的真实成交，剔除撤单等非成交记录，不自动去重。按日期聚合，无需时间列。

- 支持 `date` / `自然日`（YYYYMMDD 或 YYYY-MM-DD）、`price` / `成交价格`、`volume` / `成交数量`、`bs_flag` / `BS标志`。可选 `wind_code`、`万得代码`、`symbol`、`ex_code`、`交易所代码` 用于检查混合证券。无证券列时须自行确认单标的。
- `--columns` 为逻辑名到原始列名的 JSON 映射。先核对主动方向定义，再用 `--buy-flag` 和 `--sell-flag` 指定编码。上面第二条命令仅演示假设的 `1` 买、`2` 卖，不能直接推断供应商的方向编码。
- 原始价格除以 `--price-divisor`，原始数量乘以 `--shares-per-unit`，默认均为 1。万分之一元用 10000，每手 100 股用 100。价格须为正数，换算后股数须为正整数。

## 用 100 笔真实成交核对金额（免费）

Python 3.11+，执行 `python -m pip install -U "dataflow-l2>=0.1.5"`。在仓库目录运行以下代码。它只读取[SDK](https://github.com/submato/a-share-level2-python) 的免费样例，不需要 API Key，不保存永久文件。

```python
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from capital_flow import analyze
from dataflow_l2 import Level2

rows = Level2().sample_trades()
with TemporaryDirectory() as folder:
    path = Path(folder) / "sample.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    large = analyze(path, divisor="10000")["total"]["large"]
    print(f"{large['count']} 笔，合计 {large['amount']:,.2f} 元")
```

预期结果：`34 笔，合计 16,124,000.00 元`。这 100 笔在开盘集合竞价的同一毫秒，不要把 B/S 标记解读成连续竞价中的主动方向。

## 换成连续竞价数据（可能扣流量）

先[确认标的覆盖范围和计费](https://level2.dataflowserver.org/products/level2/api/?utm_source=github&utm_medium=repository&utm_campaign=level2_2026_q4&utm_content=capital_flow_after_sample)。安装 `python -m pip install -U "dataflow-l2[paid]>=0.1.5"`，在本机安全设置 `LEVEL2_API_KEY`。确认接受计费后单独运行：

```python
from capital_flow import analyze
from dataflow_l2 import Level2

path = Level2().download(
    "600519.SH", "2025-12-31", "2025-12-31", channel="trades",
    start_time="09:30:00", end_time="09:34:59.999",
    fields=["wind_code", "date", "price", "volume", "bs_flag"],
)
if path is None:
    raise SystemExit("无成交，请核对证券、交易日和时段")
print(analyze(path, divisor="10000")["total"]["large"])
```

上例选沪市普通股票。换用深市数据时应保留 `trade_code`，先剔除 `C` 撤单，再核实方向字典。

代码和合成样例采用 [0BSD](LICENSE)，不授予外部行情再分发权。

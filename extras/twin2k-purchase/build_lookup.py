"""Build the product x price lookup the reference agent answers from.

    cd <twin-data>
    python <this file> <out.json>

For each product and each of its 11 prices, the majority answer among the 1,658 people in
neither the development nor the holdout split. It does not know the person: a persona must
beat it to show it learned anything from the profile. A tie answers "yes", as in the paper-reproduction script.
"""
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
split = json.load(open(HERE / "split.json"))
held = set(split["developmentIds"]) | set(split["holdoutIds"])

d = pd.read_csv("pricing_long_full.csv")
d["pid"] = d["pid"].astype(str)
fit = d[~d.pid.isin(held)]
table = {}
for (prod, price), g in fit.groupby(["prod", "price"]):
    table.setdefault(prod, {})[f"${price:.2f}"] = "yes" if g.buy.mean() >= 0.5 else "no"
json.dump({"fittedOn": int(fit.pid.nunique()), "table": table}, open(sys.argv[1], "w"), indent=1, ensure_ascii=False)
print(f"{len(table)} products, fitted on {fit.pid.nunique()} people")

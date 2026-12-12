"""Twin-2K-500 pricing block for all 2,058 people, from full_persona.

full_persona's persona_text is the wave 1-3 persona followed by the wave-4 questions
WITH their answers, so it must never be used as model input when predicting wave 4.
Here it is only a source of ground truth: per person (slot, category, product, price,
answer) for everyone, where wave_split chunk 1 only covers 294.

Writes pricing_long_full.csv with the same columns as pricing.py's w4 rows.
"""
import glob, re
import pandas as pd

PAT = re.compile(
    r"category: (?P<cat>[^.]+)\. Suppose you are in a grocery store, and you see the following product "
    r"in that category: (?P<prod>.+?)\. The product is priced at: \$(?P<price>[0-9,]+(?:\.[0-9]{2})?)\. "
    r"Would you or would you not purchase this product\?.*?Answer: (?P<ans>[12]) - ",
    re.S,
)

fs = sorted(glob.glob("raw/full_persona/chunks/*.parquet"))
df = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)

rows = []
for _, r in df.iterrows():
    for slot, m in enumerate(PAT.finditer(r["persona_text"]), start=1):
        rows.append(dict(pid=int(r["pid"]), wave="w4", slot=slot, cat=m["cat"], prod=m["prod"],
                         price=float(m["price"].replace(",", "")), buy=1 if m["ans"] == "1" else 0))
d = pd.DataFrame(rows)
per = d.groupby("pid").size()
print(f"people {df.pid.nunique()}  with 40 items {(per == 40).sum()}  rows {len(d)}  products {d['prod'].nunique()}")
d.to_csv("pricing_long_full.csv", index=False)

# Which wave-4 answers are these? Check against wave_split's two answer sets on the 294 overlap.
try:
    small = pd.read_csv("pricing_long.csv")
except FileNotFoundError:
    print("pricing_long.csv not found; run pricing.py for the overlap check")
else:
    for tag in ("w4", "w13"):
        s = small[small.wave == tag][["pid", "slot", "prod", "price", "buy"]]
        m = d.merge(s, on=["pid", "slot"], suffixes=("", "_s"))
        same_item = ((m["prod"] == m["prod_s"]) & (m.price == m.price_s)).mean()
        print(f"vs wave_split {tag}: rows {len(m)}  same product+price {same_item:.3f}  same answer {(m.buy == m.buy_s).mean():.3f}")

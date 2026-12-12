"""Score one person's predicted score sheet against their real one.

reward        mean over the four concepts of 1 - |predicted liking - real liking| / 8;
              a missing or unreadable answer scores 0 for that concept
mae_liking, mae_novelty, mae_purchase   mean absolute error over answered concepts
times_hit     share of answered concepts where times_of_10 falls in the person's bucket
top_hit       1 if the concept predicted as most liked is one the person liked most (ties count)
rank_corr     Spearman correlation of liking across the four concepts (left out if either side is flat)
answered      share of concepts with a readable answer
"""
import json
import sys

answers_path, gold_path, out_path = sys.argv[1:4]
gold = json.load(open(gold_path))
try:
    raw = json.load(open(answers_path))
    if not isinstance(raw, dict):
        raw = {}
except (OSError, ValueError):
    raw = {}


def num(v, lo, hi):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if lo <= x <= hi else None


pred = {}
for cid in gold:
    a = raw.get(cid)
    if not isinstance(a, dict):
        continue
    p = {"liking": num(a.get("liking"), 1, 9), "novelty": num(a.get("novelty"), 1, 9),
         "purchase_intent": num(a.get("purchase_intent"), 1, 5), "times_of_10": num(a.get("times_of_10"), 0, 10)}
    if all(v is not None for v in p.values()):
        pred[cid] = p


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    va = sum((x - ma) ** 2 for x in ra)
    vb = sum((x - mb) ** 2 for x in rb)
    if not va or not vb:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / (va * vb) ** 0.5


ids = list(gold)
n = len(ids)
got = [c for c in ids if c in pred]
mae = lambda f: sum(abs(pred[c][f] - gold[c][f]) for c in got) / len(got) if got else None
result = {
    "reward": sum(1 - abs(pred[c]["liking"] - gold[c]["liking"]) / 8 for c in got) / n,
    "mae_liking": mae("liking"),
    "mae_novelty": mae("novelty"),
    "mae_purchase": mae("purchase_intent"),
    "times_hit": sum(gold[c]["times_of_10_min"] <= pred[c]["times_of_10"] <= gold[c]["times_of_10_max"] for c in got) / len(got) if got else None,
    "top_hit": None,
    "rank_corr": None,
    "answered": len(got) / n,
}
if len(got) == n:
    pl = [pred[c]["liking"] for c in ids]
    gl = [gold[c]["liking"] for c in ids]
    top_pred = max(range(n), key=lambda i: pl[i])
    result["top_hit"] = 1.0 if gl[top_pred] == max(gl) else 0.0
    result["rank_corr"] = spearman(pl, gl)
# Harbor reads rewards as numbers: a metric that does not apply is left out, not null.
result = {k: v for k, v in result.items() if v is not None}
json.dump(result, open(out_path, "w"))
print(json.dumps(result))

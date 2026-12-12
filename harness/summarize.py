"""One line per job: the mean of every metric the verifier wrote, errors, cost.
Trials that ended in an error are counted under errors and left out of every mean and of n.

    .venv/bin/python harness/summarize.py <jobs-dir> <prefix>     # jobs named "<prefix>-…"

Cost for Persona API rows is what the API charged (`usage.cost`); for bare-model rows it is
priced here from token counts at the model's list price (USD per 1M tokens).
"""
import glob
import json
import statistics
import sys

PRICES = {  # input, cached input, cache write, output
    "gpt-6.1-terra": (1.0, 0.05, 0.0, 5.0),
    "gpt-6.1-sol": (2.0, 0.10, 0.0, 10.0),
    "claude-opus-5": (5.0, 0.50, 6.25, 25.0),
}

jobs, prefix = sys.argv[1].rstrip("/"), sys.argv[2]
for job in sorted(glob.glob(f"{jobs}/{prefix}-*/")):
    metrics, cost, errors, n = {}, 0.0, 0, 0
    for path in glob.glob(f"{job}*/result.json"):
        t = json.load(open(path))
        if t.get("exception_info"):
            # A trial that crashed or timed out says nothing about the contestant.
            errors += 1
            continue
        n += 1
        for k, v in ((t.get("verifier_result") or {}).get("rewards") or {}).items():
            metrics.setdefault(k, []).append(v)
        a = t.get("agent_result") or {}
        model = (t.get("config") or {}).get("agent", {}).get("model_name")
        if a.get("cost_usd") is not None:
            cost += a["cost_usd"]
        elif model in PRICES:
            u = (a.get("metadata") or {}).get("usage") or {}
            pi, pc, pw, po = PRICES[model]
            fresh = u.get("input", 0) - u.get("cached", 0) - u.get("cache_write", 0)
            cost += (fresh * pi + u.get("cached", 0) * pc + u.get("cache_write", 0) * pw + u.get("output", 0) * po) / 1e6
    parts = []
    for k, v in metrics.items():
        se = statistics.stdev(v) / len(v) ** 0.5 if len(v) > 1 else 0
        parts.append(f"{k}={statistics.mean(v):.3f}±{se:.3f}(n={len(v)})")
    print(f"{job.split('/')[-2]:32} n={n} errors={errors} cost=${cost:.2f}  " + "  ".join(parts))

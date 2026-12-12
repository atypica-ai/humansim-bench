"""One line per job and study: the mean of every metric the verifier wrote, errors, cost.
Studies ask different questions, so their metrics are never averaged together. Trials that
ended in an error are counted under errors and left out of every mean and of n.

    .venv/bin/python harness/summarize.py <jobs-dir> <prefix>     # jobs named "<prefix>-…"

Cost for Persona API rows is what the API charged (`usage.cost`); for bare-model rows it is
priced here from token counts at the model's list price (USD per 1M tokens).
"""
import glob
import json
import re
import statistics
import sys

PRICES = {  # input, cached input, cache write, output
    "gpt-6.1-terra": (1.0, 0.05, 0.0, 5.0),
    "gpt-6.1-sol": (2.0, 0.10, 0.0, 10.0),
    "claude-opus-5": (5.0, 0.50, 6.25, 25.0),
}

jobs, prefix = sys.argv[1].rstrip("/"), sys.argv[2]
def study_of(task_name: str) -> str:
    # humansim/concept-test-zh-biscuit-2022-g1-p1 -> biscuit-2022
    m = re.search(r"concept-test-zh-(.+?)-(?:g\d+-)?p\d+$", task_name or "")
    return m.group(1) if m else (task_name or "?")


for job in sorted(glob.glob(f"{jobs}/{prefix}-*/")):
    by_study: dict[str, dict] = {}
    for path in glob.glob(f"{job}*/result.json"):
        t = json.load(open(path))
        st = by_study.setdefault(study_of(t.get("task_name")), {"metrics": {}, "cost": 0.0, "errors": 0, "n": 0})
        if t.get("exception_info"):
            # A trial that crashed or timed out says nothing about the contestant.
            st["errors"] += 1
            continue
        st["n"] += 1
        for k, v in ((t.get("verifier_result") or {}).get("rewards") or {}).items():
            st["metrics"].setdefault(k, []).append(v)
        a = t.get("agent_result") or {}
        model = (t.get("config") or {}).get("agent", {}).get("model_name")
        if a.get("cost_usd") is not None:
            st["cost"] += a["cost_usd"]
        elif model in PRICES:
            u = (a.get("metadata") or {}).get("usage") or {}
            pi, pc, pw, po = PRICES[model]
            fresh = u.get("input", 0) - u.get("cached", 0) - u.get("cache_write", 0)
            st["cost"] += (fresh * pi + u.get("cached", 0) * pc + u.get("cache_write", 0) * pw + u.get("output", 0) * po) / 1e6
    for study, st in sorted(by_study.items()):
        parts = []
        for k, v in st["metrics"].items():
            se = statistics.stdev(v) / len(v) ** 0.5 if len(v) > 1 else 0
            parts.append(f"{k}={statistics.mean(v):.3f}±{se:.3f}(n={len(v)})")
        print(f"{job.split('/')[-2]:32} {study:16} n={st['n']} errors={st['errors']} cost=${st['cost']:.2f}  " + "  ".join(parts))

"""Build one Harbor task per person from ConceptTest-ZH rows.

    python3 harness/concept_test/generate.py <out-dir> <rows.jsonl> [more.jsonl …]

Each task holds the person's profile, the concepts in the order they saw them, the person's
real scores (the verifier's answer key) and a reference answer: every concept at the average
score of all the other people in the given files.
"""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
out = Path(sys.argv[1])
rows = [json.loads(line) for f in sys.argv[2:] for line in Path(f).read_text().splitlines() if line]
gold = {r["id"]: {a["concept_id"]: a for a in r["responses"]} for r in rows}

if out.exists():
    shutil.rmtree(out)
for r in rows:
    d = out / r["id"]
    shutil.copytree(HERE / "template", d)
    (d / "task.toml").write_text((d / "task.toml").read_text().replace("{id}", r["id"]).replace("{study}", r["study"]))
    (d / "environment" / "profile.md").write_text(r["profile"] + "\n")
    (d / "environment" / "concepts.json").write_text(json.dumps(r["concepts"], ensure_ascii=False, indent=1))
    (d / "tests" / "gold.json").write_text(json.dumps(gold[r["id"]], indent=1))
    mean = {}
    for c in gold[r["id"]]:
        others = [g[c] for pid, g in gold.items() if pid != r["id"] and c in g]
        avg = lambda f: sum(o[f] for o in others) / len(others)
        mean[c] = {
            "liking": avg("liking"), "novelty": avg("novelty"), "purchase_intent": avg("purchase_intent"),
            "times_of_10": (avg("times_of_10_min") + avg("times_of_10_max")) / 2,
        }
    (d / "solution" / "others_mean.json").write_text(json.dumps(mean, indent=1))
print(f"{len(rows)} tasks in {out}")

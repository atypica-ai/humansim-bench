"""Build one Harbor task per person from ConceptTest-ZH rows.

    python3 harness/concept_test/generate.py <out-dir> <rows.jsonl> [more.jsonl …]

Each task holds the person's profile, the study's setting, questions and stimuli in the order
the person saw them (environment/task.json), the person's real answers (the verifier's answer
key) and a reference answer built without the profile: for every stimulus, what all the other
people of the same study in the given files answered on average (the mean of a scale or an
amount, the most common choice).
"""
import json
import shutil
import statistics
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
out = Path(sys.argv[1])
rows = [json.loads(line) for f in sys.argv[2:] for line in Path(f).read_text().splitlines() if line]
answers = {r["id"]: {a["stimulus_id"]: a["answers"] for a in r["responses"]} for r in rows}


def point(v):
    """A range answer ("3-4 times") counts as its midpoint."""
    return (v["min"] + v["max"]) / 2 if isinstance(v, dict) else v


def others_mean(r: dict) -> dict:
    peers = [p for p in rows if p["study"] == r["study"] and p["id"] != r["id"]]
    ref = {}
    for s in r["stimuli"]:
        ref[s["id"]] = {}
        for q in r["questions"]:
            vals = [answers[p["id"]][s["id"]][q["id"]] for p in peers if q["id"] in answers[p["id"]].get(s["id"], {})]
            if not vals:
                continue
            if q["type"] == "choice":
                ref[s["id"]][q["id"]] = Counter(vals).most_common(1)[0][0]
            elif q["type"] == "amount":
                ref[s["id"]][q["id"]] = statistics.median(vals)
            else:
                ref[s["id"]][q["id"]] = sum(point(v) for v in vals) / len(vals)
    return ref


if out.exists():
    shutil.rmtree(out)
for r in rows:
    d = out / r["id"]
    shutil.copytree(HERE / "template", d)
    (d / "task.toml").write_text((d / "task.toml").read_text().replace("{id}", r["id"]).replace("{study}", r["study"]))
    (d / "environment" / "profile.md").write_text(r["profile"] + "\n")
    task = {k: r[k] for k in ("setting", "questions", "primary", "stimuli")}
    (d / "environment" / "task.json").write_text(json.dumps(task, ensure_ascii=False, indent=1))
    gold = {"questions": r["questions"], "primary": r["primary"], "answers": answers[r["id"]]}
    (d / "tests" / "gold.json").write_text(json.dumps(gold, ensure_ascii=False, indent=1))
    (d / "solution" / "others_mean.json").write_text(json.dumps(others_mean(r), ensure_ascii=False, indent=1))
print(f"{len(rows)} tasks in {out}")

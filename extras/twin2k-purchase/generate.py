"""Build Harbor tasks for the Twin-2K-500 purchase questions: one real person, one task.

    cd <twin-data>    # the pinned download, with pricing_long_full.csv built (see README.md: fetch.sh, then pricing_full.py)
    python <this file> <development|holdout> <out-dir>

Each task gives a person's wave 1-3 survey answers (the profile) and the 40 purchase
questions that person saw in wave 4, in their order and at their prices. The agent writes
what the person answered; the verifier scores it against the person's real wave-4 answers.
The reference solution is the person's own answers to the same 40 questions three weeks
earlier, so the oracle agent scores the human ceiling.

The profile is wave_split's wave1_3_persona_text only. full_persona's persona_text carries
the wave-4 answers and is never read here except as the source of truth (pricing_long_full.csv).
Same input, same files: nothing here is random.
"""
import glob
import json
import os
import shutil
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "template"
DATASET = "LLM-Digital-Twin/Twin-2K-500"
REVISION = "f883165a3026fde855dfd448e0cd16443ab257b6"

which, out = sys.argv[1], Path(sys.argv[2])
split = json.load(open(HERE / "split.json"))
ids = {"development": split["developmentIds"], "holdout": split["holdoutIds"]}[which]
wanted = set(ids)

profile, retest = {}, {}
for f in sorted(glob.glob("raw/wave_split/chunks/*.parquet")):
    w = pd.read_parquet(f, columns=["pid", "wave1_3_persona_text", "wave4_Q_wave1_3_A"])
    for pid, text, raw in zip(w.pid.astype(str), w.wave1_3_persona_text, w["wave4_Q_wave1_3_A"]):
        if pid not in wanted:
            continue
        profile[pid] = text
        answers, slot = {}, 0
        for blk in json.loads(raw):
            if "Pricing" not in blk.get("BlockName", ""):
                continue
            for q in blk["Questions"]:
                if q.get("is_descriptive"):
                    continue
                slot += 1
                a = (q.get("Answers") or {}).get("SelectedByPosition")
                if a in (1, 2):
                    answers[f"purchase-{slot}"] = "yes" if a == 1 else "no"
        retest[pid] = answers
missing = sorted(wanted - set(profile))
if missing:
    sys.exit(f"no profile for {missing}")

d = pd.read_csv("pricing_long_full.csv")
d["pid"] = d["pid"].astype(str)
d = d[d.pid.isin(wanted)].sort_values(["pid", "slot"])

out.mkdir(parents=True, exist_ok=True)
for pid, g in d.groupby("pid"):
    questions = [
        {
            "id": f"purchase-{int(r.slot)}",
            "category": r.cat,
            "product": r.prod,
            "price": f"${r.price:.2f}",
            "text": (
                f"Please consider the following product category: {r.cat}. Suppose you are in a grocery store, "
                f"and you see the following product in that category: {r.prod}. The product is priced at: "
                f"${r.price:.2f}. Would you or would you not purchase this product?"
            ),
            "options": {"yes": "Yes, I would purchase the product", "no": "No, I would not purchase the product"},
        }
        for r in g.itertuples()
    ]
    if len(questions) != 40:
        sys.exit(f"{pid}: {len(questions)} questions, expected 40")
    gold = {f"purchase-{int(r.slot)}": "yes" if r.buy == 1 else "no" for r in g.itertuples()}
    oracle = retest[pid]
    if set(oracle) != set(gold):
        sys.exit(f"{pid}: retest answers cover {len(oracle)} of 40 questions")

    task = out / f"person-{pid}"
    if task.exists():
        shutil.rmtree(task)
    shutil.copytree(TEMPLATE, task)
    (task / "task.toml").write_text((task / "task.toml").read_text().replace("{pid}", pid).replace("{split}", which))
    (task / "environment" / "profile.md").write_text(profile[pid])
    (task / "environment" / "questions.json").write_text(json.dumps(questions, indent=1, ensure_ascii=False))
    (task / "tests" / "gold.json").write_text(json.dumps(gold, indent=1))
    (task / "solution" / "retest.json").write_text(json.dumps(oracle, indent=1))

print(f"{which}: {d.pid.nunique()} tasks written to {out} ({DATASET}@{REVISION[:7]})")

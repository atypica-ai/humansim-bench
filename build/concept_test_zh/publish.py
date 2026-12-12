"""Step 3: assemble the dataset rows and split them into the public and the private file.

    python3 build/concept_test_zh/publish.py

One row per person: the rewritten profile (rewrite.py), the concepts in the order the
person's group saw them (concepts.json, reworded by us), and the person's real scores.
Whole groups go to one side: the groups named in the private config's dev_groups are written
to datasets/concept-test-zh/data/dev.jsonl, the rest to .private/concept-test-zh/holdout.jsonl.
Nothing is written if a real name, the client's brand or a raw-id survives in any row.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / ".private/concept-test-zh"
cfg = json.loads((PRIVATE / "config.json").read_text())
people = json.loads((PRIVATE / "extracted.json").read_text())
profiles = json.loads((PRIVATE / "profiles.json").read_text())
concepts = json.loads((Path(__file__).parent / "concepts.json").read_text())

TIMES = {"1-2次": (1, 2), "3-4次": (3, 4), "5-6次": (5, 6), "7-8次": (7, 8), "9-10次": (9, 10)}
SEGMENT = {"大学生": "student", "白领": "office_worker"}
groups = sorted(cfg["groups"])

banned = [a for a, _ in cfg["replace"]] + cfg["staff_names"] + ["某品牌"]
for p in people:
    name = p["name"].strip()
    banned += [name] + ([name[1:]] if len(name) == 3 else [])

rows, leaks = {"dev": [], "holdout": []}, []
for p in people:
    key = f"{p['group']}-{p['seat']}"
    row = {
        "id": f"{cfg['study']}-g{groups.index(p['group']) + 1}-p{p['seat']}",
        "study": cfg["study"],
        "group": f"g{groups.index(p['group']) + 1}",
        "city": p["city"],
        "segment": SEGMENT[p["segment"]],
        "profile": profiles[key],
        "concepts": [{"id": c, "text": concepts[c]} for c in p["concept_order"]],
        "responses": [
            {
                "concept_id": c,
                "liking": int(p["scores"][c]["liking"]),
                "novelty": int(p["scores"][c]["novelty"]),
                "purchase_intent": int(p["scores"][c]["purchase_intent"]),
                "times_of_10_min": TIMES[p["scores"][c]["times_of_10"]][0],
                "times_of_10_max": TIMES[p["scores"][c]["times_of_10"]][1],
            }
            for c in p["concept_order"]
        ],
    }
    text = json.dumps(row, ensure_ascii=False)
    leaks += [(row["id"], b) for b in banned if b in text]
    if re.search(r"G\d-\d号", text):
        leaks.append((row["id"], "raw id"))
    rows["dev" if p["group"] in cfg["dev_groups"] else "holdout"].append(row)
if leaks:
    sys.exit(f"not written, leaks: {leaks}")


def write(path, items):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in items))


write(ROOT / "datasets/concept-test-zh/data/dev.jsonl", rows["dev"])
write(PRIVATE / "holdout.jsonl", rows["holdout"])
print(f"dev {len(rows['dev'])} (public), holdout {len(rows['holdout'])} (private)")

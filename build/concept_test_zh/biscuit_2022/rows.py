"""Biscuit 2022: step 3, the dataset rows.

    .venv/bin/python build/concept_test_zh/biscuit_2022/rows.py

One row per person: the rewritten profile (rewrite.py), the concepts in the order the person's
group saw them (concepts.json, reworded by us), the score sheet and the person's real scores.
Whole groups go to one split: the groups in the private config's dev_groups are "dev", the
rest "holdout".

Writes .private/concept-test-zh/rows/biscuit-2022.jsonl and biscuit-2022.banned.json (words
that must not appear in any public row; ../publish.py checks them).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PRIVATE = ROOT / ".private/concept-test-zh"
cfg = json.loads((PRIVATE / "biscuit-2022/config.json").read_text())
people = json.loads((PRIVATE / "biscuit-2022/extracted.json").read_text())
profiles = json.loads((PRIVATE / "biscuit-2022/profiles.json").read_text())
concepts = json.loads((Path(__file__).parent / "concepts.json").read_text())

TIMES = {"1-2次": (1, 2), "3-4次": (3, 4), "5-6次": (5, 6), "7-8次": (7, 8), "9-10次": (9, 10)}
SEGMENT = {"大学生": "student", "白领": "office_worker"}
SETTING = {
    "first": "你正在参加一场饼干座谈会。主持人发给每人一张评分表，接下来一款一款给大家看新饼干的产品介绍。先只看介绍，还没吃，每人自己在评分表上打分，不和别人商量。",
    "next": "主持人发下一张产品介绍。",
    "label": "产品 {id} 的介绍：",
}
QUESTIONS = [
    {"id": "liking", "text": "整体喜好度：1–9 分，1 特别不喜欢，5 一般，9 特别喜欢", "type": "scale", "min": 1, "max": 9, "step": 1},
    {"id": "novelty", "text": "新颖程度：1–9 分", "type": "scale", "min": 1, "max": 9, "step": 1},
    {"id": "purchase_intent", "text": "购买意愿：1–5 分，1 肯定不买，5 肯定会买", "type": "scale", "min": 1, "max": 5, "step": 1},
    {"id": "times_of_10", "text": "如果一个月吃 10 次饼干，有几次会吃它：0–10 次", "type": "scale", "min": 0, "max": 10, "step": 1},
]
groups = sorted(cfg["groups"])

banned = [a for a, _ in cfg["replace"]] + cfg["staff_names"] + ["某品牌"]
for p in people:
    name = p["name"].strip()
    banned += [name] + ([name[1:]] if len(name) == 3 else [])

rows = []
for p in people:
    key = f"{p['group']}-{p['seat']}"
    g = f"g{groups.index(p['group']) + 1}"
    rows.append({
        "id": f"{cfg['study']}-{g}-p{p['seat']}",
        "study": cfg["study"],
        "source": "focus_group",
        "group": g,
        "city": p["city"],
        "segment": SEGMENT[p["segment"]],
        "profile": profiles[key],
        "setting": SETTING,
        "questions": QUESTIONS,
        "primary": "liking",
        "stimuli": [{"id": c, "text": concepts[c]} for c in p["concept_order"]],
        "responses": [
            {
                "stimulus_id": c,
                "answers": {
                    "liking": int(p["scores"][c]["liking"]),
                    "novelty": int(p["scores"][c]["novelty"]),
                    "purchase_intent": int(p["scores"][c]["purchase_intent"]),
                    # The sheet asked for a bucket ("3-4次"), so the real answer is a range.
                    "times_of_10": dict(zip(("min", "max"), TIMES[p["scores"][c]["times_of_10"]])),
                },
            }
            for c in p["concept_order"]
        ],
        "split": "dev" if p["group"] in cfg["dev_groups"] else "holdout",
    })

out = PRIVATE / "rows"
out.mkdir(exist_ok=True)
(out / "biscuit-2022.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
(out / "biscuit-2022.banned.json").write_text(json.dumps(sorted(set(banned)), ensure_ascii=False))
print(f"{len(rows)} rows, dev {sum(r['split'] == 'dev' for r in rows)}")

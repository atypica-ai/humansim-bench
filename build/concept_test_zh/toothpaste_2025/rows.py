"""Toothpaste 2025: step 4, the dataset rows.

    .venv/bin/python build/concept_test_zh/toothpaste_2025/rows.py

One row per person: the redacted day 1-3 answers as the profile (redact_profiles.py), the eight
concepts (concepts.json, reworded by us) in the order the community saw them, three questions
and the person's real answers (read_scores.py). People are numbered in an order that does not
follow the agency's respondent ids; a fixed share of them is "dev", the rest "holdout".

Writes .private/concept-test-zh/rows/toothpaste-2025.jsonl and toothpaste-2025.banned.json.
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PRIVATE = ROOT / ".private/concept-test-zh"
HERE = Path(__file__).parent
cfg = json.loads((PRIVATE / "toothpaste-2025/config.json").read_text())
people = json.loads((PRIVATE / "toothpaste-2025/extracted.json").read_text())
profiles = json.loads((PRIVATE / "toothpaste-2025/profiles.json").read_text())
scores = json.loads((PRIVATE / "toothpaste-2025/scores.json").read_text())
made = json.loads((PRIVATE / "toothpaste-2025/redactions_made.json").read_text())
concepts = json.loads((HERE / "concepts.json").read_text())

STUDY = "toothpaste-2025"
SETTING = {
    "first": "你在参加一个 9 天的线上社区调研，每天在手机上回答一组题目，看不到别人的回答。前三天你已经讲了自己的生活和刷牙、护理口腔的习惯。今天开始，研究员一款一款给大家看牙膏的新产品概念，只有文字介绍，没有实物。每看一款，你按题目写下自己的看法。",
    "next": "下一款概念。",
    "label": "概念 {id}：",
}
QUESTIONS = [
    {"id": "score", "text": "给这个概念打分：1–5 分，5 分表示非常打动我、很想买，1 分表示一点也不打动我", "type": "scale", "min": 1, "max": 5, "step": 0.5},
    {"id": "would_try", "text": "愿不愿意买来试试", "type": "choice", "options": ["yes", "maybe", "no"], "labels": ["愿意", "看情况", "不愿意"]},
    {"id": "price_120g", "text": "如果这款牙膏一支 120g，你觉得它会卖多少钱（元）", "type": "amount", "unit": "元"},
]
ORDER = ["CA", "CB", "CC", "CD", "CE", "CF", "CG", "CH"]

order = sorted(people, key=lambda p: hashlib.sha1((STUDY + p["respondent"]).encode()).hexdigest())
rows, banned = [], set(cfg["client_terms"].split("、")) | {a for a, _ in cfg["fixed"]}
for i, p in enumerate(order):
    rid = p["respondent"]
    banned.add(rid)
    for old, new in made[rid]:
        if new == "（名字略）" and len(old) >= 2:
            banned.add(old)
            if len(old) == 3 and not old.isascii():
                banned.add(old[1:])
    answers = []
    for c in ORDER:
        s = scores[rid][c]
        a = {k: s[k] for k in ("score", "would_try", "price_120g") if s[k] is not None}
        answers.append({"stimulus_id": c, "answers": a})
    rows.append({
        "id": f"{STUDY}-p{i + 1:02d}",
        "study": STUDY,
        "source": "online_community",
        "city": p["city"],
        "profile": profiles[rid],
        "setting": SETTING,
        "questions": QUESTIONS,
        "primary": "score",
        "stimuli": [{"id": c, "text": concepts[c]} for c in ORDER],
        "responses": answers,
        "split": "dev" if i < cfg["dev_count"] else "holdout",
    })

out = PRIVATE / "rows"
out.mkdir(exist_ok=True)
(out / f"{STUDY}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
(out / f"{STUDY}.banned.json").write_text(json.dumps(sorted(b for b in banned if b), ensure_ascii=False))
print(f"{len(rows)} rows, dev {sum(r['split'] == 'dev' for r in rows)}")

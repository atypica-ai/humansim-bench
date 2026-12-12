"""Score one person's predicted answers against what they really answered.

reward            share of the 40 questions answered exactly as the person did; a missing or
                  unreadable answer counts as wrong
answered          share of questions with a readable answer
buy_share         share of readable answers that are "yes"
buy_share_person  share of the person's real answers that are "yes"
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

answers = {}
for qid in gold:
    v = raw.get(qid)
    if isinstance(v, str) and v.strip().lower() in ("yes", "no"):
        answers[qid] = v.strip().lower()

n = len(gold)
hits = sum(1 for qid, truth in gold.items() if answers.get(qid) == truth)
yes = sum(1 for v in answers.values() if v == "yes")
result = {
    "reward": hits / n,
    "answered": len(answers) / n,
    "buy_share": yes / len(answers) if answers else 0.0,
    "buy_share_person": sum(1 for v in gold.values() if v == "yes") / n,
}
json.dump(result, open(out_path, "w"))
print(json.dumps(result))

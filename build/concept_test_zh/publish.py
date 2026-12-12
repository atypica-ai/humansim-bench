"""Last step: merge every study's rows and write the public and the private file.

    .venv/bin/python build/concept_test_zh/publish.py

Reads .private/concept-test-zh/rows/<study>.jsonl (each study's rows.py writes it, with a
"split" field) and <study>.banned.json. Rows in the "dev" split go to
datasets/concept-test-zh/data/dev.jsonl, the rest to .private/concept-test-zh/holdout.jsonl.
Nothing is written if a study's banned word (real names, the client's names, raw ids) appears
in one of its public rows. A banned word in Latin letters counts only as a word of its own.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / ".private/concept-test-zh"
ROWS = PRIVATE / "rows"

rows, banned = [], {}
for f in sorted(ROWS.glob("*.jsonl")):
    rows += [json.loads(line) for line in f.read_text().splitlines() if line]
    banned[f.stem] = json.loads((ROWS / f"{f.stem}.banned.json").read_text())


def found(word: str, text: str) -> bool:
    if re.fullmatch(r"[A-Za-z0-9 .]+", word):
        return re.search(rf"(?<![A-Za-z0-9]){re.escape(word)}(?![A-Za-z0-9])", text) is not None
    return word in text


split = {"dev": [], "holdout": []}
leaks = []
for r in rows:
    s = r.pop("split")
    if s == "dev":
        text = json.dumps(r, ensure_ascii=False)
        leaks += [(r["id"], b) for b in banned[r["study"]] if found(b, text)]
    split[s].append(r)
if leaks:
    sys.exit(f"not written, leaks: {leaks}")


def write(path, items):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in items))


write(ROOT / "datasets/concept-test-zh/data/dev.jsonl", split["dev"])
write(PRIVATE / "holdout.jsonl", split["holdout"])
for s, items in split.items():
    studies = {}
    for r in items:
        studies[r["study"]] = studies.get(r["study"], 0) + 1
    print(s, len(items), studies)

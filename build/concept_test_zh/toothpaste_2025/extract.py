"""Toothpaste 2025 (a 9-day online community, 40 people): step 1, read each person's answers.

    .venv/bin/python build/concept_test_zh/toothpaste_2025/extract.py

Reads, all private:
  raw/sheets/<config.sheet>                 the community export, one person per row ("源数据" sheet)
  concept-test-zh/toothpaste-2025/config.json   which file, the client's names, fixed replacements

Writes .private/concept-test-zh/toothpaste-2025/extracted.json, per person:
  profile_raw  days 1-3 as question + answer, the person's own words, not yet redacted
  scores       per concept (CA-CH): the whole answer, and a first rule-based reading of the
               1-5 score and the price named for 120 g. read_scores.py makes the final reading.

Days 4-5 are the concepts; nothing from day 4 on goes into the profile.
"""
import json
import re
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[3]
PRIVATE = ROOT / ".private/concept-test-zh/toothpaste-2025"
cfg = json.loads((PRIVATE / "config.json").read_text())
book = openpyxl.load_workbook(ROOT / ".private/raw/sheets" / cfg["sheet"], read_only=True, data_only=True)
rows = [list(r) for r in book["源数据"].iter_rows(values_only=True)]
head, rows = rows[0], [r for r in rows[1:] if r[0]]

QUESTIONS = json.loads((Path(__file__).parent / "questions.json").read_text())
PROFILE_COLS = range(11, 34)  # day 1 self-introduction .. day 3; column 10 is the welcome note
CONCEPT_COLS = {c: 34 + i for i, c in enumerate(["CA", "CB", "CC", "CD", "CE", "CF", "CG", "CH"])}


CN = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5}


def items(answer: str) -> dict[int, str]:
    """Split an answer into its numbered items. People number them "1、" "1." "1。" "1，" or
    run the number straight into the text ("1。52。清凉" is item 1 = "5"), so a marker only
    counts when it is the next number in sequence."""
    marks = [(m.start(), m.end(), int(m.group(1))) for m in re.finditer(r"(?<![\d.])(\d{1,2})\s*[、.．。，,:：]?", answer)]
    found, want = {}, 1
    for i, (s0, e0, n) in enumerate(marks):
        if n != want:
            continue
        nxt = next((m for m in marks[i + 1:] if m[2] == want + 1), None)
        found[want] = answer[e0:nxt[0] if nxt else len(answer)]
        want += 1
    return found


def score(answer: str) -> float | None:
    first = items(answer).get(1, "")[:60]
    m = re.search(r"([1-5])\s*[。.．点]\s*5", first) or re.search(r"([一二三四五])点五", first)
    if m:
        return (CN.get(m.group(1)) or int(m.group(1))) + 0.5
    m = re.search(r"[1-5]|[一二两三四五](?=分|星)", first)
    if not m:
        return None
    return float(CN.get(m.group(0)) or int(m.group(0)))


def price(answer: str) -> float | None:
    text = items(answer).get(11, "")
    text = re.sub(r"120\s*(?:g|克|G)?|每支|1\s*支", " ", text)
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:元|块)?\s*[-~—到至]\s*(\d+(?:\.\d+)?)", text)
    if m:
        return (float(m.group(1)) + float(m.group(2))) / 2
    m = re.search(r"\d+(?:\.\d+)?", text)
    return float(m.group(0)) if m else None


out = []
for r in rows:
    city = str(r[2]).replace("城区", "")
    blocks = [f"基本信息：{city}，{r[5]}，{r[4]}，{r[6]}；平时用的牙膏品牌：{r[7]}"]
    for c in PROFILE_COLS:
        a = str(r[c] or "").strip()
        if not a:
            continue
        title, q = QUESTIONS[str(c)]
        blocks.append(f"【{title}】\n问题：{q}\n回答：{a}")
    scores = {}
    for cid, col in CONCEPT_COLS.items():
        a = str(r[col] or "")
        scores[cid] = {"score": score(a), "price_120g": price(a), "answer": a}
    out.append({"respondent": str(r[0]), "city": city, "profile_raw": "\n\n".join(blocks), "scores": scores})

(PRIVATE / "extracted.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
missing = [(p["respondent"], c, k) for p in out for c, s in p["scores"].items() for k, v in s.items() if k != "answer" and v is None]
print(f"{len(out)} people; profile chars {min(len(p['profile_raw']) for p in out)}-{max(len(p['profile_raw']) for p in out)}; the rule could not read {len(missing)} values (read_scores.py reads them again)")
for m in missing if "-v" in __import__("sys").argv else []:
    print("  missing", m)
if len(__import__("sys").argv) > 1:  # show what was read, to check by eye
    for p in out:
        for c, sc in p["scores"].items():
            print(p["respondent"], c, sc["score"], sc["price_120g"])

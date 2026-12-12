"""Step 1: pull each respondent's own warm-up talk and concept-stage scores out of the raw material.

    python3 build/concept_test_zh/extract.py

Reads (all private, in .private/):
  raw/txt/<hash>.txt                        focus-group transcripts as plain text
  concept-test-zh/biscuit-2022/score_sheet_cells.json    the study's score sheet (xlsx_cells.py output)
  concept-test-zh/biscuit-2022/config.json               which transcript is which group, the order each group
                                            saw the concepts in, score-sheet columns, and the names
                                            to replace (the client's brand, staff)
Writes .private/concept-test-zh/biscuit-2022/extracted.json: per person, the moderator's questions and the
person's own answers before the concept section, and the scores they wrote on their private
sheet before tasting and before the group discussed. Real names become ids here; nothing
this script writes is published as is (see rewrite.py).
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PRIVATE = ROOT / ".private"
cfg = json.loads((PRIVATE / "concept-test-zh/biscuit-2022/config.json").read_text())
cells = json.loads((PRIVATE / "concept-test-zh/biscuit-2022/score_sheet_cells.json").read_text())
# Concept-stage block per concept: liking, novelty, purchase intent, times of 10, expected price.
FIELDS = ["liking", "novelty", "purchase_intent", "times_of_10", "price"]


def col_index(col):
    n = 0
    for ch in col:
        n = n * 26 + ord(ch) - 64
    return n


def col_name(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


# The sheet lists people group by group; the order within a group is the seat number in the transcript.
people, group = [], None
for row in range(4, 70):
    g = (cells.get(f"B{row}") or "").strip()
    name = (cells.get(f"C{row}") or "").strip()
    if g in ("满分", "平均分"):
        continue
    if g.startswith("G"):
        group, seat = g, 0
    if not name or not group:
        continue
    seat += 1
    scores = {}
    for cid, start in cfg["concept_columns"].items():
        base = col_index(start)
        scores[cid] = {f: cells.get(f"{col_name(base + i)}{row}") for i, f in enumerate(FIELDS)}
    people.append({"group": group, "seat": seat, "name": name, "scores": scores})

names = {p["name"]: f"{p['group']}-{p['seat']}号" for p in people}
names.update({n: "主持人" for n in cfg["staff_names"]})


def scrub(text):
    for real, code in names.items():
        text = text.replace(real, code)
        if len(real) == 3:  # people are often called by the given name alone
            text = text.replace(real[1:], code)
    for real, fake in cfg["replace"]:
        text = text.replace(real, fake)
    return text


records = []
for gid, h in cfg["transcripts"].items():
    lines = [scrub(l.strip()) for l in (PRIVATE / f"raw/txt/{h}.txt").read_text(errors="ignore").splitlines() if l.strip()]
    end = next(i for i, l in enumerate(lines) if re.search(cfg["warmup_end_pattern"], l))
    warm = lines[:end]
    for p in [p for p in people if p["group"] == gid]:
        me, own = str(p["seat"]), []
        for i, l in enumerate(warm):
            if re.match(rf"^{me}[：:]", l):
                prev = next((warm[j] for j in range(i - 1, -1, -1) if re.match(r"^M[：:]", warm[j])), None)
                if prev and (not own or own[-1] != "主持人：" + prev[2:]):
                    own.append("主持人：" + prev[2:])
                own.append("我：" + l[2:])
        records.append({
            "group": gid, "seat": p["seat"], "name": p["name"],
            "city": cfg["groups"][gid][0], "segment": cfg["groups"][gid][1],
            "warmup": own, "concept_order": list(cfg["concept_order"][gid]), "scores": p["scores"],
        })
    print(gid, "warm-up ends before:", lines[end][:60])
(PRIVATE / "concept-test-zh/biscuit-2022/extracted.json").write_text(json.dumps(records, ensure_ascii=False, indent=1))
print(len(records), "people")

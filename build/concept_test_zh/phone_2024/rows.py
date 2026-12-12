"""Phone 2024: step 2, the dataset rows.

    .venv/bin/python harness/with_env.py <env names> -- .venv/bin/python build/concept_test_zh/phone_2024/rows.py

One row per person whose scores are in the transcript (extract.py found them and every check
passed, or config.json's "exclude" does not name them):
  profile    a header from the agency's staff table, then the interview up to the moment the
             moderator first shows anything to evaluate, in the person's and the moderator's
             own words, de-identified (../redact.py)
  stimuli    the features this person scored, in the order they heard them (features.json:
             written once by us, the same for everyone, so no row carries a moderator's aside
             such as "you gave it 6, 3, 3")
  responses  attraction, novelty and usefulness, 0-10, as first said; a feature whose scores
             are not in the transcript is left out

Writes .private/concept-test-zh/rows/phone-2024.jsonl and phone-2024.banned.json, and
phone-2024/redactions_made.json for a person to check.
"""
import asyncio
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
from redact import redact_all  # noqa: E402

PRIVATE = ROOT / ".private/concept-test-zh"
cfg = json.loads((PRIVATE / "phone-2024/config.json").read_text())
people = json.loads((PRIVATE / "phone-2024/extracted.json").read_text())
features = {k: v for k, v in json.loads((HERE / "features.json").read_text()).items() if not k.startswith("_")}

STUDY = "phone-2024"
SETTING = {
    "first": "访谈进行到后半段。主持人发给你一张打分表，接下来一个一个口头介绍手机的新功能，每听完一个，你先在表上给它打三项分，再聊为什么。",
    "next": "主持人介绍下一个功能。",
    "label": "功能 {id}：",
}
QUESTIONS = [
    {"id": "attraction", "text": "吸引力：看到这个功能，它有多吸引你，0–10 分", "type": "scale", "min": 0, "max": 10, "step": 1},
    {"id": "novelty", "text": "新颖性：它有多新，0–10 分", "type": "scale", "min": 0, "max": 10, "step": 1},
    {"id": "usefulness", "text": "实用性：在你的实际生活里有多实用，0–10 分", "type": "scale", "min": 0, "max": 10, "step": 1},
]


def feature_id(name: str) -> str:
    hits = [k for k, f in features.items() if any(key in name for key in f["keys"])]
    assert len(hits) == 1, (name, hits)
    return hits[0]


def interview_before_stimuli(h: str, start: int) -> str:
    lines = (ROOT / f".private/raw/txt/{h}.txt").read_text(errors="ignore").splitlines()[: start - 1]
    first = next(i for i, l in enumerate(lines) if re.match(r"^(M\d?|主持人\d?)[：:]", l))  # skip the cover page
    out = []
    for l in lines[first:]:
        l = l.strip()
        if not l:
            continue
        l = re.sub(r"^(M\d?|主持人\d?)[：:]", "主持人：", l)
        l = re.sub(r"^1[：:]", "受访者：", l)
        out.append(l)
    return "\n".join(out)


def header(p: dict) -> str:
    return (
        f"基本信息：{p['常驻城市']}，{p['性别']}，{p['年龄段']} 岁，{p['职业']}；"
        f"现在用的手机：{p['当前设备型号']}，上一台：{p['上一台设备型号']}\n\n"
        "以下是一场约三小时的一对一访谈的前半段（访谈后半段的产品评价没有放进来）。"
    )


keep = []
for p in people:
    if p["hash"] in cfg.get("exclude", {}) or p["problems"]:
        continue
    scored = [f for f in p["read"]["features"] if f["scores"] is not None]
    if not scored:
        continue
    keep.append(p)

texts = {p["hash"]: f"{header(p)}\n\n{interview_before_stimuli(p['hash'], p['read']['stimuli_start'])}" for p in keep}
done, made = asyncio.run(redact_all(texts, cfg["client_terms"], [tuple(f) for f in cfg["fixed"]], cfg.get("keep", [])))
for h, fixes in cfg.get("after", {}).items():
    for old, new in fixes:
        assert old in done[h], (h, old)
        done[h] = done[h].replace(old, new)
(PRIVATE / "phone-2024/redactions_made.json").write_text(json.dumps(made, ensure_ascii=False, indent=1))

order = sorted(keep, key=lambda p: hashlib.sha1((STUDY + p["hash"]).encode()).hexdigest())
rows = []
banned = set(cfg["client_terms"].split("、")) | {a for a, _ in cfg["fixed"]}
for i, p in enumerate(order):
    name = p["笔录中被访者姓名"]
    banned |= {name, name[1:]} | {old for old, new in made[p["hash"]] if new == "（名字略）" and len(old) >= 2 and not old.isascii()}
    heard = sorted(p["read"]["features"], key=lambda f: f["desc_from"])
    stimuli, responses = [], []
    for f in heard:
        fid = feature_id(f["name"])
        if f["scores"] is None:
            continue
        stimuli.append({"id": fid, "text": features[fid]["text"]})
        responses.append({"stimulus_id": fid, "answers": dict(zip(("attraction", "novelty", "usefulness"), f["scores"]))})
    rows.append({
        "id": f"{STUDY}-p{i + 1:02d}",
        "study": STUDY,
        "source": "interview",
        "city": p["常驻城市"],
        "profile": done[p["hash"]],
        "setting": SETTING,
        "questions": QUESTIONS,
        "primary": "attraction",
        "stimuli": stimuli,
        "responses": responses,
        "split": "dev" if i < cfg["dev_count"] else "holdout",
    })

out = PRIVATE / "rows"
out.mkdir(exist_ok=True)
(out / f"{STUDY}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
(out / f"{STUDY}.banned.json").write_text(json.dumps(sorted(b for b in banned if b), ensure_ascii=False))
print(f"{len(rows)} rows, dev {sum(r['split'] == 'dev' for r in rows)}; features scored {sum(len(r['responses']) for r in rows)}; "
      f"profile chars {min(len(r['profile']) for r in rows)}-{max(len(r['profile']) for r in rows)}")

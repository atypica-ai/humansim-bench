"""Phone 2024 (13 one-on-one interviews with female university students, about 3 hours each):
step 1, find in each transcript where the stimuli start, each feature the moderator read out,
and the three scores the person said for it.

    .venv/bin/python harness/with_env.py <env names> -- .venv/bin/python build/concept_test_zh/phone_2024/extract.py

A model reads each whole transcript with line numbers and points at lines; it does not copy
text. Everything it points at is then checked here against the transcript: the score line
must be said by whom the model says (the respondent, or the moderator reading the person's
paper sheet aloud) and must contain the three numbers, in order, all within 0-10. A transcript where a
check fails is listed and left out until a person has looked at it (overrides in config.json).

Reads, all private: raw/txt/<hash>.txt, raw/txt/_index.tsv, raw/sheets/<staff table>,
concept-test-zh/phone-2024/config.json.
Writes .private/concept-test-zh/phone-2024/extracted.json; model answers are cached in
model_reads.json.
"""
import asyncio
import json
import re
import sys
from pathlib import Path

import httpx
import openpyxl

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "harness"))
from agents.models import call_gpt  # noqa: E402

PRIVATE = ROOT / ".private/concept-test-zh/phone-2024"
RAW = ROOT / ".private/raw"
MODEL = "gpt-6.1-sol"
cfg = json.loads((PRIVATE / "config.json").read_text())

FIND = """下面是一场手机用户一对一深访的笔录，每行前面是行号。M、M2、M3、主持人 是主持人，"1：" 是受访者。

访谈前大半段聊受访者的生活、学习、消费、用手机的情况；后面主持人开始拿出东西让受访者评价：手机外观、摄像头模组、后盖、尺寸模型、功能介绍等。

请找出：
1. stimuli_start：主持人第一次拿出东西（图片、手机模型、卡片、功能介绍）让受访者评价的那一行的行号。之前的内容只是聊天。
2. features：主持人逐个口头介绍新功能、请受访者按「吸引力、新颖性、实用性」三项打 0-10 分的那一段。对每个功能给出：
   - no：主持人说的功能编号（如"第10个功能"就是 10；没说编号就按介绍顺序从 1 编）
   - name：功能的简短名字，用你自己的话，10 个字以内
   - desc_from、desc_to：主持人介绍这个功能的起止行号（只含主持人的介绍，不含受访者的话）
   - score_line：第一次完整说出这个功能三个分数的那一行。通常是受访者的行；受访者把分数写在纸上没念、由主持人照着纸念出来的（"你打的是 7、8、8"），就是主持人的那一行。笔录里找不到三个分数就是 null
   - scores：那一行里的三个分数，按吸引力、新颖性、实用性的顺序，用阿拉伯数字（"全10分"就是 [10, 10, 10]，"558" 就是 [5, 5, 8]）；如果受访者后来改了分，仍然取第一次说的
   - by：分数是谁说出来的，"respondent" 或 "moderator"
   - note：有特殊情况时写一句（例如三个分数的顺序不是吸引力、新颖性、实用性；分数超出 0-10）
3. hardware_rank：主持人让受访者给三个硬件功能（实体按键、背部副屏、生物信息/心电检测）排序的地方：
   - line：受访者说出排序的那一行；order：从最喜欢到最不喜欢，用"实体按键""副屏""健康检测"三个词。没有就 null。

只输出一个 JSON 对象，不要别的文字：
{{"stimuli_start": 行号, "features": [{{"no": 10, "name": "...", "desc_from": 行号, "desc_to": 行号, "score_line": 行号或null, "scores": [a, b, c] 或 null, "by": "respondent", "note": ""}}], "hardware_rank": {{"line": 行号, "order": ["...", "...", "..."]}} 或 null}}

<transcript>
{text}
</transcript>"""


def load_lines(h: str) -> list[str]:
    return [l.rstrip() for l in (RAW / f"txt/{h}.txt").read_text(errors="ignore").splitlines()]


async def read(client, h, lines, cache):
    if h in cache:
        return
    numbered = "\n".join(f"{i + 1}\t{l}" for i, l in enumerate(lines))
    for _ in range(3):
        reply, usage = await call_gpt(client, MODEL, "", [{"role": "user", "content": FIND.format(text=numbered)}])
        m = re.search(r"\{.*\}", reply, re.S)
        try:
            cache[h] = json.loads(m.group())
            cache[h]["_usage"] = usage
            return
        except (AttributeError, ValueError):
            continue


def check(lines: list[str], r: dict) -> list[str]:
    problems = []
    for f in r["features"]:
        if f["scores"] is None:
            continue
        line = lines[f["score_line"] - 1] if f["score_line"] else ""
        speaker = "respondent" if re.match(r"^1[：:]", line) else "moderator" if re.match(r"^(M\d?|主持人\d?)[：:]", line) else "?"
        if speaker != f.get("by"):
            problems.append(f"feature {f['no']}: line {f['score_line']} is said by the {speaker}, not the {f.get('by')}")
        want = f["scores"]
        if not all(isinstance(x, int) and 0 <= x <= 10 for x in want):
            problems.append(f"feature {f['no']}: scores out of range {want}")
        nums = [int(x) for x in re.findall(r"\d+", line.replace("十", "10"))]
        digits = [int(c) for c in "".join(re.findall(r"\d{3}", line))]  # "558" said as one number
        if not any(seq[i:i + 3] == want for seq in (nums, digits) for i in range(len(seq))) and not (
            want == [10, 10, 10] and re.search(r"全\s*(10|满)|三个\s*10|满分", line)
        ):
            problems.append(f"feature {f['no']}: {want} not in line {f['score_line']}: {line[:60]}")
    return problems


def main():
    index = dict(l.split("\t") for l in (RAW / "txt/_index.tsv").read_text().splitlines() if "\t" in l)
    by_name = {Path(p).name: h for h, p in index.items()}
    book = openpyxl.load_workbook(RAW / "sheets" / cfg["staff_sheet"], read_only=True, data_only=True)
    rows = [list(r) for r in book["Sheet1"].iter_rows(values_only=True)]
    head = rows[0]
    col = {name: head.index(name) for name in ("笔录名称", "常驻城市", "性别", "年龄段", "职业", "当前设备型号", "上一台设备型号", "笔录中被访者姓名")}
    people = []
    for r in rows[1:]:
        h = by_name.get(str(r[col["笔录名称"]]).strip())
        if h in cfg["transcripts"]:
            people.append({"hash": h, **{k: str(r[i] or "").strip() for k, i in col.items()}})
    assert len(people) == len(cfg["transcripts"]), (len(people), "transcripts not matched to the staff table")

    cache_path = PRIVATE / "model_reads.json"
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    texts = {p["hash"]: load_lines(p["hash"]) for p in people}

    async def run():
        async with httpx.AsyncClient(timeout=600) as client:
            await asyncio.gather(*(read(client, h, texts[h], cache) for h in texts))

    asyncio.run(run())
    cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1))

    out = []
    for p in people:
        h = p["hash"]
        r = cache[h]
        fixes = cfg.get("overrides", {}).get(h, {})
        for f in r["features"]:
            f.update(fixes.get(str(f["no"]), {}))
        problems = check(texts[h], r)
        n_scored = sum(f["scores"] is not None for f in r["features"])
        print(f"{h} start={r['stimuli_start']} features={len(r['features'])} scored={n_scored} rank={'yes' if r.get('hardware_rank') else 'no'}")
        for x in problems:
            print("   ", x)
        out.append({**p, "read": r, "problems": problems})
    (PRIVATE / "extracted.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


main()

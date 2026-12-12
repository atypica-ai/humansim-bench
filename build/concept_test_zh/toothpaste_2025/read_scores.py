"""Toothpaste 2025: step 2, read each concept answer into numbers.

    .venv/bin/python harness/with_env.py <env names> -- .venv/bin/python build/concept_test_zh/toothpaste_2025/read_scores.py

People wrote their answers by hand, numbered in many ways ("1、" "1。" "1，", or none), and
some copied the question text in first, so a rule alone misreads them. Three readers read every
answer: the rule in extract.py and two models. A value is kept when at least two readers found
the same value: the two models agree, and the rule either agrees or found nothing (the common
case of an answer the rule cannot parse). Everything
else goes to review.tsv; its value is taken from overrides.json, which a person fills in after
reading the answer. Nothing goes into the dataset unchecked.

Reads and writes .private/concept-test-zh/toothpaste-2025/: extracted.json -> scores.json,
review.tsv; overrides.json is read if present. Model answers are cached in model_reads.json.
"""
import asyncio
import json
import re
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "harness"))
from agents.models import call_gpt  # noqa: E402

PRIVATE = ROOT / ".private/concept-test-zh/toothpaste-2025"
MODELS = ["gpt-6.1-terra", "gpt-6.1-sol"]
PRICES = {"gpt-6.1-terra": (1, 5), "gpt-6.1-sol": (2, 10)}  # $ per 1M input / output tokens

ASK = """下面是一位受访者对一个牙膏产品概念的书面回答。题目依次是：
1. 给这个概念打分，1-5 分，5 分表示非常打动我（可以有半分，如 4.5）
……
9. 是否愿意购买/尝试，为什么
……
11. 如果这款牙膏 120g 一支，你觉得会卖多少钱

请从回答里读出三项，只输出一行 JSON，不要别的文字：
{{"score": 打分数字或 null, "price_120g": 价格数字或 null（说的是区间就取中点）, "would_try": "yes" / "maybe" / "no" / null}}
只按受访者写的读，没写就填 null，不要推测。

<answer>
{answer}
</answer>"""


async def read_all(people: list[dict], model: str) -> dict:
    cache_path = PRIVATE / f"model_reads.{model}.json"
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    sem = asyncio.Semaphore(16)
    cost = {"input": 0, "output": 0}

    async def one(client, key, answer):
        if key in cache:
            return
        async with sem:
            for _ in range(3):
                reply, usage = await call_gpt(client, model, "", [{"role": "user", "content": ASK.format(answer=answer)}])
                cost["input"] += usage["input"]
                cost["output"] += usage["output"]
                m = re.search(r"\{.*\}", reply, re.S)
                try:
                    cache[key] = json.loads(m.group())
                    return
                except (AttributeError, ValueError):
                    continue

    async with httpx.AsyncClient(timeout=120) as client:
        await asyncio.gather(*(
            one(client, f"{p['respondent']}/{c}", s["answer"])
            for p in people for c, s in p["scores"].items() if s["answer"].strip()
        ))
    cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=0))
    pi, po = PRICES[model]
    print(f"{model} tokens: {cost}  (~${cost['input'] / 1e6 * pi + cost['output'] / 1e6 * po:.2f})")
    return cache


def main():
    people = json.loads((PRIVATE / "extracted.json").read_text())
    reads = [asyncio.run(read_all(people, m)) for m in MODELS]
    overrides_path = PRIVATE / "overrides.json"
    overrides = json.loads(overrides_path.read_text()) if overrides_path.exists() else {}
    out, review = {}, []
    for p in people:
        rid = p["respondent"]
        out[rid] = {}
        for c, s in p["scores"].items():
            key = f"{rid}/{c}"
            m1, m2 = (r.get(key, {}) for r in reads)
            row = {"would_try": m2.get("would_try") if m1.get("would_try") == m2.get("would_try") else None}
            for f in ("score", "price_120g"):
                num = lambda v: float(v) if isinstance(v, (int, float)) else None
                rule, a, b = s[f], num(m1.get(f)), num(m2.get(f))
                if f"{key}/{f}" in overrides:
                    row[f] = overrides[f"{key}/{f}"]
                elif a == b and rule in (None, a):
                    row[f] = a
                else:
                    row[f] = None
                    review.append((key, f, rule, a, b, s["answer"].replace("\n", " ").replace("\t", " ")))
            out[rid][c] = row
    (PRIVATE / "scores.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    with open(PRIVATE / "review.tsv", "w") as f:
        f.write("key\tfield\trule\t" + "\t".join(MODELS) + "\tanswer\n")
        for r in review:
            f.write("\t".join(map(str, r)) + "\n")
    n_score = sum(v["score"] is not None for d in out.values() for v in d.values())
    n_price = sum(v["price_120g"] is not None for d in out.values() for v in d.values())
    print(f"{len(out)} people; score read {n_score}/320, price read {n_price}/320; to review {len(review)}")


main()

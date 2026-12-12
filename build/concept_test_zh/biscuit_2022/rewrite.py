"""Step 2: retell each person's warm-up talk as a profile in our own words.

    .venv/bin/python harness/with_env.py MODEL_API_KEY MODEL_OPENAI_BASE_URL -- \
      .venv/bin/python build/concept_test_zh/rewrite.py

The raw transcript is not published. A model retells what the person said about themselves as
a third-person profile: every fact, habit, preference and reason stays; anything that could
point to the person (name, employer, school) or to the study's client becomes a general
description. One request per person; finished profiles are kept in
.private/concept-test-zh/biscuit-2022/profiles.json, so a rerun only does what is missing. Profiles that go into
the public file are read by a person first and edited there by hand where a detail still
narrows down to one individual.
"""
import asyncio
import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "harness"))
from agents.models import call_gpt  # noqa: E402

MODEL = "gpt-6.1-sol"
PRIVATE = ROOT / ".private/concept-test-zh/biscuit-2022"
INSTRUCTIONS = """你在为一个公开数据集整理受访者资料。输入是一位真实受访者在一场饼干座谈会开场阶段的问答：主持人的问题，和这个人自己的回答（标"我"）。

把它改写成一份第三人称的人物资料，中文，用"她/他"或"这个人"称呼，不起名字。

必须做到：
1. 这个人说到的每一件事都保留：身份、职业或专业、爱好、生活状态、什么时候吃饼干、吃多少、最近变多还是变少和原因、喜欢和不喜欢的饼干及理由、怎么挑、在哪买、价格看法、对新品的态度。不要为了简短而删内容，不要合并成笼统的概括。
2. 不添加输入里没有的事实，不推测，不评价这个人。主持人说的话不算这个人的观点，除非她明确同意了。
3. 这个人提到的市面品牌和产品名照原样保留。出现"某品牌…"的地方，改成对那类产品的普通描述（例如"蘑菇造型的巧克力饼干"），不要保留"某品牌"三个字。
4. 可能认出这个人的细节换成一般说法：不出现任何人名；具体的学校、医院、公司、单位名称换成类型（例如"本地一所大学""一家三甲医院"）；年龄、职业、专业、城市保留。学校只写层次（大学、专科、中学），不写办学特色；具体职务、头衔、获奖、精确的体重这类能缩小到一个人的细节，写成一般说法。
5. 保留这个人说话的特点：在资料最后单独写一段"说话方式"，说明她话多还是话少、直接还是含糊、爱不爱举例，并用自己的话转述一两句最能代表她的说法。不要逐字引用原话。
6. 只写这个人说过的。她没说到的方面直接不写，不要写"没有说明""没有提到"这类话。不要提座谈会的分组、座位号或编号。
7. 只输出人物资料正文，用几个短段落，不用标题和列表符号以外的格式。"""


async def one(client, sem, p):
    text = f"城市：{p['city']}\n\n" + "\n".join(p["warmup"])
    async with sem:
        reply, usage = await call_gpt(client, MODEL, INSTRUCTIONS, [{"role": "user", "content": text}])
    return reply.strip(), usage


async def main():
    people = json.loads((PRIVATE / "extracted.json").read_text())
    path = PRIVATE / "profiles.json"
    done = json.loads(path.read_text()) if path.exists() else {}
    todo = [p for p in people if f"{p['group']}-{p['seat']}" not in done]
    sem = asyncio.Semaphore(6)
    tokens = {"input": 0, "output": 0}
    async with httpx.AsyncClient(timeout=300) as client:
        for p, (text, usage) in zip(todo, await asyncio.gather(*(one(client, sem, p) for p in todo))):
            done[f"{p['group']}-{p['seat']}"] = text
            tokens["input"] += usage["input"]
            tokens["output"] += usage["output"]
    path.write_text(json.dumps(done, ensure_ascii=False, indent=1))
    print(f"{len(todo)} rewritten, {len(done)} total, tokens {tokens}")


asyncio.run(main())

"""Remove what identifies a person or a company from a respondent's own words, and keep the rest
word for word.

A model only finds the identifiers: names, accounts, schools, employers, exact addresses, the
research agency, the study's client. It returns each one with a generic substitute, and the
replacement itself is done here by plain string replacement, so nothing else in the text can
change. Each chunk goes through two rounds: find, replace, then look again at the result.

Results are cached in .private/concept-test-zh/redactions.json by chunk text, so a rerun only
asks about text it has not seen.
"""
import asyncio
import hashlib
import json
import re
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "harness"))
from agents.models import call_gpt  # noqa: E402

MODEL = "gpt-6.1-sol"
CHUNK_CHARS = 12_000
CACHE = ROOT / ".private/concept-test-zh/redactions.json"

FIND = """下面是一位市场调研受访者的原话（可能夹着主持人的话）。这段文字要公开，请找出里面能认出具体某个人或某个机构的词，给每个词一个泛称来替换。

要找的：
- 人名，包括受访者、家人、朋友、同事、老师、主持人、研究员；全名、单独的姓或名、带姓的称呼（如"小王""李老师"）、英文名
- 微信号、各类账号、手机号、邮箱、学号、证件号
- 学校、医院、诊所、单位、公司的具体名称；某一家具体门店（"XX路的那家店"），连锁品牌名本身不算
- 精确到小区、街道、楼宇的地址
- 调研公司的名称
- 下面这些委托方名称和它们的产品名：{client}

不要找的：城市、省、区县；公园、景区、商圈这类公共地点；委托方以外的品牌、产品名和连锁店名（超市、药妆店、商场都算）；明星、博主、公众人物；App 和网站的名字；职业、专业、年级。

替换规则：
- 人名一律换成"（名字略）"；带称谓的保留称谓，如"李阿姨"→"一位阿姨"，"王医生"→"一位医生"
- 学校、单位等换成同类的泛称，放回原句要通顺，如"四川大学"→"本地一所大学"，"字节跳动"→"一家互联网公司"
- 委托方的品牌换成"一个老牌牙膏品牌"这类按品类的说法
- 不编新的具体名字
- "原文"必须是文中原样出现、只指这个人或机构的写法，不要把常用词（哪怕这里是错别字）列进来

只输出一个 JSON 数组，不要别的文字；没有就输出 []：
[{{"原文": "文中出现的原样写法", "替换": "泛称"}}]

<text>
{text}
</text>"""


def chunks(text: str) -> list[str]:
    out, cur = [], ""
    for line in text.splitlines(keepends=True):
        if cur and len(cur) + len(line) > CHUNK_CHARS:
            out.append(cur)
            cur = ""
        cur += line
    return out + ([cur] if cur else [])


def apply(text: str, pairs: list[tuple[str, str]]) -> str:
    # A one-character "name" would be replaced everywhere it occurs as part of other words; a
    # Latin name ("Ann") only where it is a word of its own.
    for old, new in sorted(set(pairs), key=lambda p: -len(p[0])):
        old = old.strip()
        if len(old) < 2:
            continue
        if re.fullmatch(r"[A-Za-z0-9 .]+", old):
            text = re.sub(rf"(?<![A-Za-z]){re.escape(old)}(?![A-Za-z])", new, text)
        else:
            text = text.replace(old, new)
    return text


async def _find(client: httpx.AsyncClient, text: str, client_terms: str, cache: dict) -> list[tuple[str, str]]:
    key = hashlib.sha1((FIND + client_terms + "\n" + text).encode()).hexdigest()
    if key not in cache:
        for _ in range(3):
            reply, _usage = await call_gpt(client, MODEL, "", [{"role": "user", "content": FIND.format(client=client_terms, text=text)}])
            m = re.search(r"\[.*\]", reply, re.S)
            try:
                found = json.loads(m.group()) if m else None
            except ValueError:
                found = None
            if isinstance(found, list):
                cache[key] = [[f["原文"], f["替换"]] for f in found if isinstance(f, dict) and f.get("原文") and "替换" in f]
                break
        else:
            raise RuntimeError("no readable answer from the redaction model")
    return [tuple(p) for p in cache[key] if p[0] in text]


async def redact_all(texts: dict[str, str], client_terms: str, fixed: list[tuple[str, str]], keep: list[str] = (), concurrency: int = 8) -> tuple[dict[str, str], dict[str, list]]:
    """texts: key -> text. fixed: replacements applied before the model looks (private config).
    keep: words never replaced, whatever the model says (common words it misread as names).
    Returns the redacted texts and, per key, the replacements made, for a person to check."""
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    sem = asyncio.Semaphore(concurrency)

    log: dict[str, list] = {}

    async def one(client, key, text):
        text = apply(text, fixed)
        for _round in range(2):
            async def part(c):
                async with sem:
                    return await _find(client, c, client_terms, cache)
            pairs = [p for ps in await asyncio.gather(*(part(c) for c in chunks(text))) for p in ps if p[0].strip() not in keep]
            # A name found in one chunk is replaced in every chunk.
            text = apply(text, pairs)
            log.setdefault(key, []).extend(sorted(set(pairs)))
        return text

    async with httpx.AsyncClient(timeout=300) as client:
        keys = list(texts)
        done = await asyncio.gather(*(one(client, k, texts[k]) for k in keys))
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0))
    return dict(zip(keys, done)), log

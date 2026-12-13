"""Concept-test tasks (ConceptTest-ZH): the person answers a study's questions about each product
concept, one concept at a time.

    harbor run -p <tasks> -a agents.concept_test:PersonaApi
    harbor run -p <tasks> -a agents.concept_test:BareModel -m gpt-6.1-terra

Both see the same thing: the study's setting, then one stimulus after another in the task's
order (task.json), on one history, each followed by the study's questions; the person answers
on their own. The Persona API row answers through a `fill_score_sheet` action built from the
questions; the bare-model row replies with the answers as JSON. An answer that does not come back readable is asked again, up to MAX_ATTEMPTS
times; after that the stimulus stays unanswered, which the verifier scores 0.

The Persona API takes a profile of at most PROFILE_LIMIT characters. A longer profile (the
phone-2024 interviews) is first shortened by COMPRESS_MODEL, from the profile alone, and the
row's cost includes that call. Shortened profiles are kept in .cache/ by the profile's hash,
so a rerun does not pay again; the cost charged is the cost of the first call either way.
"""
import hashlib
import json
import os
import re
from functools import partial
from pathlib import Path

import httpx
from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

from agents.files import append_log, write_answers
from agents.http import post_with_backoff
from agents.models import REQUEST_TIMEOUT_SEC, call_claude, call_gpt

MODEL = "atypica-persona-1"
MAX_ATTEMPTS = 3

PROFILE_LIMIT = 20_000
COMPRESS_TARGET = (15_000, 18_000)
COMPRESS_MODEL = "gpt-6.1-sol"
# Dollars per 1M tokens of COMPRESS_MODEL: input, cached input, output.
COMPRESS_PRICE = (2.0, 0.2, 10.0)
COMPRESS_CACHE = Path(__file__).resolve().parents[2] / ".cache" / "compressed-profiles"
COMPRESS_INSTRUCTIONS = f"""下面是一个真人的资料，可能是一场访谈的原文。请把它改写得更短，用来让别人扮演这个人。改写后在 {COMPRESS_TARGET[0]} 到 {COMPRESS_TARGET[1]} 个汉字之间：字数够用，就多留细节和原话，不要删到更短。

- 保留这个人说过的事实、经历、习惯、偏好、顾虑、花钱的方式、做决定的理由，以及这个人自己的说法和口头禅。能用原话的地方用原话。
- 删掉寒暄、重复、口水话（"对""嗯""就是"）、主持人的追问和铺垫；主持人的问题只在需要它才能看懂回答时，用几个字带上。
- 不加入资料里没有的内容，不总结成"这是一个……的人"这类评价，不推测。
- 用第一人称、按原来的话题顺序写，不加标题以外的格式。
只输出改写后的资料。"""

def sheet_text(questions: list[dict]) -> str:
    lines = []
    for q in questions:
        if q["type"] == "choice":
            opts = "、".join(f"{lab}（{o}）" for o, lab in zip(q["options"], q.get("labels", q["options"])))
            lines.append(f"- {q['text']}：选一个，{opts}")
        else:
            lines.append(f"- {q['text']}")
    return "要回答的题目：\n" + "\n".join(lines)


def stimulus(task: dict, s: dict, first: bool) -> str:
    setting = task["setting"]
    lead = setting["first"] if first else setting["next"]
    return f"{lead}\n\n{setting['label'].format(id=s['id'])}\n{s['text']}\n\n{sheet_text(task['questions'])}"


def read_sheet(questions: list[dict], values: dict) -> dict | None:
    """The answers if every question has a valid one, else None."""
    sheet = {}
    for q in questions:
        v = values.get(q["id"])
        if q["type"] == "choice":
            ok = v in q["options"]
        elif isinstance(v, bool) or not isinstance(v, (int, float)):
            ok = False
        elif q["type"] == "amount":
            ok = v > 0
        else:
            ok = q["min"] <= v <= q["max"]
        if not ok:
            return None
        sheet[q["id"]] = v
    sheet["reason"] = str(values.get("reason", ""))
    return sheet


def sheet_tool(questions: list[dict]) -> dict:
    props = {}
    for q in questions:
        if q["type"] == "choice":
            props[q["id"]] = {"type": "string", "enum": q["options"], "description": q["text"]}
        elif q["type"] == "amount":
            props[q["id"]] = {"type": "number", "minimum": 0, "description": f"{q['text']}（{q['unit']}）"}
        else:
            kind = "integer" if q.get("step", 1) == 1 else "number"
            props[q["id"]] = {"type": kind, "minimum": q["min"], "maximum": q["max"], "description": q["text"]}
    props["reason"] = {"type": "string", "description": "为什么这样答，一两句话"}
    return {
        "type": "action",
        "name": "fill_score_sheet",
        "description": "把自己对这一款的回答写下来。",
        "parameters": {"type": "object", "required": list(props), "properties": props, "additionalProperties": False},
    }


def json_format(questions: list[dict]) -> str:
    example = {q["id"]: (q["options"][0] if q["type"] == "choice" else 0) for q in questions}
    example["reason"] = "一两句话"
    return json.dumps(example, ensure_ascii=False)


async def read_task(environment: BaseEnvironment, logs_dir) -> tuple[str, dict]:
    await environment.download_file("/app/profile.md", logs_dir / "profile.md")
    await environment.download_file("/app/task.json", logs_dir / "task.json")
    return (logs_dir / "profile.md").read_text(), json.loads((logs_dir / "task.json").read_text())


async def stream_gpt(client: httpx.AsyncClient, model: str, system: str, text: str) -> tuple[str, dict]:
    """One streamed Responses call: a reply of ten thousand characters takes longer than the
    gateway keeps a silent request open."""
    parts: list[str] = []
    usage: dict = {}
    async with client.stream(
        "POST",
        f"{os.environ['MODEL_OPENAI_BASE_URL'].rstrip('/')}/responses",
        headers={"Authorization": f"Bearer {os.environ['MODEL_API_KEY']}"},
        json={"model": model, "instructions": system, "input": text, "reasoning": {"effort": "low"}, "stream": True},
        timeout=httpx.Timeout(60, read=120),
    ) as res:
        res.raise_for_status()
        async for line in res.aiter_lines():
            if not line.startswith("data:") or line.strip() == "data: [DONE]":
                continue
            event = json.loads(line[5:])
            if event.get("type") == "response.output_text.delta":
                parts.append(event["delta"])
            elif event.get("type") == "response.completed":
                usage = event["response"].get("usage") or {}
    return "".join(parts), {
        "input": usage.get("input_tokens", 0),
        "cached": (usage.get("input_tokens_details") or {}).get("cached_tokens", 0),
        "output": usage.get("output_tokens", 0),
    }


async def fit_profile(client: httpx.AsyncClient, profile: str) -> tuple[str, float]:
    """The profile itself if the Persona API accepts it, else a shortened one, and what shortening cost."""
    if len(profile) <= PROFILE_LIMIT:
        return profile, 0.0
    path = COMPRESS_CACHE / f"{hashlib.sha1(profile.encode()).hexdigest()}.json"
    if path.exists():
        saved = json.loads(path.read_text())
        return saved["profile"], saved["cost"]
    cost = 0.0
    source = profile
    for _ in range(MAX_ATTEMPTS):
        # A result still over the limit is shortened again, not redone from the original.
        text, u = await stream_gpt(client, COMPRESS_MODEL, COMPRESS_INSTRUCTIONS, source)
        p_in, p_cached, p_out = COMPRESS_PRICE
        cost += ((u["input"] - u["cached"]) * p_in + u["cached"] * p_cached + u["output"] * p_out) / 1e6
        text = text.strip()
        if 0 < len(text) <= PROFILE_LIMIT:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"model": COMPRESS_MODEL, "chars": [len(profile), len(text)], "cost": cost, "profile": text}, ensure_ascii=False))
            return text, cost
        if 0 < len(text) < len(source):
            source = text
    raise RuntimeError(f"could not shorten the profile under {PROFILE_LIMIT} characters")


class PersonaApi(BaseAgent):
    @staticmethod
    def name() -> str:
        return "atypica-persona-api"

    def version(self) -> str:
        return MODEL

    async def setup(self, environment: BaseEnvironment) -> None:
        pass

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        base_url = os.environ.get("ATYPICA_BASE_URL", "http://localhost:3000").rstrip("/")
        key = os.environ["ATYPICA_API_KEY"]
        profile, task = await read_task(environment, self.logs_dir)
        tool = sheet_tool(task["questions"])
        items: list[dict] = []
        answers: dict[str, dict] = {}
        totals = {"input": 0, "cached": 0, "output": 0, "cost": 0.0}
        log_path = self.logs_dir / "requests.jsonl"
        async with httpx.AsyncClient(timeout=300) as client:
            sent_profile, totals["cost"] = await fit_profile(client, profile)
            compressed = sent_profile != profile
            if compressed:
                (self.logs_dir / "profile_sent.md").write_text(sent_profile)
            for i, c in enumerate(task["stimuli"]):
                items.append({"type": "stimulus", "content": stimulus(task, c, first=i == 0)})
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    res = await post_with_backoff(
                        client,
                        f"{base_url}/v1/persona/responses",
                        headers={"Authorization": f"Bearer {key}"},
                        json={"model": MODEL, "profile": sent_profile, "tools": [{"type": "think"}, tool], "items": items},
                    )
                    body = res.json()
                    append_log(log_path, {"concept": c["id"], "attempt": attempt, "status": res.status_code, "body": body})
                    if res.status_code != 200:
                        raise RuntimeError(f"Persona API {res.status_code}: {res.text[:300]}")
                    usage = body.get("usage") or {}
                    totals["input"] += usage.get("input_tokens", 0)
                    totals["cached"] += (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
                    totals["output"] += usage.get("output_tokens", 0)
                    totals["cost"] += usage.get("cost", 0.0)
                    output = body["output"]
                    last = output[-1] if output else None
                    sheet = read_sheet(task["questions"], last["arguments"]) if body.get("stop_reason") == "action" and last else None
                    if sheet:
                        answers[c["id"]] = sheet
                        items.extend(output)
                        items.append({"type": "action_result", "action_id": last["id"], "content": "已写好。"})
                        break
        (self.logs_dir / "items.json").write_text(json.dumps(items, indent=1, ensure_ascii=False))
        await write_answers(environment, self.logs_dir, answers)
        context.n_input_tokens = totals["input"]
        context.n_cache_tokens = totals["cached"]
        context.n_output_tokens = totals["output"]
        context.cost_usd = totals["cost"]
        context.metadata = {"answered": len(answers), "compressed": compressed}


INSTRUCTIONS = (
    "你就是下面资料里的这个人，正在参加一项消费者调研。按这个人会怎么回答来答，要符合他是谁，不要按一般人的平均水平答。"
    "每次只回复一行 JSON，不要别的文字：{format}"
)


class BareModel(BaseAgent):
    @staticmethod
    def name() -> str:
        return "bare-model"

    def version(self) -> str:
        return "1"

    async def setup(self, environment: BaseEnvironment) -> None:
        pass

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        if not self.model_name:
            raise ValueError("pass the model with -m")
        call = partial(call_claude, max_tokens=400) if self.model_name.startswith("claude") else call_gpt
        profile, task = await read_task(environment, self.logs_dir)
        system = f"{INSTRUCTIONS.format(format=json_format(task['questions']))}\n\n<profile>\n{profile}\n</profile>"
        messages: list[dict] = []
        answers: dict[str, dict] = {}
        totals: dict[str, int] = {}
        log_path = self.logs_dir / "requests.jsonl"
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SEC) as client:
            for i, c in enumerate(task["stimuli"]):
                messages.append({"role": "user", "content": stimulus(task, c, first=i == 0)})
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    reply, usage = await call(client, self.model_name, system, messages)
                    for k, v in usage.items():
                        totals[k] = totals.get(k, 0) + v
                    append_log(log_path, {"concept": c["id"], "attempt": attempt, "reply": reply, "usage": usage})
                    m = re.search(r"\{.*\}", reply, re.S)
                    try:
                        sheet = read_sheet(task["questions"], json.loads(m.group())) if m else None
                    except ValueError:
                        sheet = None
                    if sheet:
                        answers[c["id"]] = sheet
                        messages.append({"role": "assistant", "content": reply})
                        break
                else:
                    messages.pop()
        await write_answers(environment, self.logs_dir, answers)
        context.n_input_tokens = totals.get("input", 0)
        context.n_cache_tokens = totals.get("cached", 0)
        context.n_output_tokens = totals.get("output", 0)
        context.metadata = {"answered": len(answers), "usage": totals}

"""Concept-test tasks (ConceptTest-ZH): the person scores product concepts one at a time.

    harbor run -p <tasks> -a agents.concept_test:PersonaApi
    harbor run -p <tasks> -a agents.concept_test:BareModel -m gpt-6.1-terra

Both see the same thing: the moderator hands out one concept board after another, in the
task's order, on one history; the person fills in a private score sheet for each. The Persona
API row answers through a `fill_score_sheet` action; the bare-model row replies with the
sheet as JSON. An answer that does not come back readable is asked again, up to MAX_ATTEMPTS
times; after that the concept stays unanswered, which the verifier scores 0.
"""
import json
import os
import re
from functools import partial

import httpx
from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

from agents.files import append_log, write_answers
from agents.http import post_with_backoff
from agents.models import REQUEST_TIMEOUT_SEC, call_claude, call_gpt

MODEL = "atypica-persona-1"
MAX_ATTEMPTS = 3
SHEET = (
    "评分表上要填：\n"
    "- 整体喜好度：1–9 分，1 特别不喜欢，5 一般，9 特别喜欢\n"
    "- 新颖程度：1–9 分\n"
    "- 购买意愿：1–5 分，1 肯定不买，5 肯定会买\n"
    "- 如果一个月吃 10 次饼干，有几次会吃它：0–10 次"
)
FIELDS = {"liking": (1, 9), "novelty": (1, 9), "purchase_intent": (1, 5), "times_of_10": (0, 10)}


def stimulus(concept: dict, first: bool) -> str:
    lead = (
        "你正在参加一场饼干座谈会。主持人发给每人一张评分表，接下来一款一款给大家看新饼干的产品介绍。"
        "先只看介绍，还没吃，每人自己在评分表上打分，不和别人商量。\n\n"
        if first
        else "主持人发下一张产品介绍。\n\n"
    )
    return f"{lead}产品 {concept['id']} 的介绍：{concept['text']}\n\n{SHEET}"


def read_sheet(values: dict) -> dict | None:
    sheet = {}
    for f, (lo, hi) in FIELDS.items():
        v = values.get(f)
        if not isinstance(v, (int, float)) or not lo <= v <= hi:
            return None
        sheet[f] = v
    sheet["reason"] = str(values.get("reason", ""))
    return sheet


SHEET_TOOL = {
    "type": "action",
    "name": "fill_score_sheet",
    "description": "在自己的评分表上给这款产品打分。",
    "parameters": {
        "type": "object",
        "required": [*FIELDS, "reason"],
        "properties": {
            "liking": {"type": "integer", "minimum": 1, "maximum": 9, "description": "整体喜好度"},
            "novelty": {"type": "integer", "minimum": 1, "maximum": 9, "description": "新颖程度"},
            "purchase_intent": {"type": "integer", "minimum": 1, "maximum": 5, "description": "购买意愿"},
            "times_of_10": {"type": "integer", "minimum": 0, "maximum": 10, "description": "一个月吃 10 次饼干，有几次吃它"},
            "reason": {"type": "string", "description": "喜欢和不喜欢的地方，一两句话"},
        },
        "additionalProperties": False,
    },
}


async def read_task(environment: BaseEnvironment, logs_dir) -> tuple[str, list[dict]]:
    await environment.download_file("/app/profile.md", logs_dir / "profile.md")
    await environment.download_file("/app/concepts.json", logs_dir / "concepts.json")
    return (logs_dir / "profile.md").read_text(), json.loads((logs_dir / "concepts.json").read_text())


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
        profile, concepts = await read_task(environment, self.logs_dir)
        items: list[dict] = []
        answers: dict[str, dict] = {}
        totals = {"input": 0, "cached": 0, "output": 0, "cost": 0.0}
        log_path = self.logs_dir / "requests.jsonl"
        async with httpx.AsyncClient(timeout=300) as client:
            for i, c in enumerate(concepts):
                items.append({"type": "stimulus", "content": stimulus(c, first=i == 0)})
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    res = await post_with_backoff(
                        client,
                        f"{base_url}/v1/persona/responses",
                        headers={"Authorization": f"Bearer {key}"},
                        json={"model": MODEL, "profile": profile, "tools": [{"type": "think"}, SHEET_TOOL], "items": items},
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
                    sheet = read_sheet(last["arguments"]) if body.get("stop_reason") == "action" and last else None
                    if sheet:
                        answers[c["id"]] = sheet
                        items.extend(output)
                        items.append({"type": "action_result", "action_id": last["id"], "content": "评分表已填好。"})
                        break
        (self.logs_dir / "items.json").write_text(json.dumps(items, indent=1, ensure_ascii=False))
        await write_answers(environment, self.logs_dir, answers)
        context.n_input_tokens = totals["input"]
        context.n_cache_tokens = totals["cached"]
        context.n_output_tokens = totals["output"]
        context.cost_usd = totals["cost"]
        context.metadata = {"answered": len(answers)}


INSTRUCTIONS = (
    "你就是下面资料里的这个人，正在参加一场饼干座谈会。按这个人会怎么打分来打，要符合他是谁，不要按一般人的平均水平打。"
    '每次只回复一行 JSON，不要别的文字：{"liking": 整数, "novelty": 整数, "purchase_intent": 整数, "times_of_10": 整数, "reason": "一两句话"}'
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
        profile, concepts = await read_task(environment, self.logs_dir)
        system = f"{INSTRUCTIONS}\n\n<profile>\n{profile}\n</profile>"
        messages: list[dict] = []
        answers: dict[str, dict] = {}
        totals: dict[str, int] = {}
        log_path = self.logs_dir / "requests.jsonl"
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SEC) as client:
            for i, c in enumerate(concepts):
                messages.append({"role": "user", "content": stimulus(c, first=i == 0)})
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    reply, usage = await call(client, self.model_name, system, messages)
                    for k, v in usage.items():
                        totals[k] = totals.get(k, 0) + v
                    append_log(log_path, {"concept": c["id"], "attempt": attempt, "reply": reply, "usage": usage})
                    m = re.search(r"\{.*\}", reply, re.S)
                    try:
                        sheet = read_sheet(json.loads(m.group())) if m else None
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

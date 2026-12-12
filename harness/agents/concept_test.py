"""Concept-test tasks (ConceptTest-ZH): the person answers a study's questions about each product
concept, one concept at a time.

    harbor run -p <tasks> -a agents.concept_test:PersonaApi
    harbor run -p <tasks> -a agents.concept_test:BareModel -m gpt-6.1-terra

Both see the same thing: the study's setting, then one stimulus after another in the task's
order (task.json), on one history, each followed by the study's questions; the person answers
on their own. The Persona API row answers through a `fill_score_sheet` action built from the
questions; the bare-model row replies with the answers as JSON. An answer that does not come back readable is asked again, up to MAX_ATTEMPTS
times; after that the stimulus stays unanswered, which the verifier scores 0.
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
            props[q["id"]] = {"type": "number", "exclusiveMinimum": 0, "description": f"{q['text']}（{q['unit']}）"}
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
            for i, c in enumerate(task["stimuli"]):
                items.append({"type": "stimulus", "content": stimulus(task, c, first=i == 0)})
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    res = await post_with_backoff(
                        client,
                        f"{base_url}/v1/persona/responses",
                        headers={"Authorization": f"Bearer {key}"},
                        json={"model": MODEL, "profile": profile, "tools": [{"type": "think"}, tool], "items": items},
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
        context.metadata = {"answered": len(answers)}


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

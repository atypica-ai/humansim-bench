"""atypica-persona-1 through the Persona API (POST /v1/persona/responses).

    ATYPICA_BASE_URL=http://localhost:3000 ATYPICA_API_KEY=atypica_… \
      harbor run -p <tasks> -a agents.twin2k_persona_api:PersonaApi

The profile file is the persona's `profile`, unchanged. The questions come one at a time,
in the task's order, as a `stimulus` each: the person answers through an `answer` action,
gets "Answer recorded.", and the next question follows on the same history, as the person
saw them in the survey. The persona has `think` and the `answer` action; nobody is there
to talk to, so no `say`.

A request that ends without an answer (`end_turn`, `max_items`, `refusal`) is sent again
with the same items, up to MAX_ATTEMPTS times; after that the question stays unanswered,
which the verifier counts as wrong. Rate limits and outages (429, 5xx) are waited out
(agents/http.py); any other error status ends the trial as an error. Every request's usage goes to the trial log.
"""
import json
import os

import httpx
from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

from agents.http import post_with_backoff
from agents.files import write_answers

MODEL = "atypica-persona-1"
MAX_ATTEMPTS = 3


def question_stimulus(q: dict, first: bool) -> str:
    lead = "You are taking an online survey. " if first else ""
    yes, no = q["options"]["yes"], q["options"]["no"]
    return f"{lead}The next screen shows this question:\n\n{q['text']}\n\n1 - {yes}\n2 - {no}"


def answer_tool(q: dict) -> dict:
    yes, no = q["options"]["yes"], q["options"]["no"]
    return {
        "type": "action",
        "name": "answer",
        "description": "Pick your answer to the survey question on the screen.",
        "parameters": {
            "type": "object",
            "required": ["choice"],
            "properties": {"choice": {"type": "string", "enum": [yes, no]}},
            "additionalProperties": False,
        },
    }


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
        profile_path, questions_path = self.logs_dir / "profile.md", self.logs_dir / "questions.json"
        await environment.download_file("/app/profile.md", profile_path)
        await environment.download_file("/app/questions.json", questions_path)
        profile = profile_path.read_text()
        questions = json.loads(questions_path.read_text())

        items: list[dict] = []
        answers: dict[str, str] = {}
        log: list[dict] = []
        totals = {"input": 0, "cached": 0, "output": 0, "cost": 0.0}
        async with httpx.AsyncClient(timeout=300) as client:
            for i, q in enumerate(questions):
                items.append({"type": "stimulus", "content": question_stimulus(q, first=i == 0)})
                choice_to_answer = {q["options"]["yes"]: "yes", q["options"]["no"]: "no"}
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    res = await post_with_backoff(
                        client,
                        f"{base_url}/v1/persona/responses",
                        headers={"Authorization": f"Bearer {key}"},
                        json={"model": MODEL, "profile": profile, "tools": [{"type": "think"}, answer_tool(q)], "items": items},
                    )
                    body = res.json()
                    usage = body.get("usage") or {}
                    totals["input"] += usage.get("input_tokens", 0)
                    totals["cached"] += (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
                    totals["output"] += usage.get("output_tokens", 0)
                    totals["cost"] += usage.get("cost", 0.0)
                    log.append({"question": q["id"], "attempt": attempt, "status": res.status_code, "body": body})
                    if res.status_code != 200:
                        raise RuntimeError(f"Persona API {res.status_code}: {res.text[:300]}")
                    output = body["output"]
                    last = output[-1] if output else None
                    if body.get("stop_reason") == "action" and last and last["name"] == "answer":
                        answers[q["id"]] = choice_to_answer[last["arguments"]["choice"]]
                        items.extend(output)
                        items.append({"type": "action_result", "action_id": last["id"], "content": "Answer recorded."})
                        break

        (self.logs_dir / "requests.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in log))
        (self.logs_dir / "items.json").write_text(json.dumps(items, indent=1, ensure_ascii=False))
        await write_answers(environment, self.logs_dir, answers)
        context.n_input_tokens = totals["input"]
        context.n_cache_tokens = totals["cached"]
        context.n_output_tokens = totals["output"]
        context.cost_usd = totals["cost"]
        context.metadata = {"answered": len(answers), "requests": len(log)}

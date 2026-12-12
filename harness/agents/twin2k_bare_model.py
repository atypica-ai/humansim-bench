"""A model with a plain persona prompt: what a developer gets by writing their own prompt.

    harbor run -p <tasks> -a agents.twin2k_bare_model:BareModel -m gpt-6.1-terra
    harbor run -p <tasks> -a agents.twin2k_bare_model:BareModel -m claude-opus-5

The system prompt is a short, generic instruction plus the profile, unchanged. The questions
come one at a time in the task's order, as one conversation, the way the person saw them; the
model replies with the option number. A reply without a readable number is asked again with
the same messages, up to MAX_ATTEMPTS times; after that the question stays unanswered, which
the verifier counts as wrong. Rate limits and outages are waited out (agents/http.py), not
counted as unanswered.

Models are called through agents/models.py, which says which variables it needs.
"""
import json
import re

import httpx
from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

from agents.files import append_log, write_answers
from agents.models import REQUEST_TIMEOUT_SEC, call_for

MAX_ATTEMPTS = 3
INSTRUCTIONS = (
    "You are the person described in the profile below, answering an online survey. "
    "Answer every question as this person would, consistent with who they are, not as an average respondent. "
    "Reply with only the number of the option you choose."
)


def question_text(q: dict) -> str:
    return f"{q['text']}\n\n1 - {q['options']['yes']}\n2 - {q['options']['no']}"


def read_choice(reply: str) -> str | None:
    m = re.match(r"\s*\**\s*([12])\b", reply)
    return {"1": "yes", "2": "no"}[m.group(1)] if m else None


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
        call = call_for(self.model_name)
        profile_path, questions_path = self.logs_dir / "profile.md", self.logs_dir / "questions.json"
        await environment.download_file("/app/profile.md", profile_path)
        await environment.download_file("/app/questions.json", questions_path)
        system = f"{INSTRUCTIONS}\n\n<profile>\n{profile_path.read_text()}\n</profile>"
        questions = json.loads(questions_path.read_text())

        messages: list[dict] = []
        answers: dict[str, str] = {}
        requests = 0
        totals: dict[str, int] = {}
        log_path = self.logs_dir / "requests.jsonl"
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SEC) as client:
            for q in questions:
                messages.append({"role": "user", "content": question_text(q)})
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    requests += 1
                    reply, usage = await call(client, self.model_name, system, messages)
                    for k, v in usage.items():
                        totals[k] = totals.get(k, 0) + v
                    choice = read_choice(reply)
                    append_log(log_path, {"question": q["id"], "attempt": attempt, "reply": reply, "usage": usage})
                    if choice:
                        answers[q["id"]] = choice
                        messages.append({"role": "assistant", "content": reply})
                        break
                else:
                    messages.pop()

        await write_answers(environment, self.logs_dir, answers)
        context.n_input_tokens = totals.get("input", 0)
        context.n_cache_tokens = totals.get("cached", 0)
        context.n_output_tokens = totals.get("output", 0)
        context.metadata = {"answered": len(answers), "requests": requests, "usage": totals}

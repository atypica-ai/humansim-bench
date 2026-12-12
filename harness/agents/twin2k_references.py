"""Reference agents for the persona benchmarks: they answer without reading the profile.

    harbor run -p <tasks> -a agents.twin2k_references:AlwaysNo
    harbor run -p <tasks> -a agents.twin2k_references:ProductPriceLookup

Run from harness/ so `agents` is importable. A persona that does not beat
ProductPriceLookup has learned nothing about the person from the profile.
"""
import json
from pathlib import Path

from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

from agents.files import write_answers

LOOKUP = Path(__file__).resolve().parents[2] / "extras" / "twin2k-purchase" / "product_price_lookup.json"


async def read_questions(environment: BaseEnvironment, logs_dir: Path) -> list[dict]:
    local = logs_dir / "questions.json"
    await environment.download_file("/app/questions.json", local)
    return json.loads(local.read_text())


class AlwaysNo(BaseAgent):
    @staticmethod
    def name() -> str:
        return "always-no"

    def version(self) -> str:
        return "1"

    async def setup(self, environment: BaseEnvironment) -> None:
        pass

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        questions = await read_questions(environment, self.logs_dir)
        await write_answers(environment, self.logs_dir, {q["id"]: "no" for q in questions})


class ProductPriceLookup(BaseAgent):
    @staticmethod
    def name() -> str:
        return "product-price-lookup"

    def version(self) -> str:
        return "1"

    async def setup(self, environment: BaseEnvironment) -> None:
        pass

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        table = json.loads(LOOKUP.read_text())["table"]
        questions = await read_questions(environment, self.logs_dir)
        await write_answers(
            environment,
            self.logs_dir,
            {q["id"]: table[q["product"]][q["price"]] for q in questions},
        )

"""Small file helpers the agents share."""
import json
from pathlib import Path

from harbor.environments.base import BaseEnvironment


async def write_answers(environment: BaseEnvironment, logs_dir: Path, answers: dict) -> None:
    local = logs_dir / "answers.json"
    local.write_text(json.dumps(answers, indent=1, ensure_ascii=False))
    await environment.upload_file(local, "/app/answers.json")


def append_log(path, record: dict) -> None:
    with open(path, "a") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

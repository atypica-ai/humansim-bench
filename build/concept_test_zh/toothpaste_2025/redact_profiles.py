"""Toothpaste 2025: step 3, de-identify each profile (see ../redact.py), keeping the person's words.

    .venv/bin/python harness/with_env.py <env names> -- .venv/bin/python build/concept_test_zh/toothpaste_2025/redact_profiles.py

Reads extracted.json and config.json; writes profiles.json (respondent -> redacted profile) and redactions_made.json (what was
replaced, per person, to check by eye).
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from redact import redact_all  # noqa: E402

PRIVATE = Path(__file__).resolve().parents[3] / ".private/concept-test-zh/toothpaste-2025"
cfg = json.loads((PRIVATE / "config.json").read_text())
people = json.loads((PRIVATE / "extracted.json").read_text())
done, log = asyncio.run(redact_all({p["respondent"]: p["profile_raw"] for p in people}, cfg["client_terms"], [tuple(f) for f in cfg["fixed"]], cfg.get("keep", [])))
# Hand fixes after reading the result: what a rule cannot catch (a one-letter name, a sentence
# that names the client by a fact about it rather than by its name).
for rid, fixes in cfg.get("after", {}).items():
    for old, new in fixes:
        assert old in done[rid], (rid, old)
        done[rid] = done[rid].replace(old, new)
(PRIVATE / "profiles.json").write_text(json.dumps(done, ensure_ascii=False, indent=1))
(PRIVATE / "redactions_made.json").write_text(json.dumps(log, ensure_ascii=False, indent=1))
print(f"{len(done)} profiles; chars {min(map(len, done.values()))}-{max(map(len, done.values()))}")

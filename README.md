# HumanSim Bench

Benchmarks for simulating real people: given what is known about one person, predict how that person responded to something they had not seen before, and compare with what they really did.

Built by [atypica.AI](https://atypica.ai). Background on what we measure and why: the [Human Simulation Research](https://atypica.ai/research/human-simulation) series.

## What is in here

| Path | What |
|---|---|
| `datasets/` | The datasets, one folder each, in Hugging Face layout (`README.md` card + `data/*.jsonl`) |
| `harness/` | Runs a simulator on a dataset with Harbor (`pip install harbor`): task generator, agents, scoring, summary |
| `leaderboard/` | How official scores are computed, and the results |
| `build/` | The scripts that turned our raw research material into the published rows. The raw material itself is private |
| `extras/` | Optional tasks on third-party public data, not part of our datasets |

## Datasets

| Dataset | What a row is | Status |
|---|---|---|
| [ConceptTest-ZH](datasets/concept-test-zh) | A real Chinese consumer: a profile from what they said earlier in a study (from a short warm-up up to a three-hour interview), new product concepts, and how they answered for each concept | Pilot: 3 studies, 97 people, 25 public |

Each dataset keeps most of its people in a holdout that is not published. Public rows are for development; official scores come from the holdout (see [leaderboard](leaderboard)).

## Run it

Needs Python 3.12+ and Docker.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# one Harbor task per person, from the public rows
python3 harness/concept_test/generate.py .cache/tasks/concept-test-zh-dev datasets/concept-test-zh/data/dev.jsonl

# the reference line: everyone answers the average of the others (no model, no key)
cd harness
PYTHONPATH=. ../.venv/bin/harbor run -p ../.cache/tasks/concept-test-zh-dev -a oracle -o ../.cache/jobs --job-name try-others-mean
../.venv/bin/python summarize.py ../.cache/jobs try
```

To run models, put keys in a `.env` file at the repository root (never committed):

```
ATYPICA_API_KEY=…            # atypica Persona API
MODEL_API_KEY=…              # an OpenAI-compatible / Anthropic-compatible gateway
MODEL_OPENAI_BASE_URL=…/v1
MODEL_ANTHROPIC_BASE_URL=…/v1
```

then `JOBS=../.cache/jobs harness/run.sh try` runs every row in `harness/run.sh` and `harness/summarize.py .cache/jobs try` prints one line per row.

### Bring your own simulator

A contestant is a Harbor agent: a Python class that reads `/app/profile.md` and `/app/task.json` (setting, questions, concepts) from the task and writes `/app/answers.json`. `harness/agents/concept_test.py` has two to copy from: one calls the atypica Persona API, one calls a plain model with a generic persona prompt.

## What is public and what is not

Everything in this repository is meant to be public. Raw transcripts, score sheets, the name-replacement lists and the holdout rows stay on our side (`.private/`, git-ignored). Answers are the participants' own. Profiles are the participants' own words with names and other identifying details replaced, or retold by us; concepts are reworded by us. Each dataset card says exactly what was changed.

## License

Code: MIT. Datasets: see each dataset's card.

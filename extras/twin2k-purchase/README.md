# Twin-2K-500 purchase questions (optional)

Not part of HumanSim Bench's own data. [Twin-2K-500](https://huggingface.co/datasets/LLM-Digital-Twin/Twin-2K-500) (CC BY 4.0) is a public survey of 2,058 U.S. adults. These scripts turn its 40 grocery purchase questions ("would you buy this product at this price?") into the same task format, unchanged: one real person per task, the person's wave 1–3 answers as the profile, their wave 4 answers as the answer key.

## What it is good for

A regression check, not a ranking. Three reference lines need no model:

| Who answers | How | Share of the 40 answers matching the person |
|---|---|---|
| The person, again | their own answers to the same 40 questions in waves 1–3 | 0.845 |
| Lookup table | for each product and price, the majority answer of 1,658 other people | 0.736 |
| Always "would not buy" | no profile | 0.565 |

(Development split, 100 people.) In our runs, the simulators we tried landed within noise of each other and did not beat the lookup table, which never reads the profile. So a contestant far below the lookup table is broken; a contestant near it tells you nothing more. That is why HumanSim Bench's own datasets ask for something else.

## Set up

```bash
pip install pandas pyarrow
extras/twin2k-purchase/fetch.sh .cache/twin-2k-500          # ~300 MB, pinned revision, sha256 checked
cd .cache/twin-2k-500
python ../../extras/twin2k-purchase/pricing_full.py          # writes pricing_long_full.csv
python ../../extras/twin2k-purchase/generate.py development ../tasks/twin2k-purchase-dev
```

`split.json` fixes 100 development people and 200 holdout people; `product_price_lookup.json` is the lookup table, fitted on everyone else (`build_lookup.py`).

## Run

```bash
cd harness
PYTHONPATH=. ../.venv/bin/harbor run -p ../.cache/tasks/twin2k-purchase-dev -a agents.twin2k_references:ProductPriceLookup
PYTHONPATH=. ../.venv/bin/python with_env.py ATYPICA_API_KEY -- \
  ../.venv/bin/harbor run -p ../.cache/tasks/twin2k-purchase-dev -a agents.twin2k_persona_api:PersonaApi
PYTHONPATH=. ../.venv/bin/python with_env.py MODEL_API_KEY MODEL_OPENAI_BASE_URL -- \
  ../.venv/bin/harbor run -p ../.cache/tasks/twin2k-purchase-dev -a agents.twin2k_bare_model:BareModel -m gpt-6.1-terra
```

Twin-2K-500 profiles are about 95,000 characters. The atypica Persona API takes profiles of up to 20,000, so the `twin2k_persona_api` row is refused unless the API it calls accepts longer profiles; the other rows have no such limit.

The oracle agent (`-a oracle`) answers with the person's own earlier answers.

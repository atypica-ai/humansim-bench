---
language:
- zh
license: cc-by-nc-4.0
pretty_name: ConceptTest-ZH
task_categories:
- text-generation
tags:
- persona
- human-simulation
- consumer-research
- concept-test
size_categories:
- n<1K
configs:
- config_name: default
  data_files:
  - split: dev
    path: data/dev.jsonl
---

# ConceptTest-ZH

Real Chinese consumers scoring new product concepts, one person per row. Part of [HumanSim Bench](https://github.com/atypica-ai/humansim-bench).

Each row pairs two things from the same person in the same session: what they said about themselves and the category before seeing anything new (the profile), and the scores they then wrote on a private sheet for each concept (the answer). A simulator gets the profile and the concepts and predicts the scores.

```python
from datasets import load_dataset
rows = load_dataset("json", data_files="datasets/concept-test-zh/data/dev.jsonl", split="train")
```

## Status

Pilot. One study so far: biscuit concepts, 2022, four cities, eight focus groups of six, 48 people. `dev` holds two whole groups (12 people); the other six groups (36 people) are a holdout that is not published and is used for the official scores. More studies and categories will be added in the same format.

## Fields

| Field | What it holds |
|---|---|
| `id` | Row id: study, group, seat |
| `study` | Which study the row comes from |
| `group` | The focus group; people in one group sat in the same session |
| `city` | Where the group was held |
| `segment` | The recruitment segment (`student`, `office_worker`) |
| `profile` | Chinese text. Who the person is and what they said about the category in the warm-up, before any concept was shown |
| `concepts` | The concepts in the order this person's group saw them: `id`, `text` (Chinese) |
| `responses` | One per concept, same order: the person's scores |

Scores in `responses`:

| Field | Scale |
|---|---|
| `liking` | Overall liking, 1–9 (1 dislike very much, 5 neutral, 9 like very much) |
| `novelty` | How new it feels, 1–9 |
| `purchase_intent` | 1–5 (1 definitely would not buy, 5 definitely would buy) |
| `times_of_10_min`, `times_of_10_max` | "Out of 10 times eating biscuits in a month, how many would be this one": the range the person ticked |

## How the data was collected

In each session a moderator first asked everyone about themselves and how they eat biscuits. Then the concepts were shown one at a time as a written product description. For each one, every person filled in their own score sheet before tasting the product and before the group talked about it. The scores here are those sheets, unchanged.

## What is real and what is rewritten

- **Scores** are the participants' own, exactly as written down.
- **Profiles** are retold by us in the third person from each person's own warm-up answers (see `build/concept_test_zh/rewrite.py`, which used gpt-6.1-sol). Facts, habits, preferences and reasons are kept. Names are removed, employers and schools are described by type, and a few details that could narrow down to one person are generalized. Brands the person mentioned are kept, except the brand of the study's sponsor, which is described generically.
- **Concepts** are reworded by us. Every product feature and descriptive claim of the original is kept; slogans and sentence structure are ours. Concepts carry no brand.

## Known limits

- The profile only covers what the person said in a 20–40 minute group warm-up, about 450–2,000 Chinese characters. It is thin compared with a long one-on-one interview.
- Scores were given to the original concept wording; the published wording is a close paraphrase.
- Sessions went on to tasting and group discussion. Those parts are not in this dataset yet.
- 48 people is small: differences between simulators need to be large to show.

## License

CC BY-NC 4.0. © atypica.AI.

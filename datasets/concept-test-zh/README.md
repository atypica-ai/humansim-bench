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

Real Chinese consumers answering questions about new product concepts, one person per row. Part of [HumanSim Bench](https://github.com/atypica-ai/humansim-bench).

Each row pairs two things from the same person in the same study: what they said about themselves and the category before seeing anything new (the profile), and how they then answered, on their own, for each concept (the answers). A simulator gets the profile, the setting, the questions and the concepts, and predicts the answers.

```python
from datasets import load_dataset
rows = load_dataset("json", data_files="datasets/concept-test-zh/data/dev.jsonl", split="train")
```

## Studies

| Study | How it was run | People (public / holdout) | Profile, Chinese characters | Concepts per person | Questions |
|---|---|---|---|---|---|
| `biscuit-2022` | 8 focus groups of 6, four cities | 48 (12 / 36) | 350–1,900, retold by us | 4 | liking 1–9, novelty 1–9, purchase intent 1–5, times out of 10 |
| `toothpaste-2025` | A 9-day online community, written answers | 40 (10 / 30) | 3,300–19,000, the person's own words | 8 | score 1–5, would try, expected price |
| `phone-2024` | One-on-one interviews of about 3 hours, two cities | 9 (3 / 6) | 29,000–43,000, the interview itself | 5–10 | attraction, novelty, usefulness, 0–10 |

The holdout rows are not published; official scores are computed on them (see the [leaderboard](../../leaderboard)). More studies will be added in the same format.

## Fields

| Field | What it holds |
|---|---|
| `id` | Row id: study and person |
| `study` | Which study the row comes from |
| `source` | How the study was run: `focus_group`, `online_community`, `interview` |
| `group` | Focus groups only: people in one group sat in the same session |
| `city` | Where the person lives or the session was held |
| `segment` | `biscuit-2022` only: the recruitment segment (`student`, `office_worker`) |
| `profile` | Chinese text: who the person is and what they said before any concept was shown |
| `setting` | Chinese text: how the concepts were handed out. `first` is said before the first concept, `next` before each later one, `label` names a concept (`{id}` is replaced by its id) |
| `questions` | What the person answered for every concept (below) |
| `primary` | The question the main score is computed on |
| `stimuli` | The concepts, in the order this person saw them: `id`, `text` (Chinese) |
| `responses` | One per concept, same order: `stimulus_id` and `answers`, one key per question id. A question the person did not answer for a concept is left out |

A question has an `id`, a Chinese `text` and a `type`:

| `type` | Answer | Extra fields |
|---|---|---|
| `scale` | A number from `min` to `max`. A real answer can be a range `{"min": 3, "max": 4}` when the sheet offered ranges | `min`, `max`, `step` |
| `choice` | One of `options` | `options`, `labels` (Chinese wording of each option) |
| `amount` | A positive number in `unit` | `unit` |

## How each study was collected

**biscuit-2022.** A moderator first asked everyone about themselves and how they eat biscuits. Then the concepts were shown one at a time as a written product description; every person filled in their own score sheet before tasting and before the group talked about it. The answers are those sheets, unchanged. Groups saw the concepts in different orders.

**toothpaste-2025.** Each person answered a set of written questions on their phone every day for nine days, without seeing the others' answers. Days 1–3 asked about their life, their oral care routine on weekdays and weekends, the products they use and what "fresh" means to them: these answers are the profile. Days 4–5 showed eight toothpaste concepts as text, each followed by eleven questions. The answers here come from three of them: the 1–5 score, whether they would buy it to try, and what they think a 120 g tube would cost. Days 6–9 (trying real products, designing their own concept) are not included.

**phone-2024.** One-on-one interviews with female university students, most of them using an older or second-hand iPhone. The first two thirds of each interview is about their life, studies, spending, how they use their phone and how they chose it: this part is the profile, with the moderator's questions. Then the moderator read out ten new phone features one at a time; the person wrote three scores for each on a sheet and the scores were said aloud, by the person or by the moderator reading the sheet. The answers are those scores, as first said. Features whose scores were never said aloud are left out of that person's row; four interviews where no scores, or impossible ones, were said are not included.

## What is real and what is changed

- **Answers** are the participants' own. Toothpaste answers were handwritten text: a rule and two models (gpt-6.1-terra, gpt-6.1-sol) read every answer, and every case where they did not agree was checked by a person against the text. Phone scores were located in the transcripts by a model and every one was checked against the transcript line it came from.
- **Profiles.** `biscuit-2022`: retold by us in the third person from each person's warm-up answers (gpt-6.1-sol, then checked by hand). `toothpaste-2025` and `phone-2024`: the person's own words, kept as written or said; only what identifies a person or an organization is replaced (names with "（名字略）", schools, employers and exact places with a generic description), found by a model and checked by hand. In all three studies the brand of the study's sponsor is described generically; other brands are kept. Each long question of the toothpaste community is shortened by us in the profile.
- **Concepts** are reworded by us. Every product feature and claim of the original is kept; slogans and sentence structure are ours. The phone features are written once from the moderators' spoken descriptions, the same for every person.

## Known limits

- The phone profiles are long (up to 43,000 characters). A simulator that accepts less has to choose what to keep.
- Answers were given to the original concept wording; the published wording is a close paraphrase.
- In a focus group and in an interview, the moderator and earlier talk can shape an answer; the scores were written before discussion but after the warm-up.
- The studies are small: differences between simulators need to be large to show. Results are reported per study and never averaged across studies, because the questions differ.

## License

CC BY-NC 4.0. © atypica.AI.

# Leaderboard

Official scores are computed by atypica.AI on the holdout rows, which are not published. Anyone can run the same harness on the public `dev` rows to check their setup; `dev` scores are not leaderboard scores.

Every row of a results table says who answers and how: the model, what it is given, and what the run cost.

The atypica Persona API accepts a profile of at most 20,000 characters. When a profile is longer (all `phone-2024` rows), the `atypica-persona-1` row first has gpt-6.1-sol shorten it to 15,000–18,000 characters, from the profile alone, and the row's cost includes that step (`harness/agents/concept_test.py`, `fit_profile`). The datasets keep the full profiles: how a simulator handles a long profile is part of what is measured.

## ConceptTest-ZH

Status: pilot (3 studies, 97 people). Official results will be posted here with the first full release of the dataset.

Each study asks its own questions, so results are reported per study and never averaged across studies. Metrics, per person, then averaged over people:

| Metric | Meaning |
|---|---|
| `mae_<question>` | Average distance between predicted and real answer, in points on that question's scale |
| `top_hit` | Did the concept predicted highest on the study's primary question match one the person rated highest |
| `rank_corr` | Spearman correlation between predicted and real answers on the primary question across the concepts; left out when either side gives every concept the same answer |
| `hit_<question>` | Choice questions: share of concepts where the predicted choice is the real one |
| `logerr_<question>` | Amount questions: mean of \|ln(predicted / real)\| |

Reference line, no model: every person answers what the other people of the same study answered on average (the mean of a scale or an amount, the most common choice). It knows the concepts but not the person, so it ranks the concepts the same way for everyone. A simulator shows it has read the person when it beats this line, on `rank_corr` first.

| Study (primary question) | Who answers | How | `mae` on primary | `top_hit` | `rank_corr` |
|---|---|---|---|---|---|
| biscuit-2022 (liking, 1–9) | Average of the other 47 people | no profile | 1.22 | 0.58 | 0.29 |
| toothpaste-2025 (score, 1–5) | Average of the other 39 people | no profile | 0.83 | 0.60 | 0.31 |
| phone-2024 (attraction, 0–10) | Average of the other 8 people | no profile | 1.55 | 0.11 | −0.07 |

## Submitting

Not open yet. When it is: you send a Harbor agent (or an endpoint it can call), we run it on the holdout and post the row.

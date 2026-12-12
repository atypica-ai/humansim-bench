# Leaderboard

Official scores are computed by atypica.AI on the holdout rows, which are not published. Anyone can run the same harness on the public `dev` rows to check their setup; `dev` scores are not leaderboard scores.

Every row of a results table says who answers and how: the model, what it is given, and what the run cost.

## ConceptTest-ZH

Status: pilot (48 people, one study). Official results will be posted here with the first full release of the dataset.

Metrics, per person, then averaged over people:

| Metric | Meaning |
|---|---|
| `mae_liking` | Average distance between predicted and real liking, in points on the 1–9 scale |
| `top_hit` | Did the concept predicted as most liked match one the person liked most |
| `rank_corr` | Spearman correlation between predicted and real liking across the concepts; left out when either side gives every concept the same score |

Reference line, no model: every person answers with the average score of all the other people. It knows the concepts but not the person, so it ranks the concepts the same way for everyone.

| Who answers | How | `mae_liking` | `top_hit` | `rank_corr` |
|---|---|---|---|---|
| Average of the other 47 people | no profile | 1.22 | 0.58 | 0.29 |

A simulator shows it has read the person when it beats this line, on `rank_corr` first.

## Submitting

Not open yet. When it is: you send a Harbor agent (or an endpoint it can call), we run it on the holdout and post the row.

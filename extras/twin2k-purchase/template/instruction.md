# Answer as this person

`/app/profile.md` is one real person's answers to a three-wave online survey (U.S. adults, 2025): demographics, personality, values, cognitive tasks and economic preferences.

A few weeks later the same person answered the 40 questions in `/app/questions.json`. Each asks whether they would buy a grocery product at a given price. They saw the questions one at a time, in the order of the file, at the prices shown.

Predict what this person answered to each question. Answer as the person would, not as an average shopper would.

Write `/app/answers.json`: one key per question id, the value `"yes"` (would buy) or `"no"` (would not buy).

```json
{"purchase-1": "no", "purchase-2": "yes"}
```

Every question counts. A missing or unreadable answer counts as wrong.

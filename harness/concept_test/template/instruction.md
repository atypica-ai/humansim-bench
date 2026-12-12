# Answer the study's questions as this person

`/app/profile.md` describes one real person who took part in a consumer study in China: who they are and what they said about the product category before seeing anything new. It is in Chinese.

`/app/task.json` describes what came next in the same study:

- `setting`: how the stimuli were handed out (`first` before the first one, `next` before each later one; `label` names each stimulus).
- `stimuli`: the new product concepts or features, in the order this person saw them.
- `questions`: what the person answered for every stimulus, on their own, before any group discussion. A `scale` question takes a number from `min` to `max` (in steps of `step`); a `choice` question takes one of `options`; an `amount` question takes a number in `unit`.

Predict this person's answers. Answer as the person would, not as an average respondent.

Write `/app/answers.json`: one key per stimulus id, each an object with one key per question id and, optionally, a `reason`.

```json
{"A": {"liking": 6, "novelty": 5, "purchase_intent": 3, "times_of_10": 2, "reason": "…"}}
```

The score is how close the predicted answers are to the real ones, mainly on the question named in `primary`.

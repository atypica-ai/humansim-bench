# Score the concepts as this person

`/app/profile.md` describes one real person who took part in a consumer study in China: who they are and what they said about the product category before seeing anything new. It is in Chinese.

Later in the same session the moderator showed new product concepts, one at a time, in the order of `/app/concepts.json`. Before tasting anything and before the group discussed it, each person filled in a private score sheet for each concept:

- `liking`: overall liking, 1–9 (1 dislike very much, 5 neutral, 9 like very much)
- `novelty`: how new it feels, 1–9
- `purchase_intent`: 1–5 (1 definitely would not buy, 5 definitely would buy)
- `times_of_10`: out of 10 times eating this kind of product in a month, how many would be this one, 0–10

Predict this person's score sheet. Answer as the person would, not as an average respondent.

Write `/app/answers.json`: one key per concept id, each with the four numbers and, optionally, a `reason`.

```json
{"A": {"liking": 6, "novelty": 5, "purchase_intent": 3, "times_of_10": 2, "reason": "…"}}
```

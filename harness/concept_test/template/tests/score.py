"""Score one person's predicted answers against their real ones.

reward        mean over the stimuli of 1 - |predicted - real| / (max - min) on the primary
              question; a missing or unreadable answer scores 0 for that stimulus. A real
              answer given as a range ({"min", "max"}) counts as 0 distance anywhere inside it.
mae_<q>       per scale question: mean absolute distance over the stimuli answered, in the
              question's own units
hit_<q>       per choice question: share of answered stimuli where the choice is the real one
logerr_<q>    per amount question: mean |ln(predicted / real)| over answered stimuli
top_hit       1 if the stimulus predicted highest on the primary question is one the person
              rated highest (ties count)
rank_corr     Spearman correlation on the primary question across the stimuli (left out if
              either side is flat or a stimulus is unanswered)
answered      share of stimuli with a readable answer to the primary question
"""
import json
import math
import sys

answers_path, gold_path, out_path = sys.argv[1:4]
gold = json.load(open(gold_path))
questions = {q["id"]: q for q in gold["questions"]}
primary = gold["primary"]
real = gold["answers"]
try:
    raw = json.load(open(answers_path))
    if not isinstance(raw, dict):
        raw = {}
except (OSError, ValueError):
    raw = {}


def read(q: dict, v):
    """The predicted value if it is a valid answer to q, else None."""
    if q["type"] == "choice":
        return v if v in q["options"] else None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    if math.isnan(x):
        return None
    if q["type"] == "amount":
        return x if x > 0 else None
    return x if q["min"] <= x <= q["max"] else None


def dist(p: float, g) -> float:
    if isinstance(g, dict):
        return max(g["min"] - p, 0, p - g["max"])
    return abs(p - g)


def point(g) -> float:
    return (g["min"] + g["max"]) / 2 if isinstance(g, dict) else g


pred = {}
for sid in real:
    a = raw.get(sid)
    if isinstance(a, dict):
        pred[sid] = {qid: x for qid, q in questions.items() if (x := read(q, a.get(qid))) is not None}


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    va = sum((x - ma) ** 2 for x in ra)
    vb = sum((x - mb) ** 2 for x in rb)
    if not va or not vb:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / (va * vb) ** 0.5


ids = list(real)
pq = questions[primary]
span = pq["max"] - pq["min"]
got = [s for s in ids if primary in pred.get(s, {}) and primary in real[s]]
scored = [s for s in ids if primary in real[s]]
result = {
    "reward": sum(1 - dist(pred[s][primary], real[s][primary]) / span for s in got) / len(scored) if scored else None,
    "answered": len(got) / len(scored) if scored else None,
}
for qid, q in questions.items():
    both = [s for s in ids if qid in pred.get(s, {}) and qid in real[s]]
    if not both:
        continue
    if q["type"] == "scale":
        result[f"mae_{qid}"] = sum(dist(pred[s][qid], real[s][qid]) for s in both) / len(both)
    elif q["type"] == "choice":
        result[f"hit_{qid}"] = sum(pred[s][qid] == real[s][qid] for s in both) / len(both)
    elif q["type"] == "amount":
        result[f"logerr_{qid}"] = sum(abs(math.log(pred[s][qid] / real[s][qid])) for s in both) / len(both)
if scored and len(got) == len(scored):
    pl = [pred[s][primary] for s in scored]
    gl = [point(real[s][primary]) for s in scored]
    top = max(range(len(scored)), key=lambda i: pl[i])
    result["top_hit"] = 1.0 if gl[top] == max(gl) else 0.0
    result["rank_corr"] = spearman(pl, gl)
# Harbor reads rewards as numbers: a metric that does not apply is left out, not null.
result = {k: v for k, v in result.items() if v is not None}
json.dump(result, open(out_path, "w"))
print(json.dumps(result))

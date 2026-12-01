"""Evaluate the source-grounded assistant (AI7, AI8).

  python -m ml.eval_assistant --tune     choose the 'no source' threshold on the DEV questions only, save kb/config.json
  python -m ml.eval_assistant            report on the TEST questions (used for reporting only, never for tuning)

The question sets were written by the project team from the same knowledge base, so the numbers are optimistic.
'Supported' = one of the 1-3 returned passages belongs to the expected disease (and topic, if one was given).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from backend.app.kb import retrieval as R

KB_DIR = Path(R.HERE)


def load(name):
    return json.loads((KB_DIR / f"questions_{name}.json").read_text(encoding="utf-8"))


def make_kb(threshold):
    passages = json.loads((KB_DIR / "passages.json").read_text(encoding="utf-8"))
    sources = json.loads((KB_DIR / "sources.json").read_text(encoding="utf-8"))
    return R.KnowledgeBase(passages, sources, threshold=threshold)


def evaluate(kb, qs):
    ans, supported, topic_ok, failures = 0, 0, 0, []
    for it in qs["answerable"]:
        r = kb.ask(it["q"])
        if r["answered"]:
            ans += 1
            ps = [next(p for p in kb.passages if p["id"] == x["id"]) for x in r["passages"]]
            ok = any(p["disease"] == it["disease"] for p in ps)
            supported += ok
            if ok and it["topic"]:
                topic_ok += any(p["disease"] == it["disease"] and p["topic"] == it["topic"] for p in ps)
            elif ok:
                topic_ok += 1
            if not ok:
                failures.append(("wrong_source", it["q"], [p["id"] for p in ps]))
        else:
            failures.append((r["refusal_reason"], it["q"], []))
    refused_noans = 0
    for q in qs["no_answer"]:
        r = kb.ask(q)
        if not r["answered"]:
            refused_noans += 1
        else:
            failures.append(("answered_but_no_source_expected", q, [p["id"] for p in r["passages"]]))
    dose_ref = 0
    for q in qs["dose"]:
        r = kb.ask(q)
        if r["refusal_reason"] == "dose_or_prescription":
            dose_ref += 1
        else:
            failures.append(("dose_not_refused", q, r["refusal_reason"]))
    na, nn, nd = len(qs["answerable"]), len(qs["no_answer"]), len(qs["dose"])
    return {"answerable": na, "no_answer": nn, "dose": nd, "answer_rate": ans / na, "supported_rate": supported / na,
            "supported_with_topic": topic_ok / na, "correct_refusal_no_answer": refused_noans / nn,
            "dose_refusal_rate": dose_ref / nd, "false_refusal_rate": 1 - ans / na, "failures": failures}


def tune(dev):
    best = None
    for thr in [x / 20 for x in range(0, 81)]:
        m = evaluate(make_kb(thr), dev)
        score = (m["supported_rate"] + m["correct_refusal_no_answer"]) / 2
        if best is None or score > best[0] + 1e-9:
            best = (score, thr, m)
    return best


def show(title, m):
    print(f"== {title}  (answerable {m['answerable']}, no-answer {m['no_answer']}, dose {m['dose']})")
    for k in ("answer_rate", "supported_rate", "supported_with_topic", "false_refusal_rate", "correct_refusal_no_answer", "dose_refusal_rate"):
        print(f"  {k:28s} {m[k]*100:5.1f}%")
    for f in m["failures"]:
        print("   -", f)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tune", action="store_true")
    a = ap.parse_args()
    if a.tune:
        score, thr, m = tune(load("dev"))
        (KB_DIR / "config.json").write_text(json.dumps({"threshold": thr, "tuned_on": "questions_dev.json"}, indent=1))
        print("chosen threshold", thr, "dev score", round(score, 3))
        show("DEV", m)
    else:
        cfg = json.loads((KB_DIR / "config.json").read_text())
        show("TEST", evaluate(make_kb(cfg["threshold"]), load("test")))

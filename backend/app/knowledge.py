"""Disease advice and the question-answering assistant (FR6, FR16), built only on the reviewed knowledge base.

Nothing here is generated: advice and answers are copied passages, each with its source. No pesticide names or
doses are ever returned, and questions that ask for them are refused (AI8). See backend/app/kb/retrieval.py.
"""
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, field_validator

from .diseases import DISCLAIMER, DISEASES
from .kb.retrieval import load_kb
from .ratelimit import RateLimiter

router = APIRouter(prefix="/api")
_limiter = RateLimiter()
ADVICE_KEYS = ["Bacterial_Leaf_Blight", "Blast", "Brown_Spot", "Narrow_Brown_Spot", "Normal_Leaf", "Sheath_Blight", "Tungro"]
SEE_OFFICER_FALLBACK = {
    "en": "The spots spread quickly, many plants are affected, or you are not sure what you are seeing.",
    "bn": "দাগ দ্রুত ছড়াচ্ছে, অনেক গাছে দেখা যাচ্ছে, অথবা আপনি নিশ্চিত নন কী দেখছেন।",
}


class AskIn(BaseModel):
    question: str
    lang: Literal["bn", "en"] | None = None
    disease: str | None = None

    @field_validator("question")
    @classmethod
    def _clean(cls, v):
        v = v.strip()
        if not v or len(v) > 500:
            raise ValueError("question must be 1-500 characters")
        return v


def _pick(kb, disease, topics):
    return [p for p in kb.passages if p["disease"] == disease and p["topic"] in topics]


@router.get("/advice/{disease}")
def advice(disease: str, lang: Literal["bn", "en"] = "bn"):
    if disease not in ADVICE_KEYS:
        raise HTTPException(404, "unknown_disease")
    kb = load_kb()
    key = "text_bn" if lang == "bn" else "text_en"
    summary_ps = _pick(kb, disease, ("symptoms", "cause"))[:3]
    actions = _pick(kb, disease, ("prevention", "management"))
    if disease == "Normal_Leaf":
        actions += _pick(kb, "general", ("prevention",))
    watch = _pick(kb, disease, ("favouring_conditions", "spread"))
    officer = _pick(kb, disease, ("see_officer",)) + _pick(kb, "general", ("see_officer",))
    used = summary_ps + actions + watch + officer
    ids, srcs = set(), []
    for p in used:
        if p["source_id"] not in ids:
            ids.add(p["source_id"])
            srcs.append({**kb.source_public(p["source_id"]), "accessed": kb.sources.get(p["source_id"], {}).get("accessed", "")})
    draft = any(p.get("review_status") != "reviewed" for p in used)
    return {
        "disease": disease, "name": DISEASES[disease],
        "summary": " ".join(p[key] for p in summary_ps),
        "actions": [{"text": p[key], "source_id": p["source_id"]} for p in actions],
        "watch_for": [{"text": p[key], "source_id": p["source_id"]} for p in watch],
        "see_officer_if": [p[key] for p in officer] or [SEE_OFFICER_FALLBACK[lang]],
        "sources": srcs, "review_status": "draft_needs_expert_review" if draft else "reviewed", "disclaimer": DISCLAIMER,
    }


@router.post("/assistant/ask")
def ask(body: AskIn, request: Request):
    ip = request.client.host if request.client else "?"
    if _limiter.blocked(f"ask:{ip}", 30, 60):
        raise HTTPException(429, "too_many_requests")
    _limiter.hit(f"ask:{ip}", 60)
    disease = body.disease if body.disease in ADVICE_KEYS else None
    r = load_kb().ask(body.question, body.lang, disease)
    r.pop("diseases", None)
    return r


@router.get("/kb/sources")
def kb_sources():
    kb = load_kb()
    used = {p["source_id"] for p in kb.passages}
    return [{**s, "passages": sum(1 for p in kb.passages if p["source_id"] == s["id"]),
             "review_status": "draft_needs_expert_review"} for s in kb.sources.values() if s["id"] in used]

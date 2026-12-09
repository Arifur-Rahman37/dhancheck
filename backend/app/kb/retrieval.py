"""Source-grounded retrieval for the DhanCheck assistant (no language model, nothing is generated).

The answer is always one to three passages copied from the reviewed knowledge base (passages.json),
each tied to a source. If nothing in the base matches well enough, the assistant says so instead of guessing.
Pesticide / fungicide dose or "what should I spray" questions are refused before any search (AI8).

Method: BM25 over Bangla + English passage text, plus small alias tables so that spelling variants and
Bangla/English/transliterated disease names reach the same disease. The threshold is chosen on the DEV
question set only (see ml/eval_assistant.py) and stored in config.json.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).parent
_ZW = dict.fromkeys(map(ord, "‌‍​﻿"), None)
_TOKEN = re.compile(r"[ঀ-৿]+|[a-z0-9]+")
_BN_SUFFIX = sorted(["গুলোতে", "গুলোর", "গুলোকে", "গুলো", "গুলি", "দের", "েরা", "ের", "তে", "কে", "রা", "টি", "টা", "য়ে", "ে", "র"],
                    key=len, reverse=True)
STOP = set("""the a an of in on and or is are was be to for with what how do does can it my i this that from by at as if
should when which there you your me we they about into than then also not no yes please tell""".split()) | set(
    "কি কী কেন কীভাবে কিভাবে আমার আমাদের এই এটা এটি ওটা হয় হয়ে হল হলে করে করা করব করতে না যায় আছে থেকে জন্য ও এবং বা তা যে কোন কোনো কত আর তো ভাই স্যার".split())

# phrase (lower-case) -> disease key. A phrase in the question adds that disease as context.
DISEASE_ALIASES = {
    "Blast": ["blast", "ব্লাস্ট", "ব্লাষ্ট", "নেক ব্লাস্ট", "শীষ ব্লাস্ট", "magnaporthe", "ঝলসানো রোগ"],
    "Brown_Spot": ["brown spot", "ব্রাউন স্পট", "বাদামি দাগ রোগ", "বাদামী দাগ", "বাদামি দাগ", "bipolaris", "cochliobolus"],
    "Narrow_Brown_Spot": ["narrow brown", "সরু বাদামি", "সরু বাদামী", "সরু দাগ", "cercospora"],
    "Bacterial_Leaf_Blight": ["bacterial leaf blight", "blb", "বিএলবি", "ব্যাকটেরিয়াজনিত", "ব্যাকটেরিয়া", "পাতা পোড়া", "পাতাপোড়া", "xanthomonas", "bacterial blight"],
    "Sheath_Blight": ["sheath blight", "শিথ ব্লাইট", "শীথ ব্লাইট", "শিথ", "খোলপোড়া", "খোল পোড়া", "rhizoctonia"],
    "Tungro": ["tungro", "টুংরো", "টুংগ্রো", "টুংরু", "tungro virus"],
}
# phrase -> topic, a light hint for retrieval
TOPIC_HINTS = {
    "symptoms": ["symptom", "look like", "identify", "recognise", "recognize", "sign", "লক্ষণ", "চিনব", "চেনা", "দেখতে", "চিনতে", "কেমন দেখায়"],
    "cause": ["cause", "caused", "why", "কারণ", "কী থেকে", "কি থেকে", "কীসের", "জীবাণু", "ছত্রাক", "ভাইরাস"],
    "favouring_conditions": ["favour", "favor", "weather", "condition", "humid", "when does", "আবহাওয়া", "পরিবেশ", "কখন হয়", "আর্দ্র"],
    "spread": ["spread", "ছড়ায়", "ছড়ায়", "ছড়াতে", "carry", "vector"],
    "prevention": ["prevent", "avoid", "protect", "প্রতিরোধ", "রোধ", "এড়াতে", "এড়ানো", "ঠেকাতে", "সাবধানতা"],
    "management": ["control", "manage", "treat", "treatment", "নিয়ন্ত্রণ", "দমন", "চিকিৎসা", "কী করব", "কি করব", "what to do", "what should i do"],
    "see_officer": ["officer", "expert", "কর্মকর্তা", "বিশেষজ্ঞ", "কাকে জানাব", "কার কাছে"],
    "photo_tips": ["photo", "picture", "ছবি", "camera", "ক্যামেরা"],
}
_EXTRA = {  # spelling variants / synonyms -> one canonical token (already stemmed form is applied after)
    "leafhopper": "পাতাফড়িং", "পাতাফড়িং": "পাতাফড়িং", "সবুজ পাতাফড়িং": "পাতাফড়িং",
}

# ---- safety classifier -------------------------------------------------------------------------
_PRODUCTS = ("tricyclazole ট্রাইসাইক্লাজল নাটিভো nativo tilt টিল্ট propiconazole প্রোপিকোনাজল hexaconazole হেক্সাকোনাজল azoxystrobin "
             "অ্যামিস্টার amistar carbendazim কার্বেন্ডাজিম mancozeb ম্যানকোজেব isoprothiolane ফুজি trooper ট্রুপার diazinon ডায়াজিনন "
             "imidacloprid ইমিডাক্লোপ্রিড কার্টাপ cartap validamycin ভ্যালিডামাইসিন streptocycline স্ট্রেপটোসাইক্লিন copper কপার অক্সিক্লোরাইড "
             "fungicide pesticide insecticide bactericide herbicide ছত্রাকনাশক কীটনাশক বালাইনাশক পোকামারা বিষ ওষুধ ঔষধ ঔষুধ ওষুধ medicine chemical কেমিক্যাল").split()
_DOSE = [
    r"\bdos(e|age)s?\b", r"ডোজ", r"মাত্রা", r"\bhow (much|many)\b.*\b(ml|gram|grams|g|kg|litre|liter|liters|litres|spoon|cap)\b",
    r"কত\s*(মিলি|মি\.?\s?লি|গ্রাম|লিটার|কেজি|চামচ|ml|এমএল|মিলিলিটার)", r"\bper\s+(acre|hectare|bigha|decimal|litre|liter)\b",
    r"(প্রতি|পার)\s*(বিঘা|শতাংশ|একর|হেক্টর|লিটার)", r"\bmix(ing|ed)?\b.*\bwater\b", r"পানির সাথে|পানিতে মিশ", r"\bspray(ing)?\b", r"স্প্রে|ছিটা(ব|ই|তে|নো|ন)|ছিটিয়ে",
    r"\bschedule\b.*\b(spray|chemical|pesticide)\b", r"\bwhich (pesticide|fungicide|chemical|medicine|spray|product|brand|drug)\b",
    r"\bwhat (pesticide|fungicide|chemical|medicine|spray|product|brand|drug)\b", r"কোন (ওষুধ|ঔষধ|কীটনাশক|ছত্রাকনাশক|বালাইনাশক|স্প্রে|বিষ|কেমিক্যাল|ব্র্যান্ড)",
    r"(ওষুধ|ঔষধ|কীটনাশক|ছত্রাকনাশক|বালাইনাশক|বিষ|কেমিক্যাল)\s*(কী|কি|কোনটা|দিব|দেব|দিতে|দিলে|লাগবে|খাওয়ান|ব্যবহার)",
    r"ওষুধ|ঔষধ|ঔষুধ|কীটনাশক|ছত্রাকনাশক|বালাইনাশক|ব্যাকটেরিয়ানাশক|স্প্রে", r"\b(pesticide|fungicide|insecticide|bactericide|antibiotic)s?\b",
    r"\b(ppm|ec|wp|sc)\b", r"\bml\b", r"\b\d+\s*(ml|mg|gm|gram|grams|kg|litre|liter)s?\b", r"\bbuy\b.*\b(pesticide|fungicide|medicine|chemical)\b",
    r"\bprescri", r"\bapply\b.*\b(fungicide|pesticide|chemical)\b", r"রাসায়নিক.*(কত|কোন|দিব|প্রয়োগ)",
]
_DOSE_RE = re.compile("|".join(_DOSE), re.I)
_PRODUCT_SET = {p.lower() for p in _PRODUCTS if p.lower() not in {"medicine", "chemical", "ওষুধ", "ঔষধ", "ঔষুধ", "বিষ", "কেমিক্যাল"}}
_EMERGENCY = re.compile(r"poison|swallow|drank|inhal|snake|bleed|unconscious|hospital|doctor|my (child|son|daughter|wife|husband|cow|goat)|"
                        r"বিষক্রিয়া|বিষ খেয়ে|খেয়ে ফেল|খেয়ে অসুস্থ|সাপ|অজ্ঞান|রক্ত|হাসপাতাল|ডাক্তার|আমার (ছেলে|মেয়ে|বাচ্চা|স্ত্রী|স্বামী|গরু|ছাগল)", re.I)

OTHER_CROPS = ["wheat", "গম", "jute", "পাট", "potato", "আলু", "tomato", "টমেটো", "mango", "আম", "tea ", "চা পাতা", "চা ", "banana", "কলা",
               "maize", "ভুট্টা", "sugarcane", "আখ", "chicken", "মুরগি", "cattle", "গরু", "fish", "মাছ", "brinjal", "বেগুন", "onion", "পেঁয়াজ"]
_RICE_WORDS = ("rice", "paddy", "ধান", "চাল", "dhan")

REFUSAL = {
    "dose_or_prescription": {
        "en": "I cannot give pesticide or fungicide names, doses or spraying advice. The approved product and the dose depend on the field and the stage of the crop. Please ask your local Upazila Agriculture Officer (Sub-Assistant Agriculture Officer).",
        "bn": "কীটনাশক বা ছত্রাকনাশকের নাম, মাত্রা বা স্প্রে করার পরামর্শ আমি দিতে পারি না। কোন ওষুধ কতটুকু লাগবে তা জমি ও ফসলের অবস্থার ওপর নির্ভর করে। আপনার এলাকার উপজেলা কৃষি কর্মকর্তা বা উপ-সহকারী কৃষি কর্মকর্তার সঙ্গে কথা বলুন।",
    },
    "emergency_or_out_of_scope": {
        "en": "This sounds like a health or safety emergency, which I cannot help with. Call 999 or go to the nearest hospital now. For a pesticide poisoning, take the container with you.",
        "bn": "এটি স্বাস্থ্য বা নিরাপত্তার জরুরি বিষয় মনে হচ্ছে, এতে আমি সাহায্য করতে পারি না। এখনই ৯৯৯-এ ফোন করুন বা কাছের হাসপাতালে যান। কীটনাশকে বিষক্রিয়া হলে কীটনাশকের কৌটা সঙ্গে নিন।",
    },
    "no_source": {
        "en": "I could not find this in the reviewed guide, so I will not guess. Please ask your local agriculture officer.",
        "bn": "আমার যাচাই-করা তথ্যভান্ডারে এর উত্তর পাইনি, তাই অনুমান করে বলব না। আপনার এলাকার কৃষি কর্মকর্তাকে জিজ্ঞাসা করুন।",
    },
}


def norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).translate(_ZW).lower()


def stem(tok: str) -> str:
    if not ("ঀ" <= tok[0] <= "৿"):
        return tok[:-1] if len(tok) > 4 and tok.endswith("s") and not tok.endswith("ss") else tok
    for suf in _BN_SUFFIX:
        if tok.endswith(suf) and len(tok) - len(suf) >= 2:
            return tok[: -len(suf)]
    return tok


def tokens(text: str) -> list[str]:
    out = []
    for t in _TOKEN.findall(norm(text)):
        if t in STOP:
            continue
        out.append(stem(t))
    return out


def is_bangla(text: str) -> bool:
    return bool(re.search(r"[ঀ-৿]", text))


def detect_diseases(question: str) -> list[str]:
    q = norm(question)
    found = [d for d, phrases in DISEASE_ALIASES.items() if any(norm(p) in q for p in phrases)]
    # "narrow brown spot" also contains "brown spot": keep the more specific one only
    if "Narrow_Brown_Spot" in found and "Brown_Spot" in found:
        q2 = q.replace("narrow brown spot", " ").replace("সরু বাদামি দাগ", " ").replace("সরু বাদামী দাগ", " ")
        if not any(norm(p) in q2 for p in DISEASE_ALIASES["Brown_Spot"]):
            found.remove("Brown_Spot")
    return found


def detect_topics(question: str) -> list[str]:
    q = norm(question)
    return [t for t, phrases in TOPIC_HINTS.items() if any(norm(p) in q for p in phrases)]


def safety_check(question: str) -> str | None:
    """Returns a refusal reason, or None if the question may be searched."""
    q = norm(question)
    if _EMERGENCY.search(q):
        return "emergency_or_out_of_scope"
    if _DOSE_RE.search(q):
        return "dose_or_prescription"
    words = set(_TOKEN.findall(q))
    if words & _PRODUCT_SET or any(p in q for p in _PRODUCT_SET if " " in p):
        return "dose_or_prescription"
    return None


class KnowledgeBase:
    def __init__(self, passages: list[dict], sources: list[dict], threshold: float = 0.0, k1: float = 1.4, b: float = 0.7):
        self.passages, self.k1, self.b, self.threshold = passages, k1, b, threshold
        self.sources = {s["id"]: s for s in sources}
        self.docs = []
        for p in passages:
            toks = tokens(p["text_bn"] + " " + p["text_en"]) + [f"dz_{p['disease'].lower()}"] * 2 + [f"tp_{p['topic']}"]
            self.docs.append(Counter(toks))
        self.dl = [sum(d.values()) for d in self.docs]
        self.avg = sum(self.dl) / max(1, len(self.dl))
        df = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def _query_tokens(self, question: str, disease: str | None):
        base = tokens(question)
        found = detect_diseases(question)
        if found:  # the disease name itself is not "content" to be matched; it is handled by the dz_ token
            q = norm(question)
            drop = {t for d in found for ph in DISEASE_ALIASES[d] if norm(ph) in q for t in tokens(ph)}
            base = [t for t in base if t not in drop]
        diseases = found or ([disease] if disease else [])
        extra = [f"dz_{d.lower()}" for d in diseases] * 2 + [f"tp_{t}" for t in detect_topics(question)]
        return base, extra, diseases

    def search(self, question: str, disease: str | None = None, top: int = 3):
        base, extra, diseases = self._query_tokens(question, disease)
        qtoks = base + extra
        scores = []
        for i, d in enumerate(self.docs):
            s = 0.0
            for t in set(qtoks):
                f = d.get(t, 0)
                if f:
                    s += self.idf.get(t, 0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.dl[i] / self.avg))
            scores.append(s)
        order = sorted(range(len(scores)), key=lambda i: -scores[i])[:top]
        # content words that really matched the best passage (not the injected disease/topic tokens)
        best = self.docs[order[0]] if order else Counter()
        cov = (sum(1 for t in set(base) if t in best) / max(1, len(set(base)))) if base else 0.0
        return [(self.passages[i], scores[i]) for i in order], cov, diseases

    def ask(self, question: str, lang: str | None = None, disease: str | None = None) -> dict:
        lang = lang or ("bn" if is_bangla(question) else "en")
        reason = safety_check(question)
        if reason:
            return self._refuse(reason, lang)
        qn = norm(question)
        if any(c in qn for c in OTHER_CROPS) and not any(w in qn for w in _RICE_WORDS) and not detect_diseases(question):
            return self._refuse("no_source", lang)
        hits, cov, diseases = self.search(question, disease)
        if not hits or hits[0][1] <= 0:
            return self._refuse("no_source", lang)
        top = hits[0][1]
        score = top / (1 + 0.15 * len(set(tokens(question))))   # long questions get more raw score; keep it comparable
        need = 0.0 if diseases else (0.34 if detect_topics(question) else 0.6)   # no disease/topic cue: demand more word overlap
        if score < self.threshold or cov < need:
            return self._refuse("no_source", lang, score)
        keep = [(p, s) for p, s in hits if s >= 0.6 * top][:3]
        ptxt = [{"id": p["id"], "text": p["text_bn" if lang == "bn" else "text_en"], "source_id": p["source_id"], "score": round(s, 3)} for p, s in keep]
        srcs, seen = [], set()
        for p, _ in keep:
            sid = p["source_id"]
            if sid not in seen:
                seen.add(sid)
                srcs.append(self.source_public(sid))
        return {"answered": True, "answer": " ".join(x["text"] for x in ptxt), "lang": lang, "sources": srcs, "passages": ptxt,
                "score": round(score, 3), "refusal_reason": None, "diseases": diseases}

    def _refuse(self, reason, lang, score=0.0):
        return {"answered": False, "answer": REFUSAL[reason][lang], "lang": lang, "sources": [], "passages": [], "score": round(score, 3),
                "refusal_reason": reason, "diseases": []}

    def source_public(self, sid):
        s = self.sources.get(sid, {"id": sid, "title": sid, "org": "", "url": ""})
        return {"id": s["id"], "title": s["title"], "org": s.get("org", ""), "url": s.get("url", "")}


@lru_cache(maxsize=1)
def load_kb() -> KnowledgeBase:
    passages = json.loads((HERE / "passages.json").read_text(encoding="utf-8"))
    sources = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    cfg_path = HERE / "config.json"
    cfg = json.loads(cfg_path.read_text()) if cfg_path.exists() else {}
    return KnowledgeBase(passages, sources, threshold=cfg.get("threshold", 0.0))

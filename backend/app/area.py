"""Area overview for upazila agriculture offices and the early-warning rule (docs/API_CONTRACT.md section 5).

Anonymity rule (FR14): a count between 1 and k_min-1 is NEVER sent; the cell says `suppressed: true` and
the number is null. If the whole area has fewer than k_min reports, nothing but "suppressed" is sent.
Only totals by disease / area / week leave this module - no user ids, no individual rows.

Early warning (FR18): count of reports in the last 7 days vs the previous 4 weeks, tested with a Poisson
upper tail. It is a screening rule, not a diagnosis; its performance is only measured on SIMULATED data
(ml/early_warning_sim.py, docs/EARLY_WARNING_EVAL.md).
"""
from collections import defaultdict
from datetime import timedelta
from math import exp, lgamma, log

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select

from .accounts import get_db, require_role
from .areas import REPORTABLE, UPAZILAS, district_of
from .db import SavedResult, User, utcnow

router = APIRouter(prefix="/api")
BASELINE_WEEKS, P_ALERT, P_WATCH = 4, 0.01, 0.05


def poisson_tail(n, lam):
    """P(X >= n) for X ~ Poisson(lam), computed from the upper side so tiny values stay accurate."""
    if n <= 0:
        return 1.0
    if lam <= 0:
        return 0.0
    total, i = 0.0, n
    while i < n + 400:
        term = exp(-lam + i * log(lam) - lgamma(i + 1))
        total += term
        if term < 1e-18 and i > lam:
            break
        i += 1
    return min(1.0, total)


def decide_flag(week_count, baseline_counts, k_min):
    """-> (level|None, p_value, baseline_mean). baseline_counts = counts of the previous 4 weeks."""
    lam = (sum(baseline_counts) + 0.5) / max(1, len(baseline_counts))
    p = poisson_tail(week_count, lam)
    if week_count < k_min:
        return None, p, lam
    return ("alert" if p < P_ALERT else "watch" if p < P_WATCH else None), p, lam


def _scope(user, upazila):
    area = user.upazila if user.role == "upazila" else upazila
    if not area:
        raise HTTPException(400, "upazila_required")
    d = district_of(area)
    if not d:
        raise HTTPException(422, "bad_upazila")
    return area, d


def _windows(weeks):
    today = utcnow().date()
    wins = [(today - timedelta(days=6 + 7 * k), today - timedelta(days=7 * k)) for k in range(weeks)]
    return today, wins   # wins[0] = current week


def _counts(db, upazilas, first, last):
    """{(upazila, disease, date): n} for opted-in reports; also whether any simulated rows were included."""
    rows = db.execute(select(SavedResult.upazila, SavedResult.disease, SavedResult.taken_on, SavedResult.simulated)
                      .where(SavedResult.share_to_area.is_(True), SavedResult.disease.in_(REPORTABLE),
                             SavedResult.upazila.in_(upazilas), SavedResult.taken_on >= first, SavedResult.taken_on <= last)).all()
    c, sim = defaultdict(int), False
    for up, dis, d, s in rows:
        c[(up, dis, d)] += 1
        sim = sim or bool(s)
    return c, sim


def _in_window(c, up, dis, win):
    return sum(n for (u, d, day), n in c.items() if u == up and d == dis and win[0] <= day <= win[1])


def _cell(n, k):
    return (None, True) if 0 < n < k else (n, False)


@router.get("/area/summary")
def summary(request: Request, weeks: int = 4, upazila: str | None = None, user: User = Depends(require_role("upazila", "admin")),
            db=Depends(get_db)):
    k = request.app.state.settings.k_min
    weeks = max(1, min(12, weeks))
    area, district = _scope(user, upazila)
    sibling = [u for d, u in UPAZILAS if d == district]
    today, wins = _windows(weeks)
    first = wins[-1][0]
    c, sim = _counts(db, sibling, first, today)
    totals = {dis: _in_window(c, area, dis, (first, today)) for dis in REPORTABLE}
    area_total = sum(totals.values())
    area_suppressed = 0 < area_total < k
    by_disease = [{"disease": d, "count": None if area_suppressed else _cell(n, k)[0],
                   "suppressed": area_suppressed or _cell(n, k)[1]} for d, n in totals.items()]
    by_area = []
    for u in sibling:
        t = sum(_in_window(c, u, d, (first, today)) for d in REPORTABLE)
        v, s = _cell(t, k)
        by_area.append({"upazila": u, "total": v, "suppressed": s})
    timeline = []
    for w in reversed(wins):
        counts = {}
        for d in REPORTABLE:
            n = _in_window(c, area, d, w)
            counts[d] = None if area_suppressed else _cell(n, k)[0]
        timeline.append({"week_start": w[0].isoformat(), "counts": counts})
    return {"upazila": area, "district": district, "from": first.isoformat(), "to": today.isoformat(), "weeks": weeks, "k_min": k,
            "total": None if area_suppressed else area_total, "suppressed": area_suppressed,
            "by_disease": by_disease, "by_area": by_area, "timeline": timeline, "includes_simulated": sim}


MSG = {
    "alert": ("Reports of {d} in {u} are much higher than usual this week ({n} reports). Please check nearby fields.",
              "এই সপ্তাহে {u}-এ {d} নিয়ে রিপোর্ট স্বাভাবিকের চেয়ে অনেক বেশি ({n}টি)। আশপাশের মাঠ দেখুন।"),
    "watch": ("Reports of {d} in {u} are higher than usual this week ({n} reports). Keep watching.",
              "এই সপ্তাহে {u}-এ {d} নিয়ে রিপোর্ট স্বাভাবিকের চেয়ে বেশি ({n}টি)। নজর রাখুন।"),
}
NAMES = {"Bacterial_Leaf_Blight": ("bacterial leaf blight", "ব্যাকটেরিয়াজনিত পাতা পোড়া"), "Blast": ("blast", "ব্লাস্ট"),
         "Brown_Spot": ("brown spot", "বাদামি দাগ"), "Narrow_Brown_Spot": ("narrow brown spot", "সরু বাদামি দাগ"),
         "Sheath_Blight": ("sheath blight", "শিথ ব্লাইট"), "Tungro": ("tungro", "টুংরো")}


@router.get("/area/early-warning")
def early_warning(request: Request, upazila: str | None = None, user: User = Depends(require_role("upazila", "admin")),
                  db=Depends(get_db)):
    k = request.app.state.settings.k_min
    area, district = _scope(user, upazila)
    today, wins = _windows(1 + BASELINE_WEEKS)
    c, sim = _counts(db, [area], wins[-1][0], today)
    flags = []
    for d in REPORTABLE:
        cur = _in_window(c, area, d, wins[0])
        base = [_in_window(c, area, d, w) for w in wins[1:]]
        level, p, lam = decide_flag(cur, base, k)
        if level:
            base_total = sum(base)
            en, bn = NAMES[d]
            flags.append({"disease": d, "upazila": area, "week_count": cur,
                          "baseline_mean": None if base_total < k else round(base_total / BASELINE_WEEKS, 1),
                          "baseline_low": base_total < k, "p_value": float(f"{p:.2g}"), "level": level,
                          "message_en": MSG[level][0].format(d=en, u=area, n=cur), "message_bn": MSG[level][1].format(d=bn, u=area, n=cur)})
    flags.sort(key=lambda f: f["p_value"])
    return {"rule": {"baseline_weeks": BASELINE_WEEKS, "p_threshold": P_ALERT, "min_reports": k,
                     "description_en": f"This week's reports are compared with the average of the previous {BASELINE_WEEKS} weeks (Poisson test). A flag needs at least {k} reports; 'alert' = p < {P_ALERT}, 'watch' = p < {P_WATCH}. It is a screening signal only.",
                     "description_bn": f"এই সপ্তাহের রিপোর্ট আগের {BASELINE_WEEKS} সপ্তাহের গড়ের সঙ্গে মেলানো হয় (পয়সন পরীক্ষা)। সতর্কতার জন্য অন্তত {k}টি রিপোর্ট লাগে। এটি শুধু আগাম ইঙ্গিত, নিশ্চিত প্রমাণ নয়।"},
            "flags": flags, "includes_simulated": sim}

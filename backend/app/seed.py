"""Demo data. Everything here is FAKE and flagged is_demo / simulated:

* demo accounts (password for all: Demo@12345 - for the demo only, never use in real life),
* 4 approved demo officers with free times in the next 14 days and 1 pending application,
* ~10 weeks of SIMULATED opted-in reports (no real farmers) so the upazila dashboard and the early warning have
  something to show: a clear rise of blast and tungro in Savar this week, a milder rise of sheath blight, and
  sparse upazilas whose numbers stay hidden (fewer than k reports).
Run with:  DHAN_DEMO_SEED=1 (automatic on an empty database) or  python -m backend.app.seed
"""
import random
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select

from . import security
from .areas import REPORTABLE, district_of
from .db import Booking, Officer, Payment, SavedResult, Slot, User, get_settings, make_session_factory, utcnow
from .marketplace import split_fee

DEMO_PASSWORD = "Demo@12345"

OFFICERS = [  # email, name, upazila, languages, specialties, years, fee, bio, status
    ("officer1@dhancheck.demo", "Demo: Abdul Karim", "Savar", "bn,en", "Blast,Brown_Spot,Narrow_Brown_Spot", 12, 300,
     "Demo profile. Upazila agriculture office, focus on fungal leaf diseases.", "approved"),
    ("officer2@dhancheck.demo", "Demo: Nasrin Akter", "Dhamrai", "bn", "Bacterial_Leaf_Blight,Sheath_Blight", 8, 250,
     "Demo profile. Field visits and seed health.", "approved"),
    ("officer3@dhancheck.demo", "Demo: Mizanur Rahman", "Mymensingh Sadar", "bn,en", "Tungro,Blast,Sheath_Blight", 15, 400,
     "Demo profile. Virus and insect-vector diseases.", "approved"),
    ("officer4@dhancheck.demo", "Demo: Farhana Islam", "Bogura Sadar", "bn", "Brown_Spot,Bacterial_Leaf_Blight,Tungro", 5, 200,
     "Demo profile. Young officer, quick replies.", "approved"),
    ("officer.pending@dhancheck.demo", "Demo: Rafiq Hasan", "Rangpur Sadar", "bn", "Blast", 3, 200,
     "Demo application waiting for approval.", "pending"),
]
# mean reports per week (baseline) for Savar; other upazilas get a share of it
SAVAR = {"Blast": 3.0, "Brown_Spot": 3.2, "Bacterial_Leaf_Blight": 1.8, "Narrow_Brown_Spot": 2.0, "Sheath_Blight": 2.8, "Tungro": 0.7}
SCALE = {"Savar": 1.0, "Dhamrai": 1.3, "Mymensingh Sadar": 1.4, "Gazipur Sadar": 0.9, "Keraniganj": 0.12, "Nawabganj": 0.1,
         "Bhaluka": 0.15, "Muktagacha": 0.1}
THIS_WEEK = {("Savar", "Blast"): 14, ("Savar", "Tungro"): 5, ("Savar", "Sheath_Blight"): 9,
             ("Dhamrai", "Brown_Spot"): 11, ("Mymensingh Sadar", "Bacterial_Leaf_Blight"): 5}


def _poisson(rng, lam):
    import math
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= L:
            return k
        k += 1


def seed(factory, settings=None, weeks=10, seed_value=42):
    settings = settings or get_settings()
    rng = random.Random(seed_value)
    now = utcnow()
    today = now.date()
    pw = security.hash_password(DEMO_PASSWORD)
    with factory() as db:
        def user(email, name, role, upazila=None, language="bn"):
            u = User(name=name, email=email, password_hash=pw, role=role, upazila=upazila,
                     district=district_of(upazila) if upazila else None, language=language, is_demo=True)
            db.add(u)
            return u
        user("admin@dhancheck.demo", "Demo Admin", "admin")
        farmer = user("farmer@dhancheck.demo", "Demo Farmer", "farmer", "Savar")
        user("upazila.savar@dhancheck.demo", "Demo: Savar Upazila Agriculture Office", "upazila", "Savar")
        officers = []
        for email, name, up, langs, specs, years, fee, bio, status in OFFICERS:
            u = user(email, name, "officer", up, langs.split(",")[0])
            u.officer = Officer(languages=langs, specialties=specs, experience_years=years, fee_bdt=fee, bio=bio, status=status,
                                license_no="DEMO-0000", is_demo=True)
            officers.append(u.officer)
        db.flush()
        # free times: 3 per day for the next 14 days (10:00, 11:00, 15:00 Bangladesh time = 04:00, 05:00, 09:00 UTC)
        slots = []
        for o in officers:
            if o.status != "approved":
                continue
            for d in range(1, 15):
                for hh in (4, 5, 9):
                    s = Slot(officer_id=o.id, starts_at=datetime.combine(today + timedelta(days=d), time(hh), tzinfo=timezone.utc), duration_min=30)
                    db.add(s)
                    slots.append(s)
        db.flush()
        # one paid booking so the officer sessions page, the farmer's bookings and the admin revenue show something
        s = next(x for x in slots if x.officer_id == officers[0].id and x.starts_at.date() == today + timedelta(days=3))
        fee, net = split_fee(officers[0].fee_bdt, settings.commission)
        b = Booking(user_id=farmer.id, slot_id=s.id, status="confirmed", case_disease="Blast", case_note="Demo booking.", share_identity=False)
        b.payment = Payment(amount_bdt=officers[0].fee_bdt, platform_fee_bdt=fee, officer_amount_bdt=net, status="paid", method="bkash", paid_at=now)
        db.add(b)
        # the demo farmer's own saved results (not shared)
        for d, dis in ((2, "Brown_Spot"), (9, "Blast")):
            db.add(SavedResult(user_id=farmer.id, disease=dis, upazila="Savar", district="Dhaka", taken_on=today - timedelta(days=d)))
        # simulated opted-in reports: weeks 0 (this week = last 7 days) .. weeks-1
        for up, scale in SCALE.items():
            for dis, base in SAVAR.items():
                for w in range(weeks):
                    n = THIS_WEEK.get((up, dis)) if w == 0 and (up, dis) in THIS_WEEK else _poisson(rng, base * scale)
                    for _ in range(n):
                        day = today - timedelta(days=7 * w + rng.randint(0, 6))
                        db.add(SavedResult(user_id=None, disease=dis, upazila=up, district=district_of(up), taken_on=day,
                                           share_to_area=True, simulated=True))
        db.commit()


def seed_if_empty(factory, settings):
    with factory() as db:
        empty = db.scalar(select(User.id).limit(1)) is None
    if empty:
        seed(factory, settings)
        print("DhanCheck: demo data created (demo logins use password", DEMO_PASSWORD + ")", flush=True)


if __name__ == "__main__":
    st = get_settings()
    seed_if_empty(make_session_factory(st.db_url), st)

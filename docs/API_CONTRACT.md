# DhanCheck platform API contract (v1)

Single source of truth for the three people building in parallel (backend platform, knowledge/assistant, frontend).
Do NOT change a path, field name or error code without telling the others. Adding optional fields is fine.

Base: `/api`. JSON in/out. Auth = header `Authorization: Bearer <jwt>` (HS256, 8 h). Errors = FastAPI style
`{"detail": "<error_code>"}` with the codes listed per endpoint (frontend maps codes to Bangla/English text).
Timestamps = ISO-8601 UTC strings (`2026-12-01T09:30:00Z`). Money = whole taka (int, BDT).
Language codes: `bn`, `en`. Disease keys (exactly): `Bacterial_Leaf_Blight`, `Blast`, `Brown_Spot`, `Narrow_Brown_Spot`,
`Normal_Leaf`, `Sheath_Blight`, `Tungro`. Reportable diseases = all except `Normal_Leaf`.

Existing, unchanged: `GET /api/health`, `POST /api/predict?explain=` (see backend/app/main.py).

## Who builds what (file ownership - never edit another owner's files)
| Owner | Files |
|---|---|
| Platform backend | `backend/app/{db,security,ratelimit,mailer,accounts,officers,marketplace,area,admin,areas,seed}.py`, `ml/early_warning_sim.py`, `tests/test_platform_*.py`, `docs/EARLY_WARNING_EVAL.md` |
| Knowledge + assistant | `backend/app/knowledge.py` (router), `backend/app/kb/` (data + retrieval), `ml/eval_assistant.py`, `tests/test_knowledge.py`, `docs/KB_SOURCES.md`, `docs/ASSISTANT_EVAL.md` |
| Frontend | everything under `frontend/` |
| Integrator (main agent) | `backend/app/main.py`, `requirements-*.txt`, `*.bat`, `README.md`, `docs/FEATURE_STATUS.md`, `docs/DEMO_GUIDE_BN.md`, `tests/test_api.py`, `tests/conftest.py` |

Every router module exposes `router = APIRouter(prefix="/api")` and is mounted by main.py. Shared objects (set by main.py):
`request.app.state.session_factory` (SQLAlchemy `sessionmaker`, created from `DHAN_DB_URL`, default `sqlite:///data/dhancheck.db`),
`request.app.state.dhan` (dict: `predictor`, `error`, `paths`), `request.app.state.settings` (see /config).

## Settings (env, with defaults) - read in one place (`db.py: get_settings()`), returned by /config
`DHAN_SECRET` (random, persisted in `data/.secret` if unset), `DHAN_HOLD_MINUTES=10`, `DHAN_COMMISSION=0.10`,
`DHAN_K_MIN=5` (minimum reports before a number is shown), `DHAN_DEMO=1` (demo mode: reset-token shown in the API answer, demo banner),
`DHAN_DEMO_SEED=0` (seed demo data on start when the database is empty), SMTP: `DHAN_SMTP_HOST/PORT/USER/PASS/FROM`
(if unset, "emails" are written to `data/outbox/*.txt`).

## 0. Config
`GET /api/config` (public) -> `{ "demo_mode": bool, "commission_rate": 0.10, "hold_minutes": 10, "k_min": 5, "slot_minutes": 30,
"payment_mode": "simulated", "diseases": ["Blast", ...], "upazilas": [{"district":"Dhaka","upazila":"Savar"}, ...] }`
(upazila list = ~20 real upazilas in `areas.py`, across at least 6 districts incl. Dhaka(Savar, Dhamrai), Gazipur(Gazipur Sadar), Mymensingh(Mymensingh Sadar, Bhaluka), Bogura(Bogura Sadar), Rangpur(Rangpur Sadar)).

## 1. Accounts (module `accounts.py`)
User JSON `U` = `{id, name, email, role: "farmer"|"officer"|"upazila"|"admin", upazila|null, district|null, language: "bn"|"en", share_default: bool, officer_status: null|"pending"|"approved"|"rejected", is_demo: bool}`
* `POST /auth/register` `{name, email, password (>=8 chars, letters+digit), upazila?, language?}` -> 201 `{token, user: U}` (role farmer). Errors: 409 `email_taken`, 422 `weak_password`.
* `POST /auth/login` `{email, password}` -> `{token, user}`. 401 `invalid_credentials`, 429 `too_many_attempts` (rate limit per IP+email).
* `POST /auth/forgot` `{email}` -> always 200 `{ok:true, dev_reset_token?: string}` (token only in demo mode; otherwise only emailed / written to outbox).
* `POST /auth/reset` `{token, new_password}` -> 200 `{ok:true}`. 400 `invalid_or_expired_token`, 422 `weak_password`. Token valid 30 min, single use.
* `GET /me` -> `U`. `PATCH /me` `{name?, upazila?, language?, share_default?}` -> `U`.
* `DELETE /me` `{password}` (JSON body) -> 204. Deletes the user, their saved results; bookings are kept anonymised (user_id null) only if paid, otherwise deleted. 401 `invalid_credentials`.
Passwords: scrypt. Roles `upazila` and `admin` are created only by the seed / admin API, never by register.

## 2. Saved results and area reports (module `accounts.py`) - FR8, FR13
A saved result stores ONLY `{id, disease, upazila, taken_on (date), share_to_area: bool}` - no photo, no confidence.
* `POST /results` `{disease, share_to_area?: bool, taken_on?: "YYYY-MM-DD"}` (signed-in; upazila taken from the profile; 400 `upazila_required` if the profile has none; 422 `bad_disease`; `Normal_Leaf` may be saved but is never counted in area totals) -> 201 result.
* `GET /results` -> `[result]` newest first. `PATCH /results/{id}` `{share_to_area}` -> result. `DELETE /results/{id}` -> 204.
* `POST /results/withdraw-all` -> `{withdrawn: n}` (sets share_to_area=false on all - "stop at any time").

## 3. Officers (module `officers.py`) - FR9, FR11, FR12, FR17
Officer JSON `O` = `{id, name, upazila, district, languages: ["bn","en"], specialties: [disease keys], experience_years, bio, fee_bdt, rating|null, free_slots: int, next_slot: iso|null, is_demo: bool}`
* `POST /officers/apply` `{name, email, password, upazila, languages: [..], specialties: [..], experience_years, bio, fee_bdt, license_no?}` -> 201 `{ok:true, status:"pending"}` (creates user role `officer`, officer_status `pending`; cannot sign in as approved officer until approved - login works but portal shows pending). 409 `email_taken`.
* `GET /officers?disease=&language=&upazila=` (public) -> `[O]` approved only.
* `GET /officers/match?disease=&language=&upazila=` (public) -> `[ {officer: O, score: 0-100, reasons: [{code, en, bn}]} ]` best first. Reasons codes: `disease_experience`, `language_match`, `same_upazila`, `soon_free`, `experience_years`. Score = weighted sum (disease match 40, language 25, same upazila 15, earliest free slot 10, experience years 10), shown with reasons (FR17).
* `GET /officers/{id}/slots` (public) -> `[{id, starts_at, duration_min}]` future, not held/booked, soonest first. 404 `officer_not_found`.
Officer portal (role officer, status approved; otherwise 403 `not_approved`):
* `GET /officer/me` -> `{officer: O, status}` (works for pending too). `PUT /officer/me` `{bio?, fee_bdt?, languages?, specialties?, experience_years?}`.
* `POST /officer/slots` `{starts_at}` or `{starts_at_list:[..]}` -> 201 `[slot]` (future only, no overlap with own slots: 409 `slot_overlap`). `DELETE /officer/slots/{id}` -> 204 (only if free: 409 `slot_not_free`).
* `GET /officer/slots` -> own slots with `state: "free"|"held"|"booked"`.
* `GET /officer/sessions` -> `[S]` upcoming+past paid bookings. `S = {booking_id, slot:{id,starts_at,duration_min}, status, farmer: {display: "Farmer #123" | "<real name>", name|null, email|null, identity_shared: bool}, case: {disease|null, note|null}, amount_bdt, officer_amount_bdt}`. Name/email present ONLY when the farmer ticked `share_identity` on the booking (FR12). Never any photo.
* `GET /officer/earnings` -> `{paid_sessions, gross_bdt, commission_bdt, net_bdt, upcoming_sessions}`.

## 4. Bookings and simulated payment (module `marketplace.py`) - FR9, FR10
Booking JSON `B` = `{id, status: "pending_payment"|"confirmed"|"cancelled"|"expired"|"payment_failed", created_at, hold_expires_at|null, officer: {id,name,upazila,district}, slot: {id, starts_at, duration_min}, amount_bdt, platform_fee_bdt, officer_amount_bdt, payment: {id, status:"pending"|"paid"|"failed"|"refunded", method|null}, case: {disease|null, note|null, share_identity: bool}}`
* `POST /bookings` `{slot_id, case?: {disease?, note?, share_identity?: bool}}` (farmer) -> 201 `B` with status `pending_payment`; the slot is HELD for `hold_minutes`. Errors: 409 `slot_taken` (never two bookings for one slot, even under concurrent requests), 404 `slot_not_found`, 400 `slot_in_past`, 403 `farmer_only`.
* `POST /payments/{payment_id}/sandbox` `{outcome: "success"|"failure", method: "bkash"|"nagad"|"card"}` -> `B`. Simulated: no money moves, no card/phone numbers are collected or stored. 410 `hold_expired` (slot released), 409 `already_paid`.
* `GET /bookings` -> `[B]` mine, newest first (expired holds are released lazily on every read/write and by a sweep). `GET /bookings/{id}` -> `B`.
* `POST /bookings/{id}/cancel` -> `B`. Allowed for `pending_payment` and for `confirmed` if the slot starts in > 2 h (409 `too_late_to_cancel`); frees the slot; paid -> payment `refunded` (simulated).
Commission = `round(amount * commission_rate)`; `platform_fee + officer_amount == amount` always.

## 5. Area overview and early warning (module `area.py`) - FR13, FR14, FR18
Roles: `upazila` sees only its own upazila (+ the other upazilas of the same district in `by_area`); `admin` may pass `?upazila=`. Others: 403 `forbidden`.
Anonymity rule: any number below `k_min` is NOT sent (`count: null, suppressed: true`). An area total below `k_min` -> the whole area is suppressed.
* `GET /area/summary?weeks=4&upazila=` -> `{upazila, district, from, to, weeks, k_min, total: int|null, suppressed: bool, by_disease: [{disease, count: int|null, suppressed: bool}], by_area: [{upazila, total: int|null, suppressed: bool}], timeline: [{week_start, counts: {disease: int|null}}], includes_simulated: bool}`
* `GET /area/early-warning?upazila=` -> `{rule: {baseline_weeks: 4, p_threshold: 0.01, min_reports: k_min, description_en, description_bn}, flags: [{disease, upazila, week_count, baseline_mean, p_value, level: "watch"|"alert", message_en, message_bn}], includes_simulated}`. Rule: Poisson upper-tail test of the current-week count against the mean of the previous 4 weeks (with +0.5 smoothing); flag only if `week_count >= k_min` and `p < 0.01` (`alert`) or `p < 0.05` (`watch`). Only totals are returned.
Simulated demo data: the seed adds reports flagged `simulated=true` (stored in `saved_results.simulated`); responses set `includes_simulated` when any were counted. The UI must show a "simulated demo data" banner then (AI9).

## 6. Admin (module `admin.py`) - FR11, FR15, FR20 (role admin, else 403 `forbidden`)
* `GET /admin/applications?status=pending` -> `[{officer: O, status, license_no, applied_at, email}]`. `POST /admin/officers/{id}/approve`, `POST /admin/officers/{id}/reject` `{reason?}` -> `{ok:true, status}`.
* `GET /admin/revenue` -> `{paid_bookings, gross_bdt, commission_bdt, officers_bdt, refunded_bdt, by_day: [{date, paid, commission_bdt}], simulated_payments: true}`.
* `GET /admin/summary` -> `{farmers, officers_approved, officers_pending, upazila_offices, saved_results, shared_reports, bookings}`.
* `POST /admin/upazila-users` `{name, email, password, upazila}` -> 201 `U`.
* `GET /admin/model` -> `{loaded: bool, classes, model_name, threshold, temperature, file: {name, size_bytes, modified}, rice_leaf_guard}`.
* `POST /admin/model` multipart `checkpoint` (.pt), optional `calibration` (.json), optional `ood` (.npz) -> validated in a temp copy (loads, has 7+ classes incl. the disease keys it knows, one forward pass), then the old files are backed up to `models/backup/<timestamp>/` and the new predictor is swapped in without restarting. Errors: 400 `invalid_checkpoint` (with `message`), 413 `file_too_large` (limit 100 MB). Admin only; document that a model file is code-like (pickle) and must come from the team.

## 7. Knowledge base and assistant (module `knowledge.py`) - FR6, FR16
Only reviewed passages are used; every passage has a source (BRRI / DAE / IRRI Rice Knowledge Bank etc. with URL). No pesticide doses, no prescriptions, anywhere.
* `GET /advice/{disease}?lang=bn|en` (public) -> `{disease, name: {en,bn}, summary: str, actions: [{text, source_id}], watch_for: [{text, source_id}] , see_officer_if: [str], sources: [{id, title, org, url, accessed}], review_status: "draft_needs_expert_review"|"reviewed", disclaimer}`. 404 `unknown_disease`. `Normal_Leaf` returns general crop-care advice.
* `POST /assistant/ask` `{question (<=500 chars), lang?: "bn"|"en", disease?: key}` (public, rate limited) -> `{answered: bool, answer: str, lang, sources: [{id,title,org,url}], passages: [{id, text, source_id, score}], score: float, refusal_reason: null|"no_source"|"dose_or_prescription"|"emergency_or_out_of_scope"}`. The answer is composed only from retrieved passages (extractive), shows sources, and says it does not know when the best score is below the threshold. Pesticide/fungicide dose or "what to spray" questions -> refused (`dose_or_prescription`) with a pointer to the local agriculture officer.
* `GET /kb/sources` (public) -> all sources with review status.

## Frontend contract (screens the frontend owner builds; all text Bangla + English via i18n)
Public: Home, Check (existing flow) + on the Result screen: advice card (from /advice), "ask the assistant" link, "talk to an officer" button (opens Experts with the disease preselected), save result / share to area toggle (needs login: shows login prompt otherwise), Assistant chat, Experts (list + ranked match with reasons + slots), Booking -> Pay (simulated) -> confirmation, Privacy notice, Terms.
Auth: Login, Register, Forgot password, Reset password (token from the emailed link `/#/reset?token=` or pasted), Account (profile, upazila, saved results, share toggle default, withdraw all, delete account).
Farmer: My bookings (cancel), Saved results.
Officer: Apply (public form), Officer portal (status; profile; add/remove slots; sessions with identity rule; earnings).
Upazila office: Area dashboard (totals by disease with suppression display "fewer than 5 reports", by_area, weekly timeline, early-warning flags, simulated-data banner).
Admin: Applications (approve/reject), Revenue, Summary, Upazila user creation, Model (info + upload to replace).
Navigation shows only what the signed-in role may use. A demo-mode banner is shown when `/config.demo_mode`.
Demo logins (seed, password for all: `Demo@12345`): admin@dhancheck.demo, farmer@dhancheck.demo, officer1..officer4@dhancheck.demo (approved), officer.pending@dhancheck.demo (pending), upazila.savar@dhancheck.demo.

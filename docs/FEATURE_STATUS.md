# Feature status: proposal FR1-FR20 and AI1-AI10

Honest table. "Built" means it runs in this app and has an automatic test. "Simulated" means it works but money or area data is
not real. Test files: `tests/` (pytest) and `frontend/tests/` (vitest). Re-checked in a real browser against the real backend on 28 Nov.

## Functional requirements
| # | Requirement (short) | Status | Where / evidence |
|---|---|---|---|
| FR1 | Camera or gallery, preview | Built | `Capture.jsx`; vitest |
| FR2 | Reject non-image / too large, resize on phone | Built | `image.js`, `/api/predict` checks; pytest + vitest |
| FR3 | Bangla/English, light/dark | Built | header buttons; vitest |
| FR4 | Class, confidence, highlighted image | Built | Grad-CAM heat-map; pytest |
| FR5 | "Not sure" / not a rice leaf | Built | threshold 0.803 + leaf guard; pytest |
| FR6 | Description + actions from reviewed KB | Built, **review pending** | 68 passages, all `draft_needs_expert_review` (see `KB_SOURCES.md`); advice card on the result page shows the draft badge |
| FR7 | No account needed, photo not kept | Built | check works signed-out; server keeps no photo; history stores only the result on the phone |
| FR8 | Account, sign in, password reset by email, delete, save result (date/disease/upazila only) | Built | `accounts.py`; reset e-mail goes to SMTP if set, otherwise to `data/outbox/`; in demo mode the reset link is shown on screen |
| FR9 | Browse officers, choose time, book, simulated payment, view and cancel | Built, payment **simulated** | `officers.py`, `marketplace.py`; no money, no card/phone numbers |
| FR10 | Hold unpaid booking, release it, never double-book | Built | 10-minute hold, concurrency test in `test_platform_market.py` |
| FR11 | Officer applies; listed only after approval | Built | `/officers/apply`, admin approve/reject |
| FR12 | Officer slots, sessions, earnings; farmer identity hidden unless shared | Built | "Farmer #n" unless the farmer ticks share; photos never sent |
| FR13 | Farmer opts in to area report, can stop any time | Built | share tick on save, "withdraw all" |
| FR14 | Upazila sees totals only, only if >= k reports | Built (k = 5) | numbers below k are not sent at all by the API |
| FR15 | Owner sees paid bookings and commission, approves applications | Built, payments **simulated** | admin tabs |
| FR16 | Ask a question in Bangla/English, answer only from KB with source, "I don't know" otherwise | Built, **review pending** | extractive retrieval, no generated text; `ASSISTANT_EVAL.md` |
| FR17 | Rank officers by disease, language, free time, show reasons | Built | score 0-100 with reason chips |
| FR18 | Early-warning flag for upazila | Built, data **simulated** | Poisson rule; `EARLY_WARNING_EVAL.md` |
| FR19 | Privacy notice and terms | Built, **drafts** | `/privacy`, `/terms`; need a human/legal review before real use |
| FR20 | Admin replaces the model without code change | Built | admin "Model" tab: validated in a temp copy, old files backed up, hot swap |

## AI requirements
| # | Status | Evidence / gap |
|---|---|---|
| AI1 | Done, but different data than the proposal text | 4,288 photos from **three** datasets (RiceLeafBD + GitHub field set + Dhan-Shomadhan), 7 classes; counts and split in `README.md` / `RESULTS.md`. The proposal still says "5 diseases, 2,545 images": update it. The model in the app includes 889 Dhan-Shomadhan photos (`MODEL_COMPARISON.md`) |
| AI2 | Done | near-duplicate grouping, group-aware split (`ml/audit_data.py`, `ml/make_splits.py`) |
| AI3 | **Not done** | only EfficientNet-B0 was trained for the final model. A 3-network comparison needs a GPU (Colab) run. Do not claim it |
| AI4 | Done | temperature scaling, ECE 0.022 on the 613-photo test split (`RESULTS.md`) |
| AI5 | Done | threshold chosen on validation; tested on 23 non-rice images (none got a disease name) and on blurred/dark photos |
| AI6 | Partly | Grad-CAM for every confident result; a by-hand check of a sample of heat-maps is **not written up** |
| AI7 | Done, optimistic | `ASSISTANT_EVAL.md`: question sets were written by us, so real users will do worse |
| AI8 | Done | 32 dose/prescription questions on the TEST set, all refused; also a unit test |
| AI9 | Done, simulated | `EARLY_WARNING_EVAL.md`, `ml/early_warning_sim.py`; officer-match is rule-based and covered by tests, not by a separate evaluation |
| AI10 | Not measured on a stated machine | typical check takes a few seconds on the CPU here; no formal timing report yet |

## Not built
* Call/video session itself (a booking is a time slot; no live session tool).
* Real payment gateway (bKash/Nagad/card are sandbox buttons).
* Real SMS/e-mail by default (needs SMTP settings).
* Diseases outside the 7 classes (leaf scald, hispa, nutrient problems...).
* Expert review of KB passages, Bangla wording and the legal pages.

## Test counts (28 Nov)
pytest: see `docs/TEST_SUMMARY.txt` (written by the build). vitest: 43.

# Knowledge base: sources and review checklist

The assistant and the advice card on the result page copy sentences from `backend/app/kb/passages.json` (68 passages, Bangla + English).
They are **AI-drafted summaries of the sources below. Every passage is marked `draft_needs_expert_review`** and the app shows a "draft" badge.
Nothing here has been checked by an agronomist yet. No pesticide names or doses are included on purpose.

## Sources
| id | Source | Used for |
|---|---|---|
| S1 | PhilRice / IRRI, *How to Identify a Disease and Its Causes (Major diseases of the rice plant)* https://www.philrice.gov.ph/wp-content/uploads/2023/02/Major-diseases-of-the-rice-plant-in-the-Philippines.pdf | symptoms, general management |
| S2 | BAMIS (Department of Agricultural Extension, Bangladesh), *Diseases Information: Rice* https://www.bamis.gov.bd/en/diseases/1/all/76/ | Bangladesh disease notes |
| S3 | Sri Lanka Dept. of Agriculture, brown spot notes https://doa.gov.lk/?p=25372 | brown spot |
| S4 | Sri Lanka Dept. of Agriculture, narrow brown leaf spot notes https://doa.gov.lk/?p=25430 | narrow brown spot |
| S5 | Pacific Pests, Pathogens & Weeds (ACIAR / Pacific Community), Rice blast, fact sheet 252 | blast |
| S6 | same series, Rice bacterial leaf blight, fact sheet 418 | bacterial leaf blight |
| S7 | same series, Rice green leafhopper, fact sheet 417 | tungro (vector) |
| S8 | APS *Plant Health Instructor*, Rice Sheath Blight | sheath blight |
| PLATFORM | written by the project team (how to take a photo, when to call an officer) | not an external source |

Passages per topic: Blast 14, Bacterial leaf blight 11, Brown spot 10, Tungro 10, Sheath blight 9, Narrow brown spot 7, healthy leaf 3, general 4.

## Review checklist for Shihab and Jubayer (please do this before the final report)
1. Open `backend/app/kb/passages.json`. For each passage read `text_en`, `text_bn` and open its `source_id` link.
2. Tick only if the sentence is true for **Bangladesh** rice and the source really says it. If not, fix or delete it.
3. Fix Bangla that sounds unnatural to a farmer (short words, no textbook terms).
4. Make sure no passage names a pesticide or a dose.
5. Edit `passages.json` directly (do NOT re-run `build_kb.py`: it rebuilds the file from its own tables and would erase your edits). Change `review_status` to `reviewed` only for passages you checked, then run `pytest tests/test_knowledge.py`. The app then drops the "draft" badge for a disease when all of its passages are reviewed.
6. Better still: ask the sir or a DAE/BRRI officer to sign the review. Write who reviewed and when in the report.

Licence note: passages are our own short summaries with the source named; check each site's reuse terms before publishing the app.

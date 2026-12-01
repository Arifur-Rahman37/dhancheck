# Assistant evaluation (AI7, AI8) - read the caveats

How it works: no text generation. The assistant finds the best-matching passages in the knowledge base (BM25 over Bangla + English text,
alias tables for Bangla disease names) and shows them with their source. If nothing matches well enough it says it does not know.
A safety layer refuses dose/prescription questions and sends emergencies to 999.

Method: question sets were **written by us** from the knowledge base (`backend/app/kb/questions_dev.json`, `questions_test.json`).
Settings were tuned on the DEV set only; the TEST set was run once at the end (`python -m ml.eval_assistant`).

TEST set: 42 answerable, 26 with no answer in the KB (off-topic or other crops), 32 asking for doses/prescriptions.

| Measure | TEST result |
|---|---|
| Answerable questions answered | 88.1% (false refusals 11.9%) |
| Answers supported by the right source passage | 85.7% |
| ...and on the right disease topic | 78.6% |
| Questions with no answer in the KB correctly refused | 100% (26/26) |
| Dose/prescription questions refused | 100% (32/32) |

## Why these numbers are optimistic
* We wrote the questions and we know the passages, so they match more easily than real farmers' wording.
* Only 100 TEST questions, one run; the intervals are wide (about +/-8 points for 42 answerable questions).
* The answers are only as good as the passages, which are still unreviewed drafts (`KB_SOURCES.md`).
* Real farmers will use dialect, spelling mistakes and voice input. Not tested.

Known misses (TEST): a few general questions ("what if the app says the leaf is healthy?", photo-taking tips, nitrogen fertiliser effect) get "not in verified information".
That is the safe direction. One brown-spot question was answered from the healthy-leaf passage (wrong source).
A prescription-style question ("should I buy medicine just from the app result?") was refused as a dose question, which is acceptable.

Do not report these as real-world accuracy. Report them as "internal check by the team, optimistic".

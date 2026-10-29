# Holdout policy

The holdout cases (`bench/cases/holdout/`, `split: holdout`; plus the 74 legacy cases already marked `holdout`) exist to answer one question: does the
app work on requests it was not tuned against? That only works while nobody tunes against them.

## Rules
1. **Never read holdout failures to tune prompts.** Do not edit `chartbot/prompts.py`, schema descriptions or recipe choices in response to a
   specific holdout case. Look at dev failures only.
2. **Review aggregates only.** The report shows holdout pass rate overall and per chart type, plus the dev-minus-holdout gap. It never lists holdout
   case ids, prompts or messages (`bench/tools/make_report.py` enforces this). Do not open `results.csv` rows for holdout cases.
3. **A holdout failure that exposes a real bug** is fixed from the general principle, then covered by a NEW dev case written for the bug. Never copy
   the holdout prompt into dev.
4. **Rotate or replace leaked cases.** If a holdout prompt or its expected result was seen while tuning (pasted into a chat, discussed in a review,
   copied into a dev case), retire it: move it to `bench/cases/retired/` and write a replacement in a different style on a different dataset or
   column set. Record the swap in the commit message.
5. **The default run excludes holdout.** `python -m tests.evals.run_eval` skips it; use `--include-holdout` or `--split holdout`, and do that
   sparingly (for a baseline or before a release), not after every prompt tweak.
6. **Holdout differs from dev by construction.** Each holdout case uses a different dataset or different columns than every dev case of its chart type
   and phrasing below 0.6 similarity to them (`bench/tools/check_distinct.py` checks both).

## Reading the gap
`dev pass rate - holdout pass rate` over suite cases is the overfitting signal. A gap above about 10 points after a prompt change means the change
helped the dev wording, not the behaviour. Holdout is small (7 cases per chart type), so judge the aggregate, not single types.

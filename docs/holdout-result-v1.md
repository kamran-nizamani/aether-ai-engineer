# Holdout v1: do not promote the anchored filter

The candidate passed the same-hit retention gate but failed the negative
review gate. Keep the existing CLI defaults unchanged. The optional anchored
filter remains experimental; neither mode is shown to be release-ready by this
benchmark.

| Measure | Default hybrid | Anchored hybrid |
| --- | ---: | ---: |
| Top-five changed-path hits | 12/26 | 13/26 |
| Positives receiving any review | 26/26 | 25/26 |
| Unrelated controls receiving a review | 6/6 | 0/6 |
| Vocabulary-sharing out-of-scope controls receiving a review | 6/6 | 5/6 |
| All negative controls receiving a review | 12/12 | 5/12 |

The candidate retained 11/12 of the same top-five hits (91.7%; gate ≥80%).
It lost xarray #4094, and gained xarray #4493 and scikit-learn #14983. It
reviewed 5/12 negative controls (41.7%; gate ≤25%, at most three). Sample
minimums were met. The scorer exited 1. No cases or thresholds changed.

All 28 snapshot hashes matched the frozen lock (9,231 Python files). The
single official ranking used the unchanged planner at 5448f61, top five, and
the [frozen scoring protocol](holdout-run-v1.md). The protocol and runner
were committed locally as eb4fdc8ca5180e4416ec4387a10114b8fbfe07e7 before
the run. The [per-case rows](../evaluation/reports/holdout-v1.json) and
[gate output](../evaluation/reports/holdout-v1-gates.json) are included.
Scoring made no network calls and executed no target source. Python emitted
syntax warnings while parsing some historical blobs, not execution errors.

From a clean checkout, all 36 unit tests passed. An offline CLI check
produced one independently verified shipping citation, and an unrelated
query produced none. These fixtures are historical package-source examples
and authored controls, not end-to-end bug-fix or security results. Treat
these holdout cases as known after this report; if the filter changes,
preregister a fresh independent holdout before making another release claim.

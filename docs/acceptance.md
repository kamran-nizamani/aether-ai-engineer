# Offline release gate v1 (preregistered)

The previously measured Astropy, Sphinx, Flask, Requests and pytest sets,
and all authored controls accompanying them, are development data.
Do not use them to make the final acceptance claim.

Before running the final check, freeze its manifest, snapshots, labels,
candidate commit and the command in Git. Use repository-disjoint snapshots
for final positives and negatives. Use ordinary non-security Python bugs,
with one pinned pre-fix revision and recorded expected production paths for
each positive. Use both clearly unrelated and same-domain, vocabulary-sharing
out-of-scope negative controls. Make negative types and their evidence explicit
in the manifest and report each cohort; do not claim safety from generic
out-of-domain text alone. Check fixture completeness before scoring; a
missing snapshot does not count as an abstention. Keep every frozen case in the
report and document failures. If the manifest is altered or the candidate
tuned after inspecting scores, mark that run development-only and freeze a new
independent set for final acceptance.

Compare the candidate with unfiltered default hybrid on the same cases and
top-five limit:

- Retain **at least 80%** of the baseline's *same* top-five hits. Gains are
  reported separately and cannot cancel losses on baseline hits.
- Produce reviews on **at most 25%** of all labeled negative controls. Retain
  the full denominator and report removed, unchanged and newly introduced
  reviews. Separately report positive review coverage, without adding a
  post-hoc numerical requirement.
- Require **at least 10 baseline hits** and **at least 12 negatives**; under
  either minimum, mark the result insufficient, not pass. Undefined rates are
  displayed as null. Ratios compare as exact fractions before rounding for
  display.

The retention maximum loss (one hit in five) and negative cap (one review in
four) are engineering budgets for this prototype, not population claims or
production reliability guarantees. Earlier selective evaluation fell well
short on retention; the numerical gate is not timed to accept it. The
minimum counts prevent empty or tiny denominators but still give wide
uncertainty. On a pass, publish counts and failure examples alongside rates.
This gate measures retrieval evidence, not bug fixes, and uses no model.

Run:

```sh
python -m evaluation.acceptance REPORT.json --baseline hybrid --candidate hybrid+candidate
```

The report maps each run name to `positives` rows
(`id`, `review`, `top5`) and a `negatives` map from ID to review boolean,
the same case-results shape as the prior selective evaluator. Scoring checks
alignment; corpus independence, labels and per-type interpretation must be
documented separately. Exit codes: 0 pass, 1 fail, 2 insufficient or invalid
input. This preregistration includes no new hold-out results.

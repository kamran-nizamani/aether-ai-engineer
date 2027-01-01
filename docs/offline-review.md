# Reviewing an issue offline

Use a trusted local directory of Python source and remove credentials or
private examples from the issue text before sharing results. Aether reads
source only. It does not execute the target, run its tests, make network calls,
or apply code changes. Input limits are not a security sandbox.

From a checkout with Python 3.11 or later:

```sh
python -m aether examples/sample --issue "shipping total" > plan.json
python -m aether.provenance examples/sample plan.json --issue "shipping total"
```

Use the same local snapshot and the original issue when verifying. The example
returns a plan with `status: review` and a citation to `shipping.py`; the
verifier returns `{"status": "verified", "citations": 1}`. Inspect the cited
lines in context. `citation_terms` occur in those lines, while `matched_terms`
may come from elsewhere in the file or from its path. Verified provenance
does not establish relevance, root cause, or a working fix. The proposed
review steps are for a human to carry out; `tests_executed` remains false.

An unrelated query such as `quasar nebula` gives `insufficient_evidence`, an
empty evidence list, and exit code 0. That is an abstention, not proof that
the issue is invalid. A source change after generating a plan invalidates the
snapshot hash; regenerate from the intended snapshot instead of editing the
hash. Invalid inputs or failed verification exit with code 2; distinguish
these errors from a successful abstention.

## Known failure cases

- Shared terms can rank an unrelated file or an overly broad symbol. A valid
  citation may establish only that the text exists.
- Synonyms, vague descriptions, dynamic dispatch or missing modules can hide
  relevant code. Only eligible local Python files contribute evidence.
- Experimental filters can drop real matches. The later anchored rule retained
  12 of 15 of the same baseline hits across reused development sets. The
  separate [archived holdout](holdout-result-v1.md) retained 11/12 but failed
  the negative-review gate (5/12, cap 3/12). It remains experimental;
  this walkthrough is not an independent retrieval evaluation.
- A file-count, per-file size, or aggregate-size violation is a rejected
  input, not a negative prediction. See the
  [bounded-input benchmark](resource-limits.md) for exact boundary tests.

See the [release criteria](acceptance.md) and [frozen corpus](holdout-v1.md)
and its archived result before interpreting experimental modes.

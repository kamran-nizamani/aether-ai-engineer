# Offline candidate check (not a release decision)

Checked on Linux with Python 3.12.16 in a fresh local Git clone. No
install, API key, dependency download, or external service was used. A
CPython audit hook denied socket events in the tests and CLI checks;
attempting to create a Python socket failed as a control. This checks the
Python path, not a system-level sandbox. The target source was not run.

| Check | Result |
| --- | --- |
| Unit tests | 34 passed |
| Synthetic CLI evaluation | Hybrid top-one 7/10, lexical 0/10, both top-five 10/10, both abstained on 2/2 authored unknowns |
| Documented match, plan → provenance verification | Review and one verified citation |
| Documented unrelated query, plan → provenance verification | Successful abstention and zero verified citations |
| Stale snapshot after changing its source | Rejected with the expected mismatch, exit 2 |
| Bounded resource check | 27 expected outcomes on the same Aether package bytes; see [report](resource-limits.md) |

The synthetic ranking values check the existing demonstration only; they
are not evidence of real-world quality. This candidate check did not score the [final holdout](holdout-v1.md).
The separate [archived final gate result](holdout-result-v1.md) subsequently
failed; the anchored filter remains opt-in and the preregistered thresholds
are unchanged. Neither this check nor the archived result is release approval.

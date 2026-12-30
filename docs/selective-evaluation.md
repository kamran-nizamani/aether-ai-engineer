# Selective retrieval experiment

The default retrieval behavior returns a candidate when source vocabulary
overlaps the issue. The optional rule instead checks for two locally rare
query terms in the same cited line or AST symbol, using a fixed document
frequency cutoff of 10% (integer floor, minimum one file).

On the second repository set (Flask, Requests and pytest), both unfiltered
modes surfaced files for five of six unrelated queries. The opt-in filter
surfaced none, but it also removed most useful evidence:

| Mode | Positive queries with a result | Correct file in top five | False review |
| --- | ---: | ---: | ---: |
| Lexical | 10/10 | 7/10 | 5/6 |
| Lexical + selective | 2/10 | 1/10 | 0/6 |
| Hybrid | 10/10 | 7/10 | 5/6 |
| Hybrid + selective | 0/10 | 0/10 | 0/6 |

This is not a useful production default: zero false reviews on a tiny sample
is not success when nearly every positive also loses its evidence. Both repo
sets and the negative examples were defined in earlier work. This checks the
trade-off on distinct repos, not a blind unseen final test. Tests verify CLI
behavior and evidence handling, not defect diagnosis. Keep selective opt-in
and require a new independent set before adopting a less strict gate.

Reproduce with `python evaluation/selective.py SNAPSHOTS --set first` and
`python evaluation/selective.py SNAPSHOTS --set second` using the corresponding
pinned manifests and the existing snapshot instructions.

On first-set Astropy and Sphinx positives, lexical top five was 9/10 before
and 4/10 after filtering; hybrid was 8/10 before and 2/10 after. We recorded no
negative examples for the first set. The checked-in selective results contain
per-case decisions for both sets.

## Less strict anchor rule

`--anchored` retains a candidate when its selected source line or AST symbol
contains two distinct query terms, including at least one locally rare term
(the same 10% frequency cutoff as `--selective`, with a one-file minimum).
If the chosen anchor fails, the rule checks other lines in the same file and
cites the highest-scoring qualifying line, breaking ties by earliest line.
A match on another line, in the path alone, or consisting of the same term
twice does not qualify. If nothing qualifies, it abstains. File scoring is
still baseline scoring, and neither the default nor the old filter changes.
The rule is a vocabulary heuristic, not confidence that a file explains a bug.

In hybrid mode, a named long option such as `--fixtures` can additionally
qualify through an exact string argument to a syntactically matching
`add_argument` or `addoption` call. The citation points at the argument,
not a mention in a comment or a longer option with the same prefix. This
does not resolve the callee, verify a particular parser, or diagnose behavior.
Lexical mode, the defaults and the older selective rule do not use this fallback.

On the same two **development** sets, the option fallback recovered the expected
fixture-listing file on one formerly missed case. It retained 12/15 of the
same baseline top-five hits (previously 11/15), with 13 top-five hits in total
and 0/6 false reviews on the existing negatives. This is not the final
acceptance result: these cases informed the change and the negative set is
too small for release acceptance.

Reproduce the development-only comparison:

```sh
python -m evaluation.prepare DEV_SNAPSHOTS
python evaluation/selective.py DEV_SNAPSHOTS --set first --include-anchored
python evaluation/selective.py DEV_SNAPSHOTS --set second --include-anchored
```

This command does not read or score the frozen final holdout. The separate
[single archived holdout result](holdout-result-v1.md) failed acceptance on
negative reviews despite passing retention. Keep the default unchanged and
do not use the now-seen holdout to tune another filter.

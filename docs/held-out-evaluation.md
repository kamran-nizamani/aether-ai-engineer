# Held-out source retrieval evaluation

Ten fixed cases from [SWE-bench Lite](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Lite):
five Astropy and five Sphinx cases not used for the initial synthetic baseline.
Queries are the first line of each public issue narrative. Gold targets are Python
files touched by the reference patch that existed in the pre-fix source package.
The evaluator never inputs the patch into ranking, imports target code, or runs
target tests. It checks if at least one gold file appears in the first 1 or 5
results and whether returned line ranges exist.

Original main at `d00af62` rejected all ten full package snapshots because each
contained Python files larger than 128,000 bytes. This branch raises the per-file
limit to 384,000 bytes and adds a 32 MiB total limit; ranking is unchanged.

| Mode | Top 1 | Top 5 | Valid ranges |
| --- | ---: | ---: | ---: |
| Lexical | 4/10 | 9/10 | 50/50 |
| Lexical + AST | 6/10 | 8/10 | 50/50 |

AST helps first place here but loses one top-five match. Do not change the default
based on this small convenience sample. Next compare rankings on independent
repositories and add meaningful no-match cases before trusting abstention.
Valid ranges do not show that the cited lines explain the defect. These are file
retrieval scores, not all-files recall, a repair score, or a SWE-bench solve rate.

## Reproduce

With Python 3.12 and Git, prepare an unused directory once, then score offline:

```sh
python evaluation/prepare.py /tmp/aether-snapshots
python evaluation/evaluate.py /tmp/aether-snapshots
python evaluation/audit.py /tmp/aether-snapshots
python evaluation/selective.py /tmp/aether-snapshots --set first
python evaluation/selective.py /tmp/aether-snapshots --set second
```

Only preparation needs network access. It fetches the full commit IDs in the
checked-in manifests from public GitHub repositories and copies regular Python
source blobs from each nominated package to `SNAPSHOTS/<id>/`. It does not check
out the dependency trees, install them, run their code, or follow symlinks.
Existing output directories are not reused. Before scoring, the evaluators
reject missing or empty source snapshots and missing gold paths; a real
abstention on a valid snapshot still contributes to the score. Per-case
results and source fingerprints are recorded in `evaluation/results.json`.

## Second set and false-review audit

A separate convenience sample, selected before scoring, contains ten additional
SWE-bench Lite title queries: Flask (2), Requests (3), and pytest (5). Six
invented, unrelated queries deliberately use everyday engineering vocabulary.
A false review is any returned candidate on a known out-of-scope query.
As above, we score any changed source file, not a verified fix.

| Method | Top 1 | Top 5 | False reviews |
| --- | ---: | ---: | ---: |
| Lexical | 2/10 | 7/10 | 5/6 |
| Lexical + AST | 1/10 | 7/10 | 5/6 |
| Equal-weight reciprocal-rank fusion | 2/10 | 7/10 | 5/6 |

Across both positive sets, lexical is 6/20 top one and 16/20 top five; hybrid is
7/20 and 15/20. Fusion was tested only on the second set and was not added to
the CLI. The high false-review count shows that overlap is not evidence of
scope. Keep output advisory and work on an explicit abstention gate next.
This is not a representative accuracy estimate.

Preparation also reads `evaluation/secondary_issues.json` and respects its
package paths (e.g. `src/_pytest`). Negative queries reuse those snapshots.
The manifest, query text and complete rankings are checked in; upstream
repository files and patches are not.

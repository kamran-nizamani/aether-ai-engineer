# Frozen repository-disjoint holdout v1

This fixture set was selected after committing the numerical thresholds at
[`b3bae85`](https://github.com/kamran-nizamani/aether-ai-engineer/commit/b3bae85a5f438ff9f3435ee3a92ff93661e3980d)
and before running either ranker on a held-out case. The only verification
performed here is source and label validation. Do not use these cases to
select or tune a gate. Freeze the future candidate commit and scoring command
before any final retrieval run. See [the preregistered gates](acceptance.md).

| Cases | Source repositories | Count |
| --- | --- | ---: |
| Ordinary, resolved Python behavior bugs | Matplotlib, scikit-learn, xarray | 26 |
| Authored clearly unrelated controls | NumPy, Seaborn | 6 |
| Authored vocabulary-sharing out-of-scope controls | NumPy, Seaborn | 6 |

All five source repositories are disjoint from the development repositories,
and the positive and negative repositories are disjoint from each other.
Positives select package roots under `lib/matplotlib`, `sklearn` and `xarray`.
The benchmark is package-source retrieval, not whole-repository or fix
validation. Controls use the `numpy` and `seaborn` package roots from published
tags with peeled commit pins. An authored control is an expected abstention,
not a claimed real ticket. Same-domain controls explicitly describe behavior
owned by another project; rationale is recorded per case.

Positive labels use [the official pinned SWE-bench Lite test artifact](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Lite/blob/6ec7bb89b9342f664a54a6e0a6ea6501d3437cc2/data/test-00000-of-00001.parquet)
(SHA-256 in the manifest). The pre-fix commit and changed-path labels come
from its `base_commit` and patch header. Each reporting query is a manually
screened paraphrase describing behavior, not the patch text. The per-case
upstream PR and pre-fix commit are linked. All 26 canonical GitHub PRs were
independently checked as merged and confirmed to list the expected source path.
New features, persistence/security
cases, non-package source and unresolved ambiguities were excluded before
looking at any retrieval outcome. Labels are a changed-file proxy, not a
claim those files were the only useful evidence.

## Verify without ranking

Use an empty destination whose parent already exists:

```sh
python -m evaluation.holdout prepare /tmp/aether-holdout-v1
python -m evaluation.holdout verify /tmp/aether-holdout-v1
```

Preparation fetches Git objects from the canonical public HTTPS repositories,
checks exact pre-fix commit object IDs and copies bounded regular Python blobs
under the specified package trees. It never checks out or executes target code.
The manifest is SHA-256 locked; each snapshot is locked by path and SHA-256
file-content identity, and all expected positive paths and negative sources
must be present. Verification is local and does not rank or contact GitHub.
Preparation is not considered complete until these checks pass. Object IDs
and bytes were verified; this is not a claim about source commit signatures.

At the freeze, no performance result was available. The subsequent
[single archived scoring run](holdout-result-v1.md) failed the release gate.
The manifest and snapshot lock remain unchanged; treat these cases as seen,
not a fresh holdout for further tuning or acceptance. This curated corpus is
small, mostly scientific Python and historical tasks. Do not drop cases,
lower thresholds or reinterpret it as an end-to-end bug-fixing benchmark.

## Archived evidence audit

The public Git history contains the threshold commit b3bae85 and frozen
manifest and lock at e429168 before the archived report at ba64305. The
ranker tree at 5448f61 is identical to that at ba64305. The present manifest,
lock, per-case paths and gate report match those archived Git objects.
Offline regression tests check the archived file hashes, every case ID and
label, path-derived review and top-five outcomes, both negative cohorts, and
exact regeneration of the failing gate report from stored rows. This audit
does not reconstruct the 28 source snapshots or rerank the 38 cases. The
protocol's documented local pre-scoring commit eb4fdc8 is not in the fetched
public branch history, so this does not independently establish the original
local execution chronology.

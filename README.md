# Aether AI Engineer
Offline, read-only Python issue triage with source evidence. This is the
deterministic baseline, not an LLM agent or an automated repair tool.

Requires Python 3.11+; no third-party dependencies or API keys.

```sh
python -m aether examples/sample --issue "shipping total rounds weight price"
python -m unittest discover -s tests -v
python tests/evaluate.py
```

GitHub Actions runs the offline regression suite, the plan/verify CLI
round trip, and the small synthetic smoke evaluation on Python 3.11 and 3.12.
These checks use repository fixtures only; they do not access user projects,
models, hosted services, or publish deployments.

Each result contains a snapshot hash, source-line evidence, and a review
checklist or an explicit abstention. Switch to `--mode lexical` to compare
against lexical search alone. See [architecture](docs/architecture.md),
[security](SECURITY.md) and [contributing](CONTRIBUTING.md).

See the [held-out source retrieval evaluation](docs/held-out-evaluation.md) for pinned public cases and limitations.

The experimental `--selective` option asks for fewer, more specific evidence suggestions. It may
abstain on real issues described without a distinctive source phrase. The
default ranking is unchanged; see the evaluation before choosing a mode. The separate experimental
`--anchored` rule also accepts a less rare second term, and can switch to a
specific source line when the selected symbol is too broad. See the
[development-only comparison](docs/selective-evaluation.md#less-strict-anchor-rule)
before using either flag as an evidence filter.

The [archived repository-disjoint holdout v1 result](docs/holdout-result-v1.md)
failed the release gate: anchored hybrid retained 11/12 of the same baseline
top-five hits but reviewed 5/12 negatives (the preregistered cap was 3/12).
Keep both filters experimental and the default unchanged. CI now checks the
archived case labels and gate output without reranking the seen holdout; a
changed ranker needs a fresh frozen holdout for any new acceptance claim.

### Verify source citations offline

```sh
python -m aether examples/sample --issue "shipping total" > aether-result.json
python -m aether.provenance examples/sample aether-result.json --issue "shipping total"
```

`matched_terms` records whole-file and path ranking terms; `citation_terms`
records only terms found on the cited lines. Each citation includes the
SHA-256 of the original file bytes and the SHA-256 of its decoded line span
re-encoded as UTF-8, preserving line endings. The verifier checks the local
snapshot, exact bounds, hashes, whole-file/path matching terms and citation-span
terms without reranking or running source. A non-null symbol must also match
an actual named function, async function, or class and its exact AST line span
in hybrid mode. Line-only citations make no symbol claim. It does not verify
ranking order, whether the citation explains a bug, or whether a fix works.

The ranking uses accurate summation of inverse-frequency weights to avoid
set-iteration-order rounding differences in weighted ties (including Python
3.11). Equal scores retain the existing path or earliest-line tie-break. This
fix does not recompute the archived held-out benchmark or validate ranking quality.
A legitimate abstention can verify with zero citations. If a non-excluded
source directory cannot be enumerated or a listed Python path disappears or
cannot be inspected, both commands fail with exit code 2 instead of reporting
a partial snapshot as successful. The reader also compares the opened file's
identity, type, size and available modification/change timestamps with its
enumerated metadata before and after the bounded read. This rejects observable
in-place changes as well as replacements. On POSIX it uses no-follow/nonblocking
open flags where available, rejecting a last-path component swapped to a symlink,
FIFO, or different file. These checks cannot detect all writes on every filesystem
or changes after the final check; use stable local source while scanning. They
do not make directory traversal race-proof or the snapshot immutable.

### JSON result contract

The plan emits `schema_version: 1`, an integer identifying the shape of the
JSON result. Required fields are `snapshot_sha256`, `mode`, `status`,
`evidence`, `review_steps` and `tests_executed`. Each evidence row requires
`path`, inclusive `start_line` and `end_line`, nullable `symbol`,
`matched_terms`, `citation_terms`, `file_sha256` and `span_sha256`.
`selection` is present when using the experimental filter. Additional fields
are allowed; version 1 will keep its required fields and types. The verifier
rejects unversioned/malformed or unsupported results with CLI exit code 2.
Pass a stable local regular result file (a symlink to a regular file is allowed).
The verifier checks the opened descriptor against its earlier identity, type,
size and available modification/change timestamps before and after the bounded
read. The selected result path is checked again after reading, so a symlink
redirected to a different target or removed during the read cannot silently
verify the old target when the change is observable. On POSIX a raced FIFO
does not block the reader. Named pipes and other nonregular paths are rejected.
Observable in-place writes are rejected, but transient changes between checks
and later changes are not universally detectable; keep result files stable.
Result JSON must be at most 1 MiB and 64 levels deep (root at level 0),
with unique object keys and finite floating-point numbers, including optional
fields. Non-finite values and excessive nesting are rejected;
rerun older plans to regenerate versioned JSON. A valid abstention remains a
successful plan (exit code 0), not missing data.

### Offline workflow and limits

See [reviewing an issue offline](docs/offline-review.md) for a worked
plan/verify example and known failure cases. The
[resource benchmark](docs/resource-limits.md) checks the CLI's exact input
limits without executing source or ranking the held-out corpus.

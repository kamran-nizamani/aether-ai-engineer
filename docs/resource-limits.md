# Bounded input and runtime benchmark

On Linux with Python 3.11+ and Git, from the source checkout:

```sh
python -B -m evaluation.benchmark_limits . > /tmp/aether-limits.json
```

The command creates temporary synthetic Python files, measures the real
offline hybrid CLI in fresh processes, and deletes the files afterward.
The CLI reads but never executes them. The driver checks a clean Aether
package in Git and records its commit, Python version, OS, and CPU. The input
cases are independent of the development and held-out retrieval corpora.

| Isolated bound | Exact limit | One beyond the limit |
| --- | ---: | ---: |
| File count | 1,000 files | 1,001 files |
| Single Python file | 384,000 bytes | 384,001 bytes |
| Snapshot bytes | 33,554,432 bytes | 33,554,433 bytes |

Exact fixtures must produce a review for a matching query or a successful
abstention for a nonmatching query. Plus-one fixtures must exit with code 2
and the expected limit error. Each of the nine cases is repeated three
times by default with distinct Python hash seeds; repeated stdout must have
the same SHA-256 within each case.

## Observed results

[Raw report](../evaluation/reports/limits-python3.12-linux.json):
Aether package commit `36e40d9`, Python 3.12.16 on cloud AMD EPYC 9V74 Linux.
All 27 runs passed their assertions.

| Exact fixture | Query | Median runtime | Maximum CLI peak RSS |
| --- | --- | ---: | ---: |
| 1,000 files | Unrelated | 0.102 s | 14.00 MiB |
| 1,000 files | Matching | 0.127 s | 14.25 MiB |
| 384,000 bytes | Unrelated | 0.060 s | 15.68 MiB |
| 384,000 bytes | Matching | 0.074 s | 15.77 MiB |
| 32 MiB total | Unrelated | 1.221 s | 45.25 MiB |
| 32 MiB total | Matching | 3.249 s | 46.12 MiB |

Runtime covers process startup and CLI work, not fixture creation. Peak RSS
is the Linux CLI subprocess high-water mark. Disk-cache state was not
controlled. These observations are specific to the fixture shapes and the
runner, not latency guarantees, worst-case bounds, or a measure of retrieval
quality. No final holdout was scored.

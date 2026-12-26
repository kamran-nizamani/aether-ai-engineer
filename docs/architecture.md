# Offline baseline
User-provided issue → bounded local Python snapshot → lexical ranking → optional
AST symbol ranking → source-line evidence and JSON review checklist.

The snapshot digest covers sorted relative paths and each eligible Python file's
raw-byte hash. Hidden and explicitly excluded directories and symbolic links
remain outside the snapshot. A directory enumeration error aborts both planning
and verification instead of silently hashing a partial tree. It is not a Git revision or a hash of non-Python files. Retrieval
cannot prove a bug exists. Missing evidence produces an explicit abstention.

Future gates: evaluate on independent labeled cases, add a reviewed model adapter,
then consider read-only GitHub integration. Patch proposals, isolated tests, and
human-approved PR publishing are separate phases.

## Selective evidence (opt-in)

Count how many files contain each query term. The selective path requires two
query terms that each occur in at most 10% of files (rounded down, at least one
file) to appear together in the cited line or ranked AST symbol name. It removes
candidates that miss this check before selecting the top results. A run with no
remaining evidence explains whether no source matched or no specific anchor was
found. This is a deterministic cutoff, not calibrated confidence.

# Offline baseline
User-provided issue → bounded local Python snapshot → lexical ranking → optional
AST symbol ranking → source-line evidence and JSON review checklist.

The snapshot digest covers sorted relative paths and each readable Python file's
raw-byte hash. It is not a Git revision or a hash of non-Python files. Retrieval
cannot prove a bug exists. Missing evidence produces an explicit abstention.

Future gates: evaluate on independent labeled cases, add a reviewed model adapter,
then consider read-only GitHub integration. Patch proposals, isolated tests, and
human-approved PR publishing are separate phases.

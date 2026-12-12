# Aether AI Engineer
Offline, read-only Python issue triage with source evidence. This is the
deterministic baseline, not an LLM agent or an automated repair tool.

Requires Python 3.11+; no third-party dependencies or API keys.

```sh
python -m aether examples/sample --issue "shipping total rounds weight price"
python -m unittest discover -s tests -v
python tests/evaluate.py
```

Each result contains a snapshot hash, source-line evidence, and a review
checklist or an explicit abstention. Switch to `--mode lexical` to compare
against lexical search alone. See [architecture](docs/architecture.md),
[security](SECURITY.md) and [contributing](CONTRIBUTING.md).

See the [held-out source retrieval evaluation](docs/held-out-evaluation.md) for pinned public cases and limitations.

The experimental `--selective` option asks for fewer, more specific evidence suggestions. It may
abstain on real issues described without a distinctive source phrase. The
default ranking is unchanged; see the evaluation before choosing a mode.

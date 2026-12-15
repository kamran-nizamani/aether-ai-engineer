# Holdout v1 scoring protocol

The ranker is the exact source at 5448f61e06f13a3b274d891a88f9bcea7f3a80ef.
Only this protocol and its runner are added to that checkout.
The manifest SHA-256 is ed52b9c48d28a0e8f76dc09cac360fb7a68a2823a63b51ae2809b6b40683303c.
The snapshot lock SHA-256 is eae8e46553e1c2e556a91564c4f64b61268dc8f4e48b5545de79fab04b28a767.

After preparing the locked source snapshots, run once from the Git checkout
before inspecting any results:

```sh
python -m evaluation.holdout verify ../aether-frozen-source-dec15
PYTHONHASHSEED=0 python -m evaluation.score_holdout ../aether-frozen-source-dec15 > ../aether-holdout-v1-rows-dec15.json
python -m evaluation.acceptance ../aether-holdout-v1-rows-dec15.json --baseline hybrid --candidate hybrid+anchored > ../aether-holdout-v1-gates-dec15.json
```

Compare the unfiltered default hybrid with opt-in anchored hybrid, at five
retrieved paths on every paired case. Report the positive hit and review
counts and every lost or gained baseline hit; summarize both negative
cohorts separately. Use the unchanged acceptance gates in acceptance.md.
Do not drop cases, tune on this set, or promote the candidate after a failure.

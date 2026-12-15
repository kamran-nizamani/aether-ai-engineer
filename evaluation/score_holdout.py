"""Produce a paired report without running any target repository code."""
import argparse
import json
from pathlib import Path
import sys

from aether.__main__ import plan
from evaluation.holdout import (
    DEVELOPMENT, DIRECTORY, LOCK, MANIFEST, check_manifest, hash_file, matched_lock, read,
)


def deny_network(event, args):
    if event.startswith("socket.") or event in {"subprocess.Popen", "os.system", "os.exec", "os.posix_spawn"}:
        raise RuntimeError(f"Offline scoring disallows {event}")


def score(root):
    manifest, lock = read(MANIFEST), read(LOCK)
    development_repos = {
        row["repo"].casefold() for name in DEVELOPMENT for row in read(DIRECTORY / name)
    }
    positives, sources, negatives = check_manifest(manifest, development_repos)
    matched_lock(root, positives, sources, negatives, hash_file(MANIFEST), lock)
    if len(positives) != 26 or len(negatives) != 12:
        raise ValueError("Expected the frozen 26 positives and 12 negatives")

    output = {}
    for label, anchored in (("hybrid", False), ("hybrid+anchored", True)):
        def paths(case, snapshot):
            result = plan(root / snapshot, case["issue"], mode="hybrid", limit=5, anchored=anchored)
            return [row["path"] for row in result["evidence"]]

        positive_rows = []
        for case in positives:
            files = paths(case, case["id"])
            positive_rows.append({
                "id": case["id"], "review": bool(files),
                "top5": bool(set(files).intersection(case["expected_files"])),
                "retrieved_paths": files,
            })
        negative_paths = {case["id"]: paths(case, case["snapshot"]) for case in negatives}
        output[label] = {
            "positives": positive_rows,
            "negatives": {key: bool(value) for key, value in negative_paths.items()},
            "negative_paths": negative_paths,
            "negative_kinds": {case["id"]: case["kind"] for case in negatives},
        }
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot_root", type=Path)
    args = parser.parse_args()
    sys.addaudithook(deny_network)
    print(json.dumps(score(args.snapshot_root), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

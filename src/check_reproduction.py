"""Re-score every saved run and check that the metrics match the committed results.

No API calls: it re-parses the raw responses in runs/<run_id>/raw/ and re-evaluates them
against the gold labels, then compares the new results/<run_id>/ with a snapshot taken
before re-scoring.

Usage (from the repo root):  python -m src.check_reproduction [--keep]

Ignored on purpose:
- line endings in fields.csv (the csv module writes \\r\\n; git may store \\n),
- provenance fields in summary.json["run"] that record *where* the evaluation ran
  (gold_sha256 hashes the raw bytes of the gold files, so it changes with line endings;
  evaluator_git_commit / evaluator_git_dirty change with every commit).
Every metric must match exactly.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROVENANCE_KEYS = {"gold_sha256", "evaluator_git_commit", "evaluator_git_dirty"}


def run_ids() -> list[str]:
    """Committed runs only: a raw/ folder with saved responses and a matching results/ folder.

    Skips local working folders such as runs/scratch/ (git-ignored, no raw/ of its own).
    """
    return sorted(
        p.name for p in (ROOT / "runs").iterdir()
        if p.is_dir() and p.name != "scratch" and (p / "raw").is_dir() and (ROOT / "results" / p.name).is_dir()
    )


def rescore(run_id: str) -> None:
    for module in ("src.parse_responses", "src.evaluate"):
        subprocess.run([sys.executable, "-m", module, "--run-id", run_id], cwd=ROOT, check=True,
                       stdout=subprocess.DEVNULL)


def strip_provenance(summary: dict) -> dict:
    summary = dict(summary)
    summary["run"] = {k: v for k, v in summary.get("run", {}).items() if k not in PROVENANCE_KEYS}
    return summary


def compare(run_id: str, before: Path) -> list[str]:
    problems = []
    old_dir, new_dir = before / run_id, ROOT / "results" / run_id
    old_csv = (old_dir / "fields.csv").read_text(encoding="utf-8").splitlines()
    new_csv = (new_dir / "fields.csv").read_text(encoding="utf-8").splitlines()
    if old_csv != new_csv:
        problems.append(f"{run_id}: fields.csv differs ({len(old_csv)} vs {len(new_csv)} lines)")
    old_sum = strip_provenance(json.loads((old_dir / "summary.json").read_text(encoding="utf-8")))
    new_sum = strip_provenance(json.loads((new_dir / "summary.json").read_text(encoding="utf-8")))
    if old_sum != new_sum:
        diff_keys = sorted(k for k in set(old_sum) | set(new_sum) if old_sum.get(k) != new_sum.get(k))
        problems.append(f"{run_id}: summary.json differs in {diff_keys}")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--keep", action="store_true", help="keep the re-scored files instead of restoring the originals")
    args = parser.parse_args()

    ids = run_ids()
    with tempfile.TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / "results"
        shutil.copytree(ROOT / "results", snapshot)
        problems: list[str] = []
        try:
            for run_id in ids:
                rescore(run_id)
                problems += compare(run_id, snapshot)
        finally:
            if not args.keep:
                for run_id in ids:
                    shutil.rmtree(ROOT / "results" / run_id)
                    shutil.copytree(snapshot / run_id, ROOT / "results" / run_id)

    if problems:
        print(f"Reproduction check FAILED for {len(problems)} item(s):")
        for p in problems:
            print("  -", p)
        return 1
    print(f"Reproduction check passed: {len(ids)} runs re-scored, every metric matches the committed results.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

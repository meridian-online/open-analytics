#!/usr/bin/env python3
# /// script
# requires-python = "==3.12.*"
# dependencies = ["pyyaml==6.0.3"]
# ///
"""Hold every `uv@1` step's pinned `sha256` to the bytes of the script it runs.

A `uv@1` step names a Python script and pins it by SHA-256, and `arc` refuses the step
when the two disagree. `protocol-tests` runs such a step only for a Protocol that has a
tests.yaml whose cases do not fixture the step out, so an edit to the script (a
docstring is enough) in any other Protocol, or in an example, passes every pull-request
job and fails only at the next rebuild. This check covers every manifest under
`datasets/`, `examples/` and `analyses/`, without building `arc`. It reads each manifest as YAML, finds every step
whose `op:` is `uv@` anything, hashes the file its `with: script:` names (resolved from
the manifest's own folder, as `arc` resolves it) and compares the digest with the
step's `with: sha256:`.

A step with no `script:`, no `sha256:`, or a script that is not there is a failure, not
a skip. Every run prints how many `uv@` steps it checked across how many manifests, and
a root that is missing or holds no manifest is refused, because a check over an emptied
tree otherwise reads like a pass.

Usage: check_uv_digests.py [ROOT ...]  (default: the repository's datasets/, examples/ and analyses/)
Exit 0 when every digest agrees, 1 on a disagreement or missing input, 2 when a root
holds no manifest or a manifest cannot be parsed.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from typing import Any

import yaml

from protocol_steps import every_step

REPO = Path(__file__).resolve().parent.parent
DEFAULT_ROOTS = (REPO / "datasets", REPO / "examples", REPO / "analyses")

EXIT_OK = 0
EXIT_DISAGREEMENT = 1
EXIT_ERROR = 2


def uv_steps(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        step
        for step, _block in every_step(manifest)
        if str(step.get("op", "")).startswith("uv@")
    ]


def check_manifest(path: Path) -> tuple[int, list[str]]:
    """(uv steps checked, problems) for one arcform.yaml."""
    manifest = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(manifest, dict):
        raise ValueError(f"{path}: not a YAML mapping")
    problems: list[str] = []
    steps = uv_steps(manifest)
    for step in steps:
        name = step.get("name", "<unnamed>")
        where = f"{path}: step `{name}`"
        with_block = step.get("with") or {}
        script = with_block.get("script")
        pinned = with_block.get("sha256")
        if not isinstance(script, str) or not script:
            problems.append(f"{where} names no `script:`")
            continue
        if not isinstance(pinned, str) or not pinned:
            problems.append(f"{where} pins no `sha256:` for {script}")
            continue
        target = path.parent / script
        if not target.is_file():
            problems.append(f"{where} runs {script}, which is not at {target}")
            continue
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != pinned.strip().lower():
            problems.append(
                f"{where} pins sha256 {pinned} for {script}, but the file hashes to {actual}; "
                "arc refuses this step until they agree"
            )
    return len(steps), problems


def main(argv: list[str]) -> int:
    roots = [Path(a) for a in argv] if argv else list(DEFAULT_ROOTS)
    manifests: list[Path] = []
    for root in roots:
        found = sorted(root.glob("*/arcform.yaml")) if root.is_dir() else []
        if not found:
            print(f"no */arcform.yaml found under {root}; nothing there was checked", file=sys.stderr)
            return EXIT_ERROR
        manifests += found
    checked = 0
    problems: list[str] = []
    for manifest in manifests:
        try:
            count, found = check_manifest(manifest)
        except (yaml.YAMLError, ValueError, OSError) as exc:
            print(f"{manifest}: cannot be read as a manifest: {exc}", file=sys.stderr)
            return EXIT_ERROR
        checked += count
        problems += found
    for problem in problems:
        print(problem)
    print(f"checked {checked} uv@ step(s) across {len(manifests)} manifest(s); {len(problems)} disagreement(s)")
    return EXIT_DISAGREEMENT if problems else EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

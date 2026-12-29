#!/usr/bin/env python3
"""Walk a parsed `arcform.yaml` manifest's steps, including steps inside a block.

An entry of `steps:` in `arcform.yaml` may be a block holding a `steps:` list of its
own (`only_if:`, `for_each:`, or `retry:`). Every script that reads a manifest walks
it through `every_step` so an inner step is never passed over.
"""

from __future__ import annotations

from typing import Any


def is_block(step: dict[str, Any]) -> bool:
    """Whether a manifest step mapping declares a block (`steps:` present and not None)."""
    return "steps" in step and step["steps"] is not None


def every_step(manifest: dict[str, Any]) -> list[tuple[dict[str, Any], str | None]]:
    """Each step in `manifest` in run order, paired with the name of its enclosing block.

    A top-level step (including a block itself) carries `None`; each step inside a
    block carries that block's stripped name. Blocks appear immediately before the
    steps they hold, matching `arcform`'s run order.
    """
    steps = manifest.get("steps")
    if steps is None:
        return []
    if not isinstance(steps, list):
        raise ValueError("declares `steps:` that is not a list")
    out: list[tuple[dict[str, Any], str | None]] = []
    for index, step in enumerate(steps, start=1):
        if not isinstance(step, dict):
            raise ValueError(f"step {index} is not a mapping")
        out.append((step, None))
        inner = step.get("steps")
        if inner is not None:
            if not isinstance(inner, list):
                raise ValueError(
                    f"block {step.get('name', '<unnamed>')!r}: declares `steps:` that is not a list"
                )
            raw_name = step.get("name")
            block_name = (
                raw_name.strip()
                if isinstance(raw_name, str) and raw_name.strip()
                else "<unnamed>"
            )
            for inner_index, child in enumerate(inner, start=1):
                if not isinstance(child, dict):
                    raise ValueError(
                        f"block {block_name!r}: step {inner_index} is not a mapping"
                    )
                if child.get("steps") is not None:
                    raise ValueError(
                        f"block {block_name!r}: cannot hold another block "
                        f"({child.get('name', '<unnamed>')!r})"
                    )
                out.append((child, block_name))
    return out

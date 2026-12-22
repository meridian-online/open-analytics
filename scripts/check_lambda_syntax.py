#!/usr/bin/env python3
"""Refuse any shipped SQL that sets DuckDB's `lambda_syntax`.

DuckDB deprecated the single-arrow lambda (`x -> x + 1`) in favour of `lambda x: x + 1`.
The DuckDB `protocol-tests` runs a Protocol's models under refuses a bare arrow at bind
time, so a model in that job's matrix (each Protocol with a tests.yaml) that brings the
arrow back on its own goes red in CI. A Protocol outside the matrix, such as
`datasets/gleif/` or any of `examples/`, is never run there. That DuckDB does not
refuse `SET lambda_syntax='ENABLE_SINGLE_ARROW'`, the setting that turns the arrow back
on, and with that statement in place the arrow binds. A model that restores both passes
every pull-request job and breaks only at the engine bump that drops the setting, long
after the change that brought it back. This check closes that gap: it finds every
statement that sets, resets or pragmas `lambda_syntax` and fails on it, whatever value
it names, because a model has no reason to touch the setting once every lambda uses
the `lambda` keyword.

It reads every `*.sql` file under the roots, recursively, which covers each Protocol's
`models/` (including nested Protocols such as `datasets/hts/outline/`), the shared
`check:` SQL under `contracts/`, the shipped `examples/` and `analyses/`. A `build/` folder is
skipped: a local `arc run` copies Protocols into one, and those copies are not shipped.
Comments (nested block comments included) and string literals (`'...'`, `E'...'` and
dollar-quoted) are blanked before matching, so prose that explains the old setting is
not a finding. Line numbers are kept.

Every run prints how many SQL files it read, and a root that is missing or holds no
SQL file is refused, because a check over an emptied tree otherwise reads like a pass.

Usage: check_lambda_syntax.py [ROOT ...]  (default: the repository's datasets/,
contracts/, examples/ and analyses/)
Exit 0 when no file sets `lambda_syntax`, 1 when one does (each named by file and
line), 2 when a root is missing or holds no SQL file, or a file cannot be read.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_ROOTS = (REPO / "datasets", REPO / "contracts", REPO / "examples", REPO / "analyses")

EXIT_OK = 0
EXIT_FOUND = 1
EXIT_ERROR = 2

# `SET lambda_syntax = ...`, `SET GLOBAL|SESSION|LOCAL lambda_syntax ...`,
# `RESET lambda_syntax`, and the `PRAGMA lambda_syntax = ...` form DuckDB also accepts
# for a setting. The name may be double-quoted, as any identifier may.
STATEMENT = re.compile(
    r"\b(?:SET|RESET|PRAGMA)\s+(?:(?:GLOBAL|SESSION|LOCAL)\s+)?\"?lambda_syntax\"?\b",
    re.IGNORECASE,
)


DOLLAR_TAG = re.compile(r"\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$")


def blank_comments_and_strings(sql: str) -> str:
    """Return `sql` with every comment and string literal replaced by spaces.

    Covers `--` comments, `/* */` comments (nested, as DuckDB's parser allows),
    `'...'` strings with `''` escapes, `E'...'` strings with backslash escapes, and
    dollar-quoted strings (`$$...$$`, `$tag$...$tag$`). Newlines are kept so a match's
    line number is the source's. A double-quoted identifier is kept as written, since
    `"lambda_syntax"` names the setting.
    """
    out: list[str] = []
    i, n = 0, len(sql)

    def blank(segment: str) -> None:
        out.append("".join(c if c == "\n" else " " for c in segment))

    def ident_char(k: int) -> bool:
        return k >= 0 and (sql[k].isalnum() or sql[k] in "_$")

    while i < n:
        c = sql[i]
        if sql.startswith("--", i):
            end = sql.find("\n", i)
            end = n if end == -1 else end
            blank(sql[i:end])
            i = end
        elif sql.startswith("/*", i):
            depth, j = 1, i + 2
            while j < n and depth:
                if sql.startswith("/*", j):
                    depth, j = depth + 1, j + 2
                elif sql.startswith("*/", j):
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            blank(sql[i:j])
            i = j
        elif c in "Ee" and sql.startswith("'", i + 1) and not ident_char(i - 1):
            j = i + 2
            while j < n:
                if sql[j] == "\\":
                    j += 2
                    continue
                if sql[j] == "'":
                    if sql.startswith("''", j):
                        j += 2
                        continue
                    j += 1
                    break
                j += 1
            blank(sql[i:j])
            i = j
        elif c == "'":
            j = i + 1
            while j < n:
                if sql[j] == "'":
                    if sql.startswith("''", j):
                        j += 2
                        continue
                    j += 1
                    break
                j += 1
            blank(sql[i:j])
            i = j
        elif c == "$" and not ident_char(i - 1) and (tag := DOLLAR_TAG.match(sql, i)):
            close = sql.find(tag.group(0), tag.end())
            end = n if close == -1 else close + len(tag.group(0))
            blank(sql[i:end])
            i = end
        elif c == '"':
            end = sql.find('"', i + 1)
            end = n if end == -1 else end + 1
            out.append(sql[i:end])
            i = end
        else:
            out.append(c)
            i += 1
    return "".join(out)


def findings(path: Path, sql: str) -> list[str]:
    cleaned = blank_comments_and_strings(sql)
    lines = sql.splitlines()
    found = []
    for match in STATEMENT.finditer(cleaned):
        line = cleaned.count("\n", 0, match.start()) + 1
        found.append(f"{path}:{line}: {lines[line - 1].strip()}")
    return found


def main(argv: list[str]) -> int:
    roots = [Path(a) for a in argv] or list(DEFAULT_ROOTS)
    found: list[str] = []
    read = 0
    for root in roots:
        if not root.is_dir():
            print(f"error: {root} is not a directory", file=sys.stderr)
            return EXIT_ERROR
        files = sorted(
            p
            for p in root.rglob("*.sql")
            if p.is_file() and "build" not in p.relative_to(root).parts
        )
        if not files:
            print(f"error: {root} holds no .sql file", file=sys.stderr)
            return EXIT_ERROR
        for path in files:
            try:
                sql = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as err:
                print(f"error: cannot read {path}: {err}", file=sys.stderr)
                return EXIT_ERROR
            read += 1
            found.extend(findings(path, sql))

    print(f"read {read} SQL file(s) under {len(roots)} root(s)")
    if found:
        print(
            "these statements set DuckDB's lambda_syntax, which turns the deprecated "
            "single-arrow lambda back on; write each lambda as `lambda x: ...` and "
            "remove the statement:"
        )
        for line in found:
            print(f"  {line}")
        return EXIT_FOUND
    print("no SQL file sets lambda_syntax")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

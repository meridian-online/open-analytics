#!/usr/bin/env python3
"""Upload a dataset's Parquet and declare its size and hash in the same act.

`datasets/<slug>/datapackage.json` tells a consumer how many bytes to expect at
`resources[].path` and what SHA-256 they should hash to. Those two figures were
written by one act — describing a local build — and the object was moved by a
different one — uploading it. Nothing tied them together, so a republish moved
the served object out from under a descriptor that still described the previous
one. Both `bytes` and `hash` on `edgar` were stale that way.

This is the seam that would make them one act. `publish` runs the uploader, reads
the object back **from the URL the descriptor itself declares**, and writes
`bytes` and `hash` from that read. It cannot upload to one place and declare
another, because it never takes the URL from the caller.

The same act has a second half. `bytes` and `hash` are not the only things a
descriptor says about an object: the field list, the types and the constraints
were all derived from a built Parquet by the Protocol's `describe` step. A Run
that writes the Parquet and then stops before `describe` leaves a rebuilt
artefact on disk beside a descriptor measured against the bytes it replaced, and
nothing about the file says which. On 2026-08-12 that happened for real — a Run
rebuilt `edgar_gleif` to 206,993 rows, failed at the step between the export and
the describe, and left the descriptor still describing the published 207,099.

Before the uploader runs it reads the B4 Run records `arc run` leaves under the
Protocol's `build/.arcform/runs/`, and requires one Run to have produced BOTH the
bytes at `--file` and the descriptor being published, and to have finished.
`provenance` is that same check on its own, for a publish pipeline that does its
own uploading.

Neither of those two paths is where the caller says they are. The pipeline hands
`--file` a WORK COPY of the artefact — it stages the Protocol's terminal Parquet
in a scratch directory and uploads from there — so a Run's asset is matched by
CONTENT DIGEST, never by path. And it hands `--datasets-dir` a scratch copy of
the descriptor tree, deliberately, so a stamp written here cannot reach the file
checked into this repository. `descriptor_path.parent` is therefore a temp
directory with no Protocol in it, and the Run records have to be found through
`resolve_protocol_dir` instead. See that function for how a relocated descriptor
is tied back to the Protocol it came from, and for the case where there is no
Protocol to consult.

The Run's asset graph alone cannot answer this. It lists `datapackage.json` with
`produced_by: describe` and a content hash whether or not `describe` ran — in the
failed Run above the hash recorded there is the STALE descriptor's, because the
graph is a plan of what each step owns rather than a log of what happened. Only
`steps[].status` says what ran, and arcform stamps an unreached step `skipped`
with a null `skip_reason` (a step that was skipped because its output was already
current carries a reason). That distinction is the whole guard.

The Run that check finds is the evidence a stranger needs too. Someone holding
only an object URL cannot otherwise tell a deliberate publish from a write made by
hand: both serve the same bytes and pass the same descriptor check. `publish
--run-record PATH` writes that Run's record to PATH before the uploader runs, so
the pipeline can serve it beside the object, and `trace` is the reader's half:
given only the object's URL it finds the run that made it. The record written is
the one `arc run` wrote, with one field changed. `run.protocol.dir`, which arcform
fills with an absolute path on the machine that ran it, becomes the Protocol's
directory relative to the repository root, `datasets/<slug>`. Any other machine
path left in the record stops the publish; see `served_run_record`.

The publishing pipeline that moves these objects lives outside this repository
and calls `publish` for every dataset a descriptor here describes. Of the
checked-in descriptors, only `edgar`'s `bytes` and `hash` were written by
`restamp`; the rest were emitted when their descriptors were last regenerated.

  publish     upload a local file, then declare what the endpoint serves back;
              with --run-record, write the record of the Run it verified first
  provenance  refuse bytes and a descriptor that no one finished Run produced
  restamp     declare what the endpoint already serves, for an object published
              out of band before this seam existed
  verify      refuse when the descriptor and the endpoint disagree
  trace       name the Run that made a served object, from its URL alone

`bytes` and `hash` are measured from a single pass over one stream, so they
cannot describe different bytes from each other. A short read is a refusal
rather than a smaller number: `HTTPResponse.read()` returns what arrived and
closes when a body is truncated, so a declared size taken from an interrupted
download would look entirely plausible. Completeness is decided against the
announced `Content-Length`, so a response that announces none is refused too —
there is no length to check a truncation against.

The uploader is injected, never built in — this repository holds no credentials
and names no bucket. Pass a command carrying `{file}` and `{url}`:

    publish_dataset.py publish --dataset edgar --file build/edgar.parquet \
        --uploader 'my-object-put --local {file} --to {url}'

Exit codes are distinct on purpose, because a status alone cannot tell a refusal
apart from a crash:

  0  the descriptor declares what the endpoint serves; for `trace`, a Run's
     record names the bytes served
  1  a disagreement; for `trace`, the object cannot be traced to a Run, and the
     message says which link is missing
  2  the operation could not be completed — unreachable endpoint, failed
     uploader, malformed descriptor, a run record that cannot be written. Never
     a verdict about the data.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import http.client
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO, Iterable

EXIT_OK = 0
EXIT_DISAGREEMENT = 1
EXIT_ERROR = 2

CHUNK = 1 << 20
USER_AGENT = "meridian-open-analytics publish (+https://github.com/meridian-online/open-analytics)"

# A readback straight after an upload can reach an edge that has not caught up.
# That is a wait, not a disagreement, so the refusal is only reported once the
# endpoint has had these attempts to agree.
READBACK_ATTEMPTS = 3
READBACK_DELAY = 2.0

# Where `arc run` leaves its Run records, relative to a dataset's Protocol
# directory, and the contract versions this seam knows how to read. A record
# announcing any other version stops the publish rather than being guessed at.
RUNS_SUBPATH = ("build", ".arcform", "runs")
RUN_CONTRACT_VERSIONS = ("b4/1", "b5/1")

# arcform's own state directory, and the thing that says `arc run` runs this
# Protocol HERE. Deliberately the parent of RUNS_SUBPATH rather than the records
# themselves: keying the check on the records would let deleting them delete the
# check, and an empty runs directory has to reach the refusal below.
ARCFORM_STATE_SUBPATH = ("build", ".arcform")

# What makes a directory a Protocol directory rather than somewhere a descriptor
# happens to sit, and where this repository keeps its own: `datasets/<slug>/`,
# resolved from this file so it holds however the caller set --datasets-dir.
PROTOCOL_MARKER = "arcform.yaml"
REPO_ROOT = Path(__file__).resolve().parent.parent
REPO_DATASETS = REPO_ROOT / "datasets"

# What `trace` reads at an object's origin: the DuckLake catalogue whose
# snapshots' commit info names the tables written, the Run log (`run_log` or the
# older `run_record`), and the readable copies (`copies`: url, bytes, sha256).
CATALOG_PATH = "catalog/open.ducklake"
HEX64 = re.compile(r"[0-9a-f]{64}")


class PublishError(Exception):
    """The operation could not be completed. Never a verdict about the data."""


class Refusal(Exception):
    """The descriptor and the object disagree, and the descriptor was not written."""


@dataclass(frozen=True)
class Measurement:
    """A size and a digest taken from the same pass over the same bytes."""

    size: int
    digest: str  # "sha256:<hex>"

    def describe(self) -> str:
        return f"{self.size:,} bytes, {self.digest}"


def measure_stream(stream: BinaryIO) -> Measurement:
    digest = hashlib.sha256()
    size = 0
    while True:
        chunk = stream.read(CHUNK)
        if not chunk:
            break
        digest.update(chunk)
        size += len(chunk)
    return Measurement(size, "sha256:" + digest.hexdigest())


def measure_file(path: Path) -> Measurement:
    try:
        with path.open("rb") as handle:
            return measure_stream(handle)
    except OSError as exc:
        raise PublishError(f"cannot read {path}: {exc}") from exc


def measure_url(url: str, *, timeout: float = 600.0) -> Measurement:
    """Size and SHA-256 of what the endpoint serves, from one streamed GET.

    A body that stops short of its announced `Content-Length` raises rather than
    returning the short measurement — see the module docstring.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            announced = response.headers.get("Content-Length")
            measured = measure_stream(response)
    except http.client.HTTPException as exc:  # IncompleteRead and its siblings
        raise PublishError(f"{url} delivered an incomplete response: {exc!r}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise PublishError(f"GET {url} failed: {exc}") from exc

    if announced is None or not announced.strip().isdigit():
        raise PublishError(
            f"{url} announced no usable Content-Length ({announced!r}); a complete response "
            "cannot be told from a truncated one, so there is nothing safe to declare"
        )
    expected = int(announced.strip())
    if expected != measured.size:
        raise PublishError(
            f"{url} delivered an incomplete response: {measured.size:,} bytes "
            f"of an announced {expected:,}"
        )
    return measured


def load_descriptor(path: Path) -> dict[str, Any]:
    try:
        with path.open(encoding="utf-8") as handle:
            document = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise PublishError(f"{path}: cannot read descriptor: {exc}") from exc
    if not isinstance(document, dict):
        raise PublishError(f"{path}: descriptor is not a JSON object")
    return document


def save_descriptor(path: Path, document: dict[str, Any]) -> None:
    """Rewrite the descriptor in place, whole or not at all.

    2-space indent, unescaped non-ASCII and a trailing newline reproduce what the
    describe step emits, so a stamp shows as two changed lines rather than a
    reformat of the file.
    """
    body = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    handle = tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=str(path.parent), prefix=path.name + ".", suffix=".tmp", delete=False
    )
    try:
        with handle:
            handle.write(body)
        os.replace(handle.name, path)
    except OSError as exc:
        Path(handle.name).unlink(missing_ok=True)
        raise PublishError(f"{path}: cannot write descriptor: {exc}") from exc


def pick_resource(document: dict[str, Any], descriptor_path: Path, name: str | None) -> dict[str, Any]:
    resources = document.get("resources") or []
    if not resources:
        raise PublishError(f"{descriptor_path}: declares no resources")
    if name is None:
        if len(resources) > 1:
            names = ", ".join(sorted(str(r.get("name")) for r in resources))
            raise PublishError(f"{descriptor_path}: declares {len(resources)} resources ({names}); name one with --resource")
        return resources[0]
    for resource in resources:
        if resource.get("name") == name:
            return resource
    raise PublishError(f"{descriptor_path}: declares no resource named {name!r}")


def resource_url(resource: dict[str, Any], descriptor_path: Path) -> str:
    path = resource.get("path")
    if not path:
        raise PublishError(f"{descriptor_path}: resource {resource.get('name')!r} declares no path")
    if not str(path).lower().startswith(("http://", "https://")):
        raise PublishError(
            f"{descriptor_path}: resource {resource.get('name')!r} points at {path!r}, "
            "which is not an endpoint this seam can read back"
        )
    return str(path)


def declared_measurement(resource: dict[str, Any]) -> Measurement | None:
    size, digest = resource.get("bytes"), resource.get("hash")
    if size is None or digest is None:
        return None
    return Measurement(int(size), str(digest))


def stamp(resource: dict[str, Any], measured: Measurement) -> None:
    resource["bytes"] = measured.size
    resource["hash"] = measured.digest


def resolve_protocol_dir(slug: str, descriptor_path: Path, explicit: Path | None = None) -> Path | None:
    """The Protocol directory whose Runs govern this descriptor, or None.

    Three cases, in this order.

    `--protocol-dir` was given: use it, and fail loudly if it is not a Protocol.
    Nothing guesses when the caller has said.

    The descriptor sits in its own Protocol — `arcform.yaml` beside it. That is
    the checked-out tree, and the case `arc` and a human both see.

    The descriptor is a RELOCATED COPY of one of this repository's. The publishing
    pipeline copies `datasets/<slug>/datapackage.json` into a scratch tree before
    handing it over, so that a stamp written here cannot reach the checked-out
    file; the copy has no Protocol beside it and never will. A copy is tied back
    to its Protocol by being byte-identical to the descriptor committed at
    `datasets/<slug>/` — the same equality the pipeline itself checks afterwards,
    and the reason a stamp that changes nothing is a no-op. Bytes rather than
    slug, because a different tree may legitimately use the same slug for a
    different package; that is what the offline harness for the pipeline does,
    and its fabricated `edgar` is not this repository's `edgar`.

    None means no Protocol governs these bytes. `publish` then has no Run to
    require; `provenance` treats it as a question it cannot answer.
    """
    if explicit is not None:
        if not (explicit / PROTOCOL_MARKER).is_file():
            raise PublishError(f"--protocol-dir {explicit} holds no {PROTOCOL_MARKER}")
        return explicit

    here = descriptor_path.parent
    if (here / PROTOCOL_MARKER).is_file():
        return here

    committed = REPO_DATASETS / slug / descriptor_path.name
    if not committed.is_file() or not (REPO_DATASETS / slug / PROTOCOL_MARKER).is_file():
        return None
    try:
        if committed.read_bytes() != descriptor_path.read_bytes():
            return None
    except OSError as exc:
        raise PublishError(f"cannot read {committed}: {exc}") from exc
    return REPO_DATASETS / slug


def descriptor_for(datasets_dir: Path, slug: str) -> Path:
    path = datasets_dir / slug / "datapackage.json"
    if not path.is_file():
        raise PublishError(f"no descriptor at {path}")
    return path


# ------------------------------------------------------- which Run made these


@dataclass(frozen=True)
class Run:
    """One `arc run` record: what it produced, and which of its steps got there."""

    path: Path
    run_id: str
    outcome: str
    started_at: str
    assets: tuple[dict[str, Any], ...]
    steps: dict[str, dict[str, Any]]
    # The whole record as parsed, so the copy `publish --run-record` writes is the
    # one this Run was judged on rather than a second read of a file that may
    # have changed since.
    document: dict[str, Any] = field(default_factory=dict, compare=False, repr=False)

    def file_asset(self, protocol_dir: Path, target: Path) -> dict[str, Any] | None:
        """The recorded file asset whose path is `target`, or None.

        Asset paths are relative to the Protocol directory, and some are globs
        that resolve to nothing on disk; both are handled by comparing resolved
        paths rather than strings.

        Used for the DESCRIPTOR, whose place in the Protocol is fixed. The
        artefact is matched by `produced_asset` instead — see there.
        """
        for asset in self.assets:
            if asset.get("kind") != "file" or not asset.get("path"):
                continue
            if (protocol_dir / str(asset["path"])).resolve() == target:
                return asset
        return None

    def produced_asset(self, digest: str) -> dict[str, Any] | None:
        """The recorded file asset this Run PRODUCED holding exactly these bytes.

        By content, not by path: the publishing pipeline stages the Protocol's
        terminal Parquet into a scratch working directory and uploads the copy,
        so the path it passes is one no Run has ever seen. Matching on it refused
        byte-identical bytes with "built or replaced outside a Run", which was not
        true of them. A digest is also the stronger claim — a path says where a
        file was, the digest says what it holds.

        `produced_by` must name a step this Run got to. Without that, an asset a
        Run only READ would license a publish (a glob input carries `produced_by:
        null`, and an unreached step's outputs are still listed by the graph),
        and the whole point is that some step wrote these bytes.
        """
        for asset in self.assets:
            if asset.get("kind") != "file" or recorded_digest(asset) != digest:
                continue
            producer = asset.get("produced_by")
            if producer and step_reached(self.steps.get(str(producer))):
                return asset
        return None

    def failed_steps(self) -> list[str]:
        return sorted(
            name for name, step in self.steps.items() if (step.get("status") or {}).get("state") == "failed"
        )


def recorded_digest(asset: dict[str, Any]) -> str:
    """The asset's content hash in this module's `sha256:<hex>` form."""
    raw = str(asset.get("content_hash") or "")
    if not raw or raw.startswith("sha256:"):
        return raw
    return "sha256:" + raw


def step_reached(step: dict[str, Any] | None) -> bool:
    """Whether arcform recorded this step as having got there.

    `success` ran. `skipped` WITH a `skip_reason` also got there — arcform skips a
    step whose output is already current (`hash_clean`, the precondition kinds) and
    says which. `skipped` with no reason is the placeholder arcform stamps on a step
    the Run never reached, and it is the state this whole check exists to catch: the
    asset graph still names that step as the producer of a file it did not write.
    """
    if step is None:
        return False
    status = step.get("status") or {}
    state = status.get("state")
    if state == "success":
        return True
    return state == "skipped" and status.get("skip_reason") is not None


def step_phrase(step: dict[str, Any] | None) -> str:
    if step is None:
        return "not recorded at all"
    status = step.get("status") or {}
    state = str(status.get("state"))
    reason = status.get("skip_reason")
    if state == "skipped" and reason is None:
        return "skipped with no reason, which is how a Run records a step it never reached"
    if state == "skipped":
        return f"skipped ({reason})"
    return state


def load_runs(runs_dir: Path) -> list[Run]:
    """Every Run record under `runs_dir`, newest first.

    An unreadable or unknown-shaped record is an error, never an absence: a
    publish must not proceed because the thing that would have refused it could
    not be parsed.
    """
    if not runs_dir.is_dir():
        return []
    runs: list[Run] = []
    for path in sorted(runs_dir.glob("*.json")):
        try:
            with path.open(encoding="utf-8") as handle:
                document = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise PublishError(f"{path}: cannot read the Run record: {exc}") from exc
        runs.append(parse_run_record(document, str(path), path=path, default_id=path.stem))
    runs.sort(key=lambda run: (run.started_at, run.path.name), reverse=True)
    return runs


def parse_run_record(document: Any, where: str, *, path: Path, default_id: str = "") -> Run:
    """One b4/1 or b5/1 record as a Run, or a PublishError naming what is wrong with it.

    Shared by the Runs on disk that `publish` judges and the served copy `trace`
    fetches, so a record is read the same way at both ends.
    """
    if not isinstance(document, dict):
        raise PublishError(f"{where}: Run record is not a JSON object")
    version = document.get("contract_version")
    if version not in RUN_CONTRACT_VERSIONS:
        supported = ", ".join(repr(v) for v in RUN_CONTRACT_VERSIONS)
        raise PublishError(
            f"{where}: Run record declares contract version {version!r}; this seam reads "
            f"{supported} and will not guess at another"
        )
    run = document.get("run")
    if not isinstance(run, dict):
        raise PublishError(f"{where}: Run record declares no run block")
    steps = document.get("steps")
    assets = document.get("assets")
    if not isinstance(steps, list) or not isinstance(assets, list):
        raise PublishError(f"{where}: Run record declares no steps/assets")
    return Run(
        path=path,
        run_id=str(run.get("run_id") or default_id),
        outcome=str(run.get("outcome")),
        started_at=str(run.get("started_at") or ""),
        assets=tuple(asset for asset in assets if isinstance(asset, dict)),
        steps={str(step.get("name")): step for step in steps if isinstance(step, dict)},
        document=document,
    )


def unpublishable_reason(run: Run, protocol_dir: Path, descriptor_path: Path, declared: Measurement) -> str | None:
    """Why this Run does not license publishing that descriptor, or None if it does.

    Ordered specific-to-general on purpose: a Run that stopped before `describe`
    also has a non-success outcome, and naming the step is what tells an operator
    what went wrong.
    """
    name = descriptor_path.name
    # Looked up at its place IN THE PROTOCOL, not at `descriptor_path`, which may be
    # a relocated copy in a directory no Run has ever written to.
    asset = run.file_asset(protocol_dir, (protocol_dir / name).resolve())
    if asset is None:
        return f"records no {name}, so nothing in it ties those bytes to a descriptor"

    producer = asset.get("produced_by")
    step = run.steps.get(str(producer)) if producer else None
    if not step_reached(step):
        return (
            f"never got to {str(producer)!r}, the step that writes {name} — it is {step_phrase(step)}. "
            f"The {name} on disk was written by an earlier Run, against other bytes"
        )

    recorded = recorded_digest(asset)
    if recorded != declared.digest:
        return (
            f"wrote a {name} of {recorded or 'no recorded hash'}, but the file on disk is "
            f"{declared.describe()} — it was edited or regenerated after the Run"
        )

    if run.outcome != "success":
        failed = ", ".join(run.failed_steps())
        return (
            f"finished {run.outcome!r}, not 'success'"
            + (f" — {failed} failed" if failed else "")
            + "; a Run that did not finish has not asserted what the Protocol asserts"
        )
    return None


def require_run_provenance(
    protocol_dir: Path, descriptor_path: Path, artefact: Path, measured: Measurement
) -> Run:
    """The finished Run that produced both `artefact` and the descriptor, or a Refusal."""
    runs_dir = protocol_dir.joinpath(*RUNS_SUBPATH)
    runs = load_runs(runs_dir)
    if not runs:
        raise Refusal(
            f"no Run record under {runs_dir}, so nothing says which Run produced {artefact}; "
            f"a descriptor is only true of the bytes the same Run described"
        )

    claimants = [run for run in runs if run.produced_asset(measured.digest) is not None]
    if not claimants:
        raise Refusal(
            f"no Run under {runs_dir} produced the bytes at {artefact} ({measured.describe()}); "
            f"{len(runs)} record(s) there produced other bytes. Those bytes were built or replaced "
            f"outside a Run"
        )

    declared = measure_file(descriptor_path)
    reasons: list[str] = []
    for run in claimants:
        reason = unpublishable_reason(run, protocol_dir, descriptor_path, declared)
        if reason is None:
            return run
        reasons.append(f"Run {run.run_id} {reason}")
    raise Refusal(
        f"{descriptor_path} was not regenerated by the Run that produced {artefact}:\n    "
        + "\n    ".join(reasons)
    )


# ------------------------------------------------- the record served beside it

WINDOWS_ABSOLUTE = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\)")


def protocol_dir_in_repository(protocol_dir: Path, datasets_dir: Path) -> str:
    """The Protocol's directory relative to the repository root it sits in.

    `datasets/<slug>` for this repository's own Protocols, which is where the
    pipeline's relocated descriptors resolve to. A Protocol inside the descriptor
    tree the caller passed is named relative to that tree's parent, the same
    shape. One in neither has no name that is not a machine path, so its record
    is not written.
    """
    target = protocol_dir.resolve()
    for root in (REPO_ROOT, datasets_dir.resolve().parent):
        try:
            return target.relative_to(root).as_posix()
        except ValueError:
            continue
    raise PublishError(
        f"{protocol_dir} is inside neither {REPO_ROOT} nor {datasets_dir.resolve().parent}, so its Run "
        f"record has no repository-relative directory to name; nothing was uploaded"
    )


def looks_absolute(value: str) -> bool:
    """A whole value that is one rooted filesystem path, POSIX or Windows."""
    if not value or any(ch.isspace() for ch in value):
        return False
    return value.startswith("/") or bool(WINDOWS_ABSOLUTE.match(value))


def machine_paths(value: Any, roots: tuple[str, ...], pointer: str = "") -> list[str]:
    """A JSON pointer to every key or string in `value` that names a place on this machine.

    Two tests: the whole string is an absolute path, or it CONTAINS one of
    `roots` — which catches a path embedded in a longer value, such as a command
    line, that the first test cannot see.
    """

    def leaks(text: str) -> bool:
        return looks_absolute(text) or any(root in text for root in roots)

    if isinstance(value, dict):
        found: list[str] = []
        for key, item in value.items():
            here = f"{pointer}/{key}"
            if leaks(str(key)):
                found.append(here)
            found.extend(machine_paths(item, roots, here))
        return found
    if isinstance(value, list):
        return [hit for index, item in enumerate(value) for hit in machine_paths(item, roots, f"{pointer}/{index}")]
    if isinstance(value, str) and leaks(value):
        return [pointer or "/"]
    return []


def served_run_record(run: Run, protocol_dir: Path, datasets_dir: Path) -> dict[str, Any]:
    """The Run's record as a stranger may read it, or a PublishError.

    One field changes: `run.protocol.dir`, which arcform fills with the absolute
    path of the Protocol on the machine that ran it, becomes the Protocol's
    directory relative to the repository root. Nothing else is reshaped, because
    the served copy is the evidence this publish was judged on.

    A machine path anywhere else stops the publish rather than being rewritten:
    a field this seam does not know is not one it can safely edit, and serving
    it is the leak. The four Protocols' records read on 2026-10-10 carry one in
    `run.protocol.dir` and nowhere else, so this check is for the day a second
    field starts to.
    """
    block = run.document.get("run")
    if not isinstance(block, dict) or not block.get("run_id"):
        raise PublishError(f"{run.path}: the Run record names no run_id, so a served copy could not name its Run")
    if not isinstance(block.get("protocol"), dict):
        raise PublishError(
            f"{run.path}: the Run record names no Protocol, so a served copy could not say what made the bytes"
        )

    record = copy.deepcopy(run.document)
    protocol = record["run"]["protocol"]
    original = protocol.get("dir")
    protocol["dir"] = protocol_dir_in_repository(protocol_dir, datasets_dir)

    candidates = {str(REPO_ROOT), str(protocol_dir.resolve()), os.path.expanduser("~")}
    if isinstance(original, str) and looks_absolute(original):
        candidates.add(original)
    # A root of fewer than three parts — `/`, `/tmp` — is in too many strings to mean anything.
    roots = tuple(sorted(root for root in candidates if len(Path(root).parts) >= 3))
    leaked = machine_paths(record, roots)
    if leaked:
        raise PublishError(
            f"{run.path}: the Run record still names a path on this machine at {', '.join(leaked)} once "
            f"run.protocol.dir is made relative; it was not written and nothing was uploaded"
        )
    return record


def write_run_record(path: Path, record: dict[str, Any]) -> None:
    """Write the served record at `path`, whole or not at all."""
    body = json.dumps(record, indent=2, ensure_ascii=False) + "\n"
    try:
        handle = tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=str(path.parent), prefix=path.name + ".", suffix=".tmp", delete=False
        )
    except OSError as exc:
        raise PublishError(f"cannot write the Run record at {path}: {exc}; nothing was uploaded") from exc
    try:
        with handle:
            handle.write(body)
        os.replace(handle.name, path)
    except OSError as exc:
        Path(handle.name).unlink(missing_ok=True)
        raise PublishError(f"cannot write the Run record at {path}: {exc}; nothing was uploaded") from exc


def run_uploader(command: str, file: Path, url: str) -> None:
    try:
        tokens = shlex.split(command)
    except ValueError as exc:
        raise PublishError(f"--uploader is not a parsable command line ({exc}): {command!r}") from exc
    if not tokens:
        raise PublishError("--uploader is empty")
    if not any("{file}" in token for token in tokens) or not any("{url}" in token for token in tokens):
        raise PublishError("--uploader must carry both {file} and {url}")
    argv = [token.replace("{file}", str(file)).replace("{url}", url) for token in tokens]

    print(f"publish: uploading {file} -> {url}")
    result = subprocess.run(argv, capture_output=True, text=True, check=False)
    if result.stdout.strip():
        print(result.stdout.rstrip())
    if result.returncode != 0:
        sys.stderr.write(result.stderr)
        raise PublishError(f"uploader exited {result.returncode}; the descriptor is unchanged")


def readback(url: str, *, expect: Measurement | None, attempts: int, delay: float) -> Measurement:
    """Measure the endpoint, allowing it to catch up with a just-completed upload."""
    last: Measurement | None = None
    for attempt in range(1, max(1, attempts) + 1):
        last = measure_url(url)
        if expect is None or last == expect:
            return last
        if attempt < attempts:
            print(f"publish: endpoint serves {last.describe()}, waiting for {expect.describe()}")
            time.sleep(delay)
    assert last is not None
    return last


# --------------------------------------------------------------------- commands


def command_publish(args: argparse.Namespace) -> int:
    descriptor_path = descriptor_for(args.datasets_dir, args.dataset)
    document = load_descriptor(descriptor_path)
    resource = pick_resource(document, descriptor_path, args.resource)
    url = resource_url(resource, descriptor_path)

    local_file = Path(args.file)
    if not local_file.is_file():
        raise PublishError(f"nothing to publish at {local_file}")
    local = measure_file(local_file)
    if local.size == 0:
        raise PublishError(f"{local_file} is empty; refusing to publish it")
    print(f"publish: {local_file} is {local.describe()}")

    run: Run | None = None
    protocol_dir = resolve_protocol_dir(args.dataset, descriptor_path, args.protocol_dir)
    if protocol_dir is None:
        # No Protocol governs this descriptor, so there is no Run to require and
        # nothing is being waved through: the failure this guard exists for is a
        # Run that stopped before `describe`, which needs a Run to have happened.
        print(f"publish: no Protocol for {args.dataset}; no Run record governs these bytes")
    elif not protocol_dir.joinpath(*ARCFORM_STATE_SUBPATH).is_dir():
        # A Protocol `arc run` has never run here, so no Run can be required of it.
        # The datasets whose Parquet the publishing pipeline builds itself, rather
        # than reading a Protocol's terminal output, are in this case. An EMPTY runs
        # directory is NOT — that reaches the refusal below.
        print(f"publish: {protocol_dir} has no arcform state; no Run governs these bytes")
    else:
        run = require_run_provenance(protocol_dir, descriptor_path, local_file, local)
        print(f"publish: Run {run.run_id} produced both {local_file} and {descriptor_path}")

    # The record is written BEFORE the upload, so a record that cannot be written
    # stops the publish with the endpoint untouched, and it is removed again if
    # anything after it fails: a record on disk means this whole act completed.
    record_path: Path | None = args.run_record
    if record_path is not None:
        if run is None or protocol_dir is None:
            raise PublishError(
                f"--run-record asks for the record of the Run that produced {local_file}, and no Run "
                f"governs these bytes; nothing was uploaded"
            )
        write_run_record(record_path, served_run_record(run, protocol_dir, args.datasets_dir))
        print(f"publish: wrote Run {run.run_id}'s record to {record_path}")

    try:
        run_uploader(args.uploader, local_file, url)

        served = readback(url, expect=local, attempts=args.readback_attempts, delay=args.readback_delay)
        if served != local:
            raise Refusal(
                f"{url} serves {served.describe()} after uploading {local.describe()}; "
                "the descriptor is unchanged"
            )

        stamp(resource, served)
        save_descriptor(descriptor_path, document)
    except BaseException:
        if record_path is not None:
            record_path.unlink(missing_ok=True)
        raise
    print(f"publish: {descriptor_path} declares {served.describe()}")
    return EXIT_OK


def command_provenance(args: argparse.Namespace) -> int:
    descriptor_path = descriptor_for(args.datasets_dir, args.dataset)
    local_file = Path(args.file)
    if not local_file.is_file():
        raise PublishError(f"nothing to check at {local_file}")
    measured = measure_file(local_file)
    # Asked for on its own, this is a question rather than a precondition, so an
    # unanswerable one is an error and never a pass. `publish` proceeds where no
    # Protocol governs the descriptor; here the caller asked which Run produced
    # these bytes, and "there is no Protocol to ask" is not an answer.
    protocol_dir = resolve_protocol_dir(args.dataset, descriptor_path, args.protocol_dir)
    if protocol_dir is None:
        raise PublishError(
            f"no Protocol governs {descriptor_path}: no {PROTOCOL_MARKER} beside it, and it is not a "
            f"copy of {REPO_DATASETS / args.dataset / descriptor_path.name}. Pass --protocol-dir"
        )
    run = require_run_provenance(protocol_dir, descriptor_path, local_file, measured)
    print(
        f"provenance: Run {run.run_id} produced {local_file} ({measured.describe()}) "
        f"and {descriptor_path}, and finished {run.outcome}"
    )
    return EXIT_OK


def command_restamp(args: argparse.Namespace) -> int:
    descriptor_path = descriptor_for(args.datasets_dir, args.dataset)
    document = load_descriptor(descriptor_path)
    resource = pick_resource(document, descriptor_path, args.resource)
    url = resource_url(resource, descriptor_path)

    before = declared_measurement(resource)
    served = measure_url(url)
    stamp(resource, served)
    save_descriptor(descriptor_path, document)

    if before == served:
        print(f"restamp: {descriptor_path} already declared {served.describe()}")
    else:
        print(
            f"restamp: {descriptor_path} declared {before.describe() if before else 'nothing'}; "
            f"{url} serves {served.describe()}"
        )
    return EXIT_OK


def command_verify(args: argparse.Namespace) -> int:
    slugs = args.dataset or sorted(p.parent.name for p in args.datasets_dir.glob("*/datapackage.json"))
    if not slugs:
        raise PublishError(f"no */datapackage.json under {args.datasets_dir}")

    disagreements: list[str] = []
    for slug in slugs:
        descriptor_path = descriptor_for(args.datasets_dir, slug)
        document = load_descriptor(descriptor_path)
        for resource in document.get("resources") or []:
            name = resource.get("name") or slug
            url = resource_url(resource, descriptor_path)
            declared = declared_measurement(resource)
            if declared is None:
                disagreements.append(f"{slug} :: {name}\n    declares no bytes/hash for {url}")
                continue
            served = measure_url(url)
            if served == declared:
                print(f"verify: {slug} :: {name} — {served.describe()}")
                continue
            detail = [f"{slug} :: {name}"]
            if served.size != declared.size:
                detail.append(f"    bytes: descriptor declares {declared.size:,}; the endpoint serves {served.size:,}")
            if served.digest != declared.digest:
                detail.append(f"    hash: descriptor declares {declared.digest}; the endpoint serves {served.digest}")
            disagreements.append("\n".join(detail))

    if disagreements:
        print(f"\nverify: {len(disagreements)} disagreement(s) between descriptor and endpoint\n")
        for line in disagreements:
            print(line)
        print(f"\nverify: FAILED — {len(disagreements)} of {len(slugs)} dataset(s) describe an object that moved")
        return EXIT_DISAGREEMENT
    print(f"verify: {len(slugs)} dataset(s) declare what the endpoint serves ({', '.join(slugs)})")
    return EXIT_OK


# ------------------------------------------------- which Run made a served object


def fetch(url: str, *, timeout: float = 60.0) -> bytes:
    """The whole body at `url`. For the small files `trace` reads, never an object."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except http.client.HTTPException as exc:
        raise PublishError(f"{url} delivered an incomplete response: {exc!r}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise PublishError(f"GET {url} failed: {exc}") from exc


def object_origin(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise PublishError(f"{url!r} is not an http(s) URL, and trace reads a served object")
    return f"{parts.scheme}://{parts.netloc}"


@dataclass(frozen=True)
class CatalogueSnapshot:
    """One DuckLake snapshot's publish metadata, read from `ducklake_snapshots`."""

    snapshot_id: int
    published: str
    tables: tuple[str, ...]
    log: str | None
    copies: tuple[tuple[str, int, str], ...]


def _is_sha256(value: object) -> bool:
    return isinstance(value, str) and bool(HEX64.fullmatch(value))


def _iso_second(micros: int) -> str:
    return datetime.fromtimestamp(micros // 1_000_000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_commit_info(extra: str | None) -> tuple[tuple[str, ...], str | None, tuple[tuple[str, int, str], ...]]:
    try:
        info = json.loads(extra or "")
    except ValueError:
        return (), None, ()
    if not isinstance(info, dict):
        return (), None, ()
    tables: list[str] = []
    for item in info.get("tables") or []:
        name = item.get("table") if isinstance(item, dict) else None
        if isinstance(name, str):
            tables.append(name if "." in name else f"main.{name}")
    log = info.get("run_log") or info.get("run_record")
    copies: list[tuple[str, int, str]] = []
    for copy_item in info.get("copies") or []:
        if not isinstance(copy_item, dict):
            continue
        copy_url = copy_item.get("url")
        size = copy_item.get("bytes")
        sha = copy_item.get("sha256")
        if isinstance(copy_url, str) and isinstance(size, int) and not isinstance(size, bool) and size >= 0 and _is_sha256(sha):
            copies.append((copy_url, size, sha))
    return tuple(tables), log if isinstance(log, str) and log.strip() else None, tuple(copies)


def read_catalogue(catalog_url: str) -> tuple[dict[str, set[str]], list[CatalogueSnapshot]]:
    """Every snapshot (newest first) and each stored descriptor's resource URL, from `catalog_url`."""
    try:
        import duckdb
    except ImportError as exc:
        raise PublishError(
            "trace requires the `duckdb` Python package (with ducklake and httpfs extensions) "
            "to read the lake catalogue"
        ) from exc

    con = duckdb.connect()
    try:
        con.execute("INSTALL ducklake; INSTALL httpfs; LOAD ducklake; LOAD httpfs")
        quoted = "'" + f"ducklake:{catalog_url}".replace("'", "''") + "'"
        con.execute(f"ATTACH {quoted} AS lake (READ_ONLY)")
        rows = con.execute(
            "SELECT snapshot_id, epoch_us(snapshot_time), commit_extra_info "
            "FROM ducklake_snapshots('lake') ORDER BY snapshot_id DESC"
        ).fetchall()
        url_to_tables: dict[str, set[str]] = {}
        try:
            desc_rows = con.execute(
                "SELECT table_name, descriptor::VARCHAR FROM lake.meta.descriptors ORDER BY 1"
            ).fetchall()
        except duckdb.Error:
            desc_rows = []
    except duckdb.Error as exc:
        raise PublishError(f"cannot read catalogue {catalog_url}: {exc}") from exc
    finally:
        con.close()

    for table_name, text in desc_rows:
        try:
            doc = json.loads(text)
        except ValueError:
            continue
        resources = doc.get("resources") if isinstance(doc, dict) else None
        if isinstance(resources, list):
            for res in resources:
                if isinstance(res, dict) and isinstance(res.get("path"), str):
                    url_to_tables.setdefault(res["path"], set()).add(str(table_name))

    snapshots: list[CatalogueSnapshot] = []
    for snapshot_id, micros, extra in rows:
        tables, log, copies = _parse_commit_info(extra)
        if not tables and log is None and not copies:
            continue
        snapshots.append(CatalogueSnapshot(int(snapshot_id), _iso_second(int(micros)), tables, log, copies))
    return url_to_tables, snapshots


def upload_matches_sha256(document: Any, served_hex: str) -> bool:
    """Whether any publish step in `document` reported uploading bytes matching `served_hex`."""
    steps = document.get("steps") if isinstance(document, dict) else None
    for step in steps if isinstance(steps, list) else []:
        report = step.get("report") if isinstance(step, dict) else None
        uploaded = report.get("uploaded") if isinstance(report, dict) else None
        if not isinstance(uploaded, list):
            continue
        for item in uploaded:
            if not isinstance(item, dict):
                continue
            raw = str(item.get("sha256") or "").strip().lower().removeprefix("sha256:")
            if raw == served_hex:
                return True
    return False


def verify_run_record(record_url: str, body: bytes, url: str, served: Measurement) -> tuple[Run, dict[str, Any]]:
    """Parse `body` as a Run record and confirm a reached step produced `served.digest`."""
    try:
        run = parse_run_record(json.loads(body), record_url, path=Path(urllib.parse.urlsplit(record_url).path))
    except (PublishError, ValueError) as exc:  # JSONDecodeError and UnicodeDecodeError are both ValueErrors
        raise Refusal(f"the run record at {record_url} cannot be read as a Run record: {exc}") from exc
    if not run.run_id:
        raise Refusal(f"the run record at {record_url} cannot be read as a Run record: it names no run_id")

    asset = run.produced_asset(served.digest)
    if asset is None:
        produced = [
            item
            for item in run.assets
            if item.get("kind") == "file" and item.get("produced_by") and step_reached(run.steps.get(str(item["produced_by"])))
        ]
        suffix = Path(urllib.parse.urlsplit(url).path).suffix
        alike = [item for item in produced if suffix and str(item.get("path") or "").endswith(suffix)] or produced
        listed = "; ".join(f"{item.get('path')} {recorded_digest(item) or 'with no recorded hash'}" for item in alike)
        raise Refusal(
            f"the run record's content hash for the artefact differs from the bytes served: {url} hashes to "
            f"{served.digest}, and Run {run.run_id}'s record at {record_url} names {listed or 'no file it produced'}"
        )
    return run, asset


def print_trace_match(
    catalog_url: str,
    snap: CatalogueSnapshot,
    run: Run,
    record_url: str,
    asset: dict[str, Any],
) -> None:
    block = run.document.get("run") or {}
    protocol, engine = block.get("protocol"), block.get("engine")
    protocol = protocol if isinstance(protocol, dict) else {}
    engine = engine if isinstance(engine, dict) else {}
    tables_label = ", ".join(snap.tables) or "unnamed table"
    print(f"trace: {catalog_url} snapshot {snap.snapshot_id} ({snap.published}) lists these bytes for {tables_label}")
    print(f"trace: Run {run.run_id} made them; its record is {record_url}")
    print(f"  protocol         {protocol.get('name') or 'not recorded'} ({protocol.get('dir') or 'no directory recorded'})")
    print(f"  manifest_sha256  {protocol.get('manifest_sha256') or 'not recorded'}")
    print(f"  engine           {', '.join(f'{name} {version}' for name, version in engine.items()) or 'not recorded'}")
    print(f"  started_at       {block.get('started_at') or 'not recorded'}")
    print(f"  finished_at      {block.get('finished_at') or 'not recorded'}")
    print(f"  outcome          {block.get('outcome') or 'not recorded'}")
    print(f"trace: the record's {asset.get('path')} is {recorded_digest(asset)}, the sha256 of the bytes served")


def command_trace(args: argparse.Namespace) -> int:
    url = str(args.url)
    catalog_url = str(args.catalog) if args.catalog else f"{object_origin(url)}/{CATALOG_PATH}"
    served = measure_url(url)
    print(f"trace: {url} serves {served.describe()}")

    served_hex = served.digest.removeprefix("sha256:")
    url_to_tables, snapshots = read_catalogue(catalog_url)
    url_tables = url_to_tables.get(url, set())

    # Check snapshots whose commit info explicitly names these bytes first, then snapshots
    # naming the table that owns `url`, then every remaining snapshot newest first.
    ordered = sorted(
        snapshots,
        key=lambda s: (
            0 if any(sha == served_hex for _, _, sha in s.copies)
            else 1 if (url_tables and set(s.tables) & url_tables)
            else 2,
            -s.snapshot_id,
        ),
    )

    fetched: dict[str, tuple[bytes | None, PublishError | None]] = {}

    def get_record(record_url: str) -> tuple[bytes | None, PublishError | None]:
        if record_url not in fetched:
            try:
                fetched[record_url] = (fetch(record_url), None)
            except PublishError as exc:
                fetched[record_url] = (None, exc)
        return fetched[record_url]

    refusals: list[str] = []
    for snap in ordered:
        copy_matched = any(sha == served_hex for _, _, sha in snap.copies)
        table_matched = bool(url_tables and set(snap.tables) & url_tables)

        if copy_matched:
            if snap.log is None:
                refusals.append(
                    f"catalogue snapshot {snap.snapshot_id} names no run record, so nothing served says "
                    "which Run made these bytes"
                )
                continue
            record_url = urllib.parse.urljoin(catalog_url, snap.log)
            body, err = get_record(record_url)
            if err is not None or body is None:
                refusals.append(f"the run record catalogue snapshot {snap.snapshot_id} names cannot be fetched: {err}")
                continue
            try:
                run, asset = verify_run_record(record_url, body, url, served)
            except Refusal as exc:
                refusals.append(str(exc))
                continue
            print_trace_match(catalog_url, snap, run, record_url, asset)
            return EXIT_OK

        if snap.log is None:
            if table_matched and not snap.copies:
                refusals.append(
                    f"catalogue snapshot {snap.snapshot_id} names no run record, so nothing served says "
                    "which Run made these bytes"
                )
            continue

        record_url = urllib.parse.urljoin(catalog_url, snap.log)
        body, err = get_record(record_url)
        if err is not None or body is None:
            if table_matched and not snap.copies:
                refusals.append(f"the run record catalogue snapshot {snap.snapshot_id} names cannot be fetched: {err}")
            continue
        try:
            doc = json.loads(body)
        except ValueError as exc:
            if table_matched and not snap.copies:
                refusals.append(f"the run record at {record_url} cannot be read as a Run record: {exc}")
            continue
        if not upload_matches_sha256(doc, served_hex):
            continue
        try:
            run, asset = verify_run_record(record_url, body, url, served)
        except Refusal as exc:
            refusals.append(str(exc))
            continue
        print_trace_match(catalog_url, snap, run, record_url, asset)
        return EXIT_OK

    if refusals:
        raise Refusal("\n    ".join(refusals))
    raise Refusal(
        f"no catalogue snapshot matches the bytes served: {url} hashes to {served.digest}, and "
        f"{catalog_url} lists no snapshot that published these bytes. These bytes were not published "
        f"through the catalogue, or were replaced after the last publish"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--datasets-dir", default=Path("datasets"), type=Path)
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_common(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--resource", metavar="NAME", help="name the resource when the package declares several")

    def add_protocol(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--protocol-dir",
            type=Path,
            metavar="DIR",
            help="the Protocol whose Runs govern this descriptor; inferred when not given",
        )

    publish = subparsers.add_parser("publish", help="upload a file, then declare what the endpoint serves back")
    publish.add_argument("--dataset", required=True, metavar="SLUG")
    publish.add_argument("--file", required=True, metavar="PATH", help="the built artefact to upload")
    publish.add_argument(
        "--uploader",
        default=os.environ.get("DATASET_UPLOAD_CMD"),
        metavar="CMD",
        help="command carrying {file} and {url}; defaults to $DATASET_UPLOAD_CMD",
    )
    publish.add_argument(
        "--run-record",
        type=Path,
        metavar="PATH",
        help="before uploading, write the record of the Run these bytes were verified against to PATH, "
        "with run.protocol.dir made relative to the repository root",
    )
    publish.add_argument("--readback-attempts", type=int, default=READBACK_ATTEMPTS)
    publish.add_argument("--readback-delay", type=float, default=READBACK_DELAY)
    add_common(publish)
    add_protocol(publish)
    publish.set_defaults(handler=command_publish)

    provenance = subparsers.add_parser(
        "provenance", help="refuse bytes and a descriptor that no one finished Run produced"
    )
    provenance.add_argument("--dataset", required=True, metavar="SLUG")
    provenance.add_argument("--file", required=True, metavar="PATH", help="the built artefact about to be published")
    add_protocol(provenance)
    provenance.set_defaults(handler=command_provenance, resource=None)

    restamp = subparsers.add_parser(
        "restamp", help="declare what the endpoint already serves, for an object published before this seam"
    )
    restamp.add_argument("--dataset", required=True, metavar="SLUG")
    add_common(restamp)
    restamp.set_defaults(handler=command_restamp)

    verify = subparsers.add_parser("verify", help="refuse when a descriptor and its endpoint disagree")
    verify.add_argument("--dataset", action="append", metavar="SLUG", help="restrict to one dataset (repeatable)")
    verify.set_defaults(handler=command_verify, resource=None)

    trace = subparsers.add_parser("trace", help="name the Run that made a served object, from its URL alone")
    trace.add_argument("url", metavar="URL", help=f"the served object; {CATALOG_PATH} is read from its origin")
    trace.add_argument("--catalog", metavar="URL", help=f"catalogue URL to read instead of <origin>/{CATALOG_PATH}")
    trace.set_defaults(handler=command_trace, resource=None)

    return parser


def main(argv: Iterable[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    if args.command == "publish" and not args.uploader:
        print("publish: no uploader — pass --uploader or set DATASET_UPLOAD_CMD", file=sys.stderr)
        return EXIT_ERROR
    try:
        return int(args.handler(args))
    except Refusal as exc:
        verdict = "NOT TRACED" if args.command == "trace" else "REFUSED"
        print(f"{args.command}: {verdict} — {exc}", file=sys.stderr)
        return EXIT_DISAGREEMENT
    except PublishError as exc:
        print(f"{args.command}: could not complete — {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())

# Contributing to Meridian's open datasets

Thank you for helping. The most useful things you can send are a dataset you need and a record that is wrong. This guide covers both, how to fix the Protocol that builds a dataset, and what a source's licence has to allow. A Protocol is the recipe, in one folder, that [arc](https://github.com/meridian-online/arcform) runs to build a dataset.

## What you can send

**Send these directly.** They need no discussion first:

- a [dataset request](#ask-for-a-dataset)
- a [data error](#report-a-data-error)
- a bug fix to a Protocol, a check or a script, with a test that fails without it
- a documentation fix
- a test

**Open an issue first for a new feature.** That includes a new dataset, example or analysis, a new column in a published dataset, and a new check. Say what you are trying to do and why, and wait for a maintainer to agree before you write the code. A large feature that arrives without an issue may be closed without a review.

**Send these privately.** Do not open a public issue for them:

- a privacy, rights or legal notice: use the [Report page](https://meridian.online/report)
- a security problem: follow the [security policy](https://github.com/meridian-online/.github/blob/main/SECURITY.md)

## Ask for a dataset

Use the [dataset request form](https://github.com/meridian-online/open-analytics/issues/new?template=dataset-request.yml). The open requests are the queue, so [search the issues](https://github.com/meridian-online/open-analytics/issues) first and add your use to a request that is already there.

Tell us what you would do with the data. That is how we order the queue, and a real use moves a request up it. A link to the official source and how fresh the data needs to be also help. We will tell you whether we can publish it, and when if we know. We will turn a request down if, for example, the source's licence does not let us republish it.

Please send a request and not a pull request that adds a dataset. Publishing one commits us to its address, its licence and its updates, so we agree to it on the issue first.

## Report a data error

Use the [data error form](https://github.com/meridian-online/open-analytics/issues/new?template=data-error.yml). Give the dataset, the identifier of the record, what the dataset says and what the source says, with a link to the source.

Check the source first, because where the mistake is decides who can fix it:

- **The source is right and our copy is wrong.** The Protocol has a bug, or our copy is older than the source. Report it here. If you can see the bug, send the fix.
- **The source is wrong too.** Report it to the organisation that publishes the source. Its correction reaches our copy when we next build from a release that has it.

We correct a dataset by changing its Protocol and publishing again, never by editing the published file. The corrected data keeps the same address.

## What a source's licence has to allow

We serve a copy of each dataset, so its source has to let us republish it. When you request a dataset or change where one comes from:

- **Link the publisher's own terms.** A mirror's licence tag can be wrong.
- **Say what the terms ask of a copy**, such as a credit, a statement of changes or the licence's full text. [docs/licence-notices.md](docs/licence-notices.md) lists the licences we have read, and how a dataset carries each one's notice. A licence missing from [`datasets/licence-notices.json`](datasets/licence-notices.json) stops a publish until someone reads it and adds it.
- **Look for text the publisher does not own.** An official file can quote material that belongs to someone else. [docs/code-lists.md](docs/code-lists.md#when-a-source-carries-text-that-is-not-cleared) shows how we leave it out.
- **Keep uncleared text out of test fixtures**, because this repository is public too.

The Protocols in [`examples/`](examples/README.md) are different. They fetch a file from its source to your machine, and we publish nothing from them.

## Fix a Protocol

Each dataset's Protocol is a folder under [`datasets/`](datasets/), with a README that explains its steps. To test a change you need `arc`, `finetype` and its DuckDB extension, `uv`, and DuckDB's command line. Use the versions pinned under `env:` in [`descriptors.yml`](.github/workflows/descriptors.yml). Its `protocol-tests` job shows how to install each one, including the `arc` release pinned in `ARC_VERSION`.

1. Set `FINETYPE_DUCKDB_EXT` to the path of FineType's DuckDB extension.
2. Change the Protocol, and add a test to its `tests.yaml` that fails without your change.
3. Run its tests. They use fixture files in place of the source's downloads:

   ```sh
   cd datasets/fips
   arc test
   ```

   `arc test "<test name>"` runs one of them.

4. If you added, removed or renamed a step, update the step list in the README. Run this from the repository root:

   ```sh
   arc protocol readme --write datasets analyses examples/medmcqa examples/supergpqa
   ```

To build the whole dataset, run `arc run --force` in the Protocol's folder. `datasets/edgar_gleif` also needs the date to stamp on its rows: `arc run --force --param as_of=YYYY-MM-DD`. A run downloads the source. Without our publishing credential, it writes to `build/` on your machine and changes nothing that we serve.

To run the repository-wide SQL checks (registry, joins, example licences, lake fixtures, and shipped SQL `lambda_syntax` guard), run `arc test` and `arc run --force` in `contracts/repo/`. If you changed one of the remaining Python scripts under `scripts/`, run its test, such as `python3 scripts/test_reference_index.py` (some need `duckdb` and `pyyaml` at the versions `descriptors.yml` pins). Your pull request runs these checks and the others in `descriptors.yml`.

## Fixing a Protocol here is not publishing one

**A fix here changes a dataset Meridian publishes.** You send a pull request, and after it merges a maintainer runs the Protocol and publishes the result. Merging does not change the published data by itself, so expect a gap between the two. [docs/publishing.md](docs/publishing.md) describes the path.

**A Protocol of your own does not belong in this repository.** We intend to run a registry that other people can publish Protocols to. It is not open yet and has no date. Until then, keep your Protocol in a repository of your own. It is a folder of files, so anyone with `arc` can run it. To start from one of ours, copy [`examples/palmer-penguins`](examples/palmer-penguins), which runs on its own, under the [MIT licence](LICENSE). A copy of one under `datasets/` does not run as it is, because it reads files from outside its folder. [docs/publishing.md](docs/publishing.md#what-a-protocol-reads-from-outside-its-folder) lists them.

## Using AI tools

You may use AI tools. We do too. The change is still yours:

- Understand each line you send, and be ready to explain it.
- Run the tests yourself.
- Write the issue or pull request in your own words.
- If a reviewer asks how you used AI, say so.

We close fully automated submissions, and changes their author cannot explain.

## Before you open a pull request

- Keep it to one change, and say what it does and why.
- Read [REVIEW.md](REVIEW.md). It is the checklist we review against.
- Check the licence of each dependency you add. Permissive licences such as MIT, BSD and Apache-2.0 are fine. We do not accept GPL or AGPL dependencies. Name any other licence in the pull request so we can decide.

## Licence

There is nothing to sign. You keep the copyright in your work, and you offer it under this repository's [MIT licence](LICENSE). The datasets are not covered by it: each carries its own.

Everyone taking part follows the [code of conduct](https://github.com/meridian-online/.github/blob/main/CODE_OF_CONDUCT.md).

# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

MDR (MarkDown Requirements) is a requirements-traceability tool. Requirements live as ordinary `.md` files (a fenced ` ```yaml ` block with an `id:` field, plus a machine-readable `<!-- mdr:links -->` HTML comment for uplinks/downlinks) tracked in git alongside the code they govern. MDR builds a graph over these files, lints it, and prints traceability reports. See `README.md` for the full file format and CLI reference — it is kept accurate to the code and is the primary spec.

## Commands

```sh
pip install -e ".[dev]"        # install mdr + pytest/pytest-cov
pytest                         # run the full test suite
pytest -v                      # verbose
pytest tests/test_parser.py    # one file
pytest tests/test_cli.py -k trace   # tests matching a name
pytest -x                      # stop at first failure
pytest --cov=mdr --cov-report=term-missing   # with coverage

py -m mdr graph --format summary   # parse everything, build the graph
py -m mdr update                   # resolve #symbol anchors to line numbers
py -m mdr lint                     # validate — exits non-zero on errors
py -m mdr trace                    # traceability matrix
py -m mdr show <ID>                # inspect one requirement
py -m mdr export --no-open         # render the HTML report (drop --no-open to auto-launch it)
```

`tests/README.md`-equivalent doesn't exist — see the "Testing" section of `README.md` for what each test file covers.

## Architecture

**Pipeline:** `parser.py` (file → `Requirement` objects) → `graph.py` (`Requirement`s → cached JSON graph with derived edges) → `cli.py` (graph → command output) → `plugins/builtins/lint.py` (graph → `LintError`s) / `exporters/` (graph → a report file).

- **`mdr/schema.py`** — loads `mdr.yaml`, walking up from cwd to find it. `MdrConfig` is passed everywhere; nothing reads `mdr.yaml` directly outside this module.
- **`mdr/parser.py`** — turns one `.md` file's text into `Requirement` objects. Detection rule: any ` ```yaml ` fence containing an `id` matching `config.id_pattern`. A requirement's body runs from the end of its yaml fence to the start of the next requirement's fence (trimmed at the next heading).
  - **`find_links_block()` / `find_all_links_blocks()`** are the single source of truth for parsing the `<!-- mdr:links -->` comment (uplinks/downlinks) out of a requirement's body. A block is either "minimal" (just the opening comment — hand-authored, not yet expanded) or "full" (opening comment + previously generated `<details>` display + closing marker). **`mdr/cli.py`'s `mdr update` command reuses this same function** — do not reimplement `<!-- mdr:links -->` detection separately in `cli.py`; the two independent regex implementations drifted apart once already (a minimal block was parseable by one but not the other) and were unified into this shared helper specifically to prevent that recurring.
  - Uplinks/downlinks live *only* in the `<!-- mdr:links -->` comment, never in the yaml fence — the yaml fence carries identity fields only (`id`, `Requirement`, `title`, `RequirementState`).
- **`mdr/graph.py`** — `build_graph()` assembles the full graph: explicit edges from each requirement's uplinks/downlinks, plus derived reverse edges (an uplink implies a reverse downlink edge with `explicit: false`, and vice versa — see `_assemble_graph`). Also scans the whole repo tree (outside `.md` files and dotdirs) for `@mdr: ID` annotations.
  - **`annotation_regex()` / `annotation_ids()`** are the single source of truth for recognizing an `@mdr: ID` marker on a line (comma-separated IDs, configurable marker/`id_pattern`). Both `_scan_code_annotations()` here and `mdr/cli.py`'s `mdr update` (which needs to locate — and re-locate, for drift healing — the line a given req_id is annotated on) go through these instead of matching `f"{marker}: {req_id}"` as a raw substring, which false-positives whenever one ID is a prefix of another (e.g. req_id `HLR-1` matching a line actually annotated `HLR-10`).
  - **Caching**: `.mdr/` (gitignored) holds a manifest (`repo path → {sha, mtime}`) plus per-entry cache files keyed by `_cache_key(content_sha, config_sha)`. The config hash is folded into the cache key deliberately — parsing behavior depends on `config.id_pattern`/`config.root`, so two builds with identical file content but different config must not share a cache entry. If you touch caching, preserve this: a raw content-hash-only cache key reintroduces a real bug (a `mdr.yaml` change silently not invalidating results for byte-identical files) that `tests/test_graph_cache.py::test_changing_mdr_yaml_invalidates_all_cache_entries` guards against.
- **`mdr/cli.py`** — one Click command per subcommand (`graph`, `update`, `lint`, `trace`, `ids`, `show`). Two `rich.Console` instances are module-level singletons (`console` for stderr, `out` for stdout) — this is safe with `click.testing.CliRunner` because `Console` resolves `sys.stdout`/`sys.stderr` dynamically on each write, not at construction time.
  - `stdout`/`stderr` are reconfigured to UTF-8 at import time (top of the file). Do not remove this — Windows consoles default to a legacy codepage (cp1252) that cannot represent arbitrary Unicode in requirement prose, and Rich's legacy-Windows renderer will raise `UnicodeEncodeError` without it. This is specifically **not** caught by `CliRunner`-based tests (which replace `sys.stdout` with an in-memory buffer, bypassing the real OS encoding path) — `tests/test_subprocess_encoding.py` covers it via a real subprocess instead.
- **`mdr/plugins/`** — `api.py` defines the `LintPlugin`/`ExportPlugin` protocol contracts (duck-typed, no base class required). `builtins/lint.py` holds the five built-in rule functions (`duplicate-id`, `broken-uplink`/`broken-downlink`, `stale-downlink`, `inconsistent-links`, `circular-link`) and is the model for third-party lint plugins registered via `lint_plugins:` in `mdr.yaml`. `stale-downlink` exists because `check_broken_links` only checks that a code downlink's *file* exists, not that its `#L<n>` *line* still matches an `@mdr` annotation for that requirement — it cross-checks against `graph["annotation_refs"]` instead of re-reading files. **`hooks`** is parsed into `MdrConfig` but not yet invoked anywhere — see the README's "Known limitations" before assuming it does something.
- **`mdr/exporters/`** — built-in exporters for `mdr export`, registered by name in `BUILTIN_EXPORTERS` (`mdr/exporters/__init__.py`). Every exporter — built-in or a third-party `export_plugins` dotted path from `mdr.yaml` — satisfies the exact same `ExportPlugin` contract from `mdr/plugins/api.py`, so `cmd_export` in `cli.py` calls both uniformly; adding a new built-in format means writing one such callable and registering it, no CLI changes needed beyond the `--format` choice list.
  - **`html.py`** renders `mdr/exporters/templates/report.html.jinja` via Jinja2 — a single self-contained file (all CSS/JS inlined, no CDN calls) so the report can be archived/emailed/opened offline. Requirement bodies are rendered through `mistune` (`escape=True`, so embedded raw HTML in requirement prose is escaped, not executed). Uplinks/downlinks are resolved against the *filtered* graph the CLI already narrowed by `--filter-state`/`--requirements-only` — a link to a requirement outside that filtered set renders as a plain (non-clickable) "unresolved" pill rather than a broken anchor.
  - `cmd_export` in `cli.py` resolves `--output` relative to `config.root`, not the process's cwd (like every other path in the codebase) — this was a real bug caught by `tests/test_export.py` before being fixed; don't reintroduce a bare `Path(output_dir)`.
  - Browser auto-open uses the stdlib `webbrowser` module (cross-platform, no extra dependency) and is deliberately non-fatal — a headless/CI environment with no browser just prints a message instead of failing the export.

## Working in this repo

- `tests/fixtures/boot_dataloader/` is a real, self-contained requirement tree (copied from the top-level `requirements/`/`src/` example) used by the golden end-to-end test and available to any new test via the `boot_dataloader` fixture in `tests/conftest.py`. Prefer it over building a large fixture inline.
- The `project` fixture in `tests/conftest.py` builds a throwaway `mdr.yaml` + file tree under `tmp_path` — use `project.write_default_config()` for a minimal working config. Note: YAML values containing backslashes (e.g. `id_pattern`) must use single-quoted scalars in test fixtures, not double-quoted — double-quoted YAML strings interpret `\d` as an invalid escape sequence.
- Nothing under `tests/` should ever read or write this repo's own top-level `requirements/` or `src/` — those are live documentation content, not test fixtures.

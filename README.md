# MDR — MarkDown Requirements

A plain-Markdown requirements management tool for developers. Requirements live in ordinary `.md` files, tracked in git alongside the code they govern.

## Core idea

A requirement is any Markdown section containing a ` ```yaml ` block with an `id:` field:

```markdown
## HLR-001: Multi-Factor Authentication

```yaml
id: HLR-001
type: HLR
status: APPROVED
priority: HIGH
tags: [security, auth]
```

The system shall require multi-factor authentication for all user logins.
Any prose, tables, or images live freely below the block.
```

That's it. No proprietary format. The file renders correctly in GitHub, VS Code, or any Markdown viewer — with or without MDR installed.

---

## Installation

```sh
pip install -e .
```

> The `mdr` command is then available. If your Python Scripts directory is not on PATH, run `python -m mdr.cli` instead.

---

## Project configuration — `mdr.yaml`

Place `mdr.yaml` at the repo root. MDR walks up from the current directory to find it.

```yaml
id_pattern: "[A-Z][A-Z0-9]+-\\d+"   # regex that identifies requirement IDs
annotation_marker: "@mdr"             # marker used in source-code comments

req_dirs:
  - docs/requirements                 # directories to scan for .md files

types:
  HLR:
    required: [status, priority]
    allowed_status: [DRAFT, REVIEW, APPROVED, DEPRECATED]
  LLR:
    required: [status, links]
    allowed_status: [DRAFT, REVIEW, APPROVED, DEPRECATED]
    must_link_to: [HLR]               # LLRs must link upward to an HLR

lint_plugins: []    # dotted Python import paths to third-party lint rules
export_plugins: []  # dotted Python import paths to third-party exporters
hooks: {}           # shell commands run before/after operations (like Git hooks)
```

---

## File format

### Requirement metadata

All structured data lives in the ` ```yaml ` block. Reserved fields:

| Field | Description |
|---|---|
| `id` | **Required.** Unique identifier matching `id_pattern`. |
| `type` | Requirement type (`HLR`, `LLR`, or any custom type). |
| `status` | Lifecycle status (`DRAFT`, `APPROVED`, etc.). |
| `priority` | Free-form priority label. |
| `tags` | List of strings for filtering. |
| `links` | List of IDs this requirement traces *up* to. |
| `implements` | List of `path/to/file.py#symbol_name` code locations. |
| `title` | Optional override; defaults to the nearest Markdown heading. |

Any additional fields are preserved as `custom_fields` in the graph and available to plugins.

### Linking to code — two directions

**From the requirement** (in the YAML `implements` field):

```yaml
implements:
  - src/auth/mfa.py#verify_totp
  - src/auth/mfa.py#generate_totp_secret
```

**From the code** (a comment annotation):

```python
# @mdr: LLR-001
def verify_totp(token: str, secret: str) -> bool:
    ...
```

Both approaches are scanned and merged into the graph. The `file.py#symbol` format is designed for future VS Code extension support: hover over the reference to preview the function, Ctrl+Click to navigate.

---

## CLI commands

### `mdr graph` — build the requirement graph

```sh
mdr graph                    # build and print the full graph as JSON
mdr graph --format summary   # human-readable summary line
mdr graph --force            # bypass cache, re-parse everything
```

The graph is cached in `.mdr/` (gitignored) using content hashes. Only changed files are re-parsed on subsequent runs.

**Graph JSON structure:**

```json
{
  "schema_version": "1.0",
  "generated_at": "2026-06-19T...",
  "requirements": [ { "id": "HLR-001", "type": "HLR", ... } ],
  "edges":        [ { "from": "LLR-001", "to": "HLR-001", "type": "links" } ],
  "code_refs":    [ { "req_id": "LLR-001", "file": "src/auth/mfa.py", "symbol": "verify_totp" } ],
  "annotation_refs": [ { "file": "src/auth/mfa.py", "line": 8, "req_id": "LLR-001" } ]
}
```

Because `mdr graph` outputs stable JSON, every other tool is just a consumer of this graph. Pipe it into `jq`, your own scripts, or a custom exporter.

---

### `mdr lint` — validate requirements

```sh
mdr lint                     # text output, exits non-zero on errors
mdr lint --format json       # machine-readable output for CI
mdr lint --no-warn           # suppress warnings, only show errors
```

**Built-in rules:**

| Rule | Severity | Description |
|---|---|---|
| `duplicate-id` | error | Same ID defined in more than one file |
| `missing-required-field` | error | Required field (per `mdr.yaml` type config) is absent |
| `invalid-status` | error | Status value not in the type's `allowed_status` list |
| `broken-link` | error | `links:` references a non-existent ID |
| `missing-upward-link` | error | Type has `must_link_to` but `links:` is empty |
| `wrong-link-type` | error | Links to an ID of the wrong type |
| `unknown-type` | warning | Requirement type not defined in `mdr.yaml` |
| `circular-link` | error | Cycle detected in the link graph |
| `broken-implements` | warning | `implements:` references a file that does not exist |

Exit code 0 = clean (errors only; warnings do not fail the build by default).

**CI integration:**

```yaml
# .github/workflows/mdr.yml
- name: Lint requirements
  run: mdr lint
```

---

### `mdr trace` — traceability matrix

```sh
mdr trace                              # table view
mdr trace --format json                # machine-readable
mdr trace --filter-type LLR           # only low-level requirements
mdr trace --filter-status APPROVED    # only approved requirements
mdr trace --filter-tag security       # only requirements tagged 'security'
```

Shows each requirement alongside its parent links and code locations. Combine filters to slice the matrix any way you need.

---

### `mdr ids` — list all IDs

```sh
mdr ids                          # all IDs, one per line
mdr ids --filter-type HLR        # only HLRs
mdr ids --filter-status DRAFT    # only drafts
```

Designed for shell scripting:

```sh
# Count approved requirements
mdr ids --filter-status APPROVED | wc -l

# Check coverage: which LLRs have no code annotation?
comm -23 \
  <(mdr ids --filter-type LLR | sort) \
  <(mdr graph | jq -r '.annotation_refs[].req_id' | sort -u)
```

---

### `mdr show <ID>` — inspect one requirement

```sh
mdr show LLR-001
```

Prints the full JSON record for a single requirement, including its parsed body, assets, and all metadata.

---

## Extending MDR

### Custom lint plugins

A lint plugin is a Python callable with this signature:

```python
from mdr._types import LintError
from mdr.schema import MdrConfig

def run(graph: dict, config: MdrConfig) -> list[LintError]:
    errors = []
    for req in graph["requirements"]:
        if req.get("custom_fields", {}).get("asil") not in ("A", "B", "C", "D"):
            errors.append(LintError(
                rule="missing-asil",
                severity="error",
                message=f"'{req['id']}' is missing a valid ASIL rating",
                req_id=req["id"],
                file=req["file"],
                line=req["line"],
            ))
    return errors
```

Register it in `mdr.yaml`:

```yaml
lint_plugins:
  - my_package.mdr_plugins.asil_check.run
```

### Custom export plugins

An export plugin writes output anywhere — HTML, Word, Confluence, Jira, a database:

```python
from pathlib import Path

def run(graph: dict, config: object, output_dir: Path, **kwargs) -> None:
    (output_dir / "requirements.json").write_text(
        json.dumps(graph["requirements"], indent=2)
    )
```

Register it in `mdr.yaml`:

```yaml
export_plugins:
  - my_package.mdr_plugins.confluence_sync.run
```

### Hooks

Shell commands run before or after operations:

```yaml
hooks:
  pre-lint: scripts/ensure_sequential_ids.py
  post-export: scripts/notify_slack.sh
```

### Consuming the graph directly

Because `mdr graph --format json` is a stable, documented interface, you can build on MDR without touching its source:

```sh
# Which HLRs have no LLR children?
mdr graph | jq '
  .requirements as $reqs |
  (.edges | map(select(.type == "links")) | map(.to)) as $covered |
  $reqs | map(select(.type == "HLR" and (.id | IN($covered[])) | not)) | .[].id
'

# Generate a CSV trace matrix
mdr graph | jq -r '
  ["ID","Type","Status","Links"] ,
  (.requirements[] | [.id, (.type // ""), (.status // ""), (.links | join(";"))]) |
  @csv
' > trace.csv
```

---

## Cache

MDR caches parse results in `.mdr/` at the repo root (gitignored). On each run:

1. File mtimes are checked — unchanged files are skipped instantly.
2. For changed files, `sha256(content)` is computed and compared against the manifest.
3. Only files with a new hash are re-parsed.
4. If `mdr.yaml` changes, all per-file cache entries are invalidated.

In CI, cache `.mdr/` keyed on a hash of your `.md` files to get fast incremental runs. Delete `.mdr/` at any time — it is fully reconstructed on the next `mdr` invocation.

---

## This repo's example requirements

```
docs/requirements/
  authentication.md   — HLR-001, HLR-002, LLR-001, LLR-002
  data_storage.md     — HLR-003, LLR-003

src/auth/
  mfa.py              — implements LLR-001 (via @mdr annotation and implements: field)
  session.py          — implements LLR-002 (via @mdr annotation)
```

Run through the full workflow:

```sh
mdr graph --format summary   # parse everything, build the graph
mdr lint                     # validate — should be clean
mdr trace                    # view the full traceability matrix
mdr show LLR-001             # inspect one requirement in detail
mdr ids --filter-type HLR    # list all high-level requirements
```

# MDR — MarkDown Requirements

A plain-Markdown requirements management tool for developers. Requirements live in ordinary `.md` files, tracked in git alongside the code they govern.

## Core idea

A requirement is any Markdown section containing a ` ```yaml ` block with an `id:` field:

```markdown
## Multi-Factor Authentication

```yaml
id: HLR-001
Requirement: true
RequirementState: Accepted
priority: HIGH
downlinks: [LLR-001]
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

Then run from the project root:

```sh
py cli.py graph --format summary
py cli.py lint
py cli.py trace
```

Or equivalently:

```sh
py -m mdr graph --format summary
```

---

## Project configuration — `mdr.yaml`

Place `mdr.yaml` at the repo root. MDR walks up from the current directory to find it.

```yaml
id_pattern: "[A-Z][A-Z0-9]+-\\d+"   # regex that identifies requirement IDs
annotation_marker: "@mdr"             # marker used in source-code comments

req_dirs:
  - docs/requirements                 # directories (recursive) to scan for .md files

requirement_states:
  - Draft
  - ReadyForReview
  - ReviewComplete
  - Accepted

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
| `Requirement` | `true` (default) marks a formal requirement. `false` for non-normative blocks (assumptions, context, glossary). |
| `RequirementState` | Lifecycle state: `Draft`, `ReadyForReview`, `ReviewComplete`, `Accepted`. |
| `uplinks` | List of requirement IDs this block traces *up* to. |
| `downlinks` | List of requirement IDs or `file.py#symbol` code locations this block traces *down* to. |
| `title` | Optional override; defaults to the nearest Markdown heading above the block. |

Any additional fields are preserved as `custom_fields` in the graph and available to plugins.

### Document structure

The document a requirement lives in conveys its level — no `type` field needed. Suggested convention:

```text
docs/requirements/
  authentication_HLR.md    ← system-level requirements
  authentication_LLR.md    ← software-level requirements
  data_storage_HLR.md
  data_storage_LLR.md
```

### Linking between requirements

Use `uplinks` to point to a parent, `downlinks` to point to children. You only need one direction — the other is derived automatically in the graph.

```yaml
# In authentication_HLR.md
id: HLR-001
downlinks: [LLR-001]
```

```yaml
# In authentication_LLR.md
id: LLR-001
uplinks: [HLR-001]
```

If both are specified they must agree, or lint will warn.

### Linking to code

Add code locations to `downlinks` using `file.py#symbol` syntax:

```yaml
id: LLR-001
uplinks: [HLR-001]
downlinks:
  - src/auth/mfa.py#verify_totp
  - src/auth/mfa.py#generate_totp_secret
```

Annotate the implementation from the code side as well:

```python
# @mdr: LLR-001
def verify_totp(token: str, secret: str) -> bool:
    ...
```

Both directions are captured in the graph. The `file.py#symbol` format is designed for VS Code extension support: hover to preview the function, Ctrl+Click to navigate.

---

## CLI commands

### `py cli.py graph` — build the requirement graph

```sh
py cli.py graph                    # build and print the full graph as JSON
py cli.py graph --format summary   # human-readable count
py cli.py graph --force            # bypass cache, re-parse everything
```

The graph is cached in `.mdr/` (gitignored) using content hashes. Only changed files are re-parsed on subsequent runs.

**Graph JSON structure:**

```json
{
  "schema_version": "1.0",
  "generated_at": "2026-06-19T...",
  "requirements": [
    {
      "id": "LLR-001",
      "Requirement": true,
      "RequirementState": "Accepted",
      "uplinks": ["HLR-001"],
      "downlinks": ["src/auth/mfa.py#verify_totp"],
      "body": "The system shall...",
      ...
    }
  ],
  "edges": [
    { "from": "LLR-001", "to": "HLR-001",                    "type": "uplinks",   "explicit": true  },
    { "from": "HLR-001", "to": "LLR-001",                    "type": "downlinks", "explicit": false },
    { "from": "LLR-001", "to": "src/auth/mfa.py#verify_totp","type": "downlinks", "explicit": true  }
  ],
  "code_refs": [
    { "req_id": "LLR-001", "file": "src/auth/mfa.py", "symbol": "verify_totp" }
  ],
  "annotation_refs": [
    { "file": "src/auth/mfa.py", "line": 8, "req_id": "LLR-001" }
  ]
}
```

`explicit: false` edges are derived from the opposite direction. Every other MDR command is just a consumer of this graph — pipe it into `jq`, your own scripts, or a custom exporter.

---

### `py cli.py lint` — validate requirements

```sh
py cli.py lint                     # text output, exits non-zero on errors
py cli.py lint --format json       # machine-readable output for CI
py cli.py lint --no-warn           # suppress warnings, only show errors
```

**Built-in rules:**

| Rule | Severity | Description |
| --- | --- | --- |
| `duplicate-id` | error | Same ID defined in more than one file |
| `missing-requirement-state` | error | `RequirementState` absent on a `Requirement: true` block |
| `invalid-requirement-state` | error | `RequirementState` value not in `requirement_states` list |
| `broken-uplink` | error | `uplinks:` references a non-existent ID |
| `broken-downlink` | error/warning | Requirement downlink references a non-existent ID (error), or code downlink references a missing file (warning) |
| `inconsistent-links` | warning | Explicit uplinks and downlinks contradict each other |
| `circular-link` | error | Cycle detected in the uplink graph |

Exit code 0 = clean. Warnings do not fail the build by default.

**CI integration:**

```yaml
# .github/workflows/mdr.yml
- name: Lint requirements
  run: py cli.py lint
```

---

### `py cli.py trace` — traceability matrix

```sh
py cli.py trace                               # table view
py cli.py trace --format json                 # machine-readable
py cli.py trace --filter-state Accepted       # only accepted requirements
py cli.py trace --no-requirements-only        # include Requirement: false blocks
```

Shows each requirement alongside its uplinks, downlinks (to requirements), and code locations.

---

### `py cli.py ids` — list all IDs

```sh
py cli.py ids                               # all requirement IDs, one per line
py cli.py ids --filter-state Draft          # only drafts
py cli.py ids --all                         # include Requirement: false blocks
```

Designed for shell scripting:

```sh
# Count accepted requirements
py cli.py ids --filter-state Accepted | wc -l

# Which requirements have no code annotation?
comm -23 \
  <(py cli.py ids | sort) \
  <(py cli.py graph | jq -r '.annotation_refs[].req_id' | sort -u)
```

---

### `py cli.py show <ID>` — inspect one requirement

```sh
py cli.py show LLR-001
```

Prints the full JSON record for a single requirement, including parsed body, resolved assets, and all metadata.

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
        if req.get("Requirement") and not req.get("custom_fields", {}).get("asil"):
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
import json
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

```sh
# Which system requirements have no software requirements beneath them?
py cli.py graph | jq '
  (.edges | map(select(.type == "downlinks" and (.to | test("^[A-Z]")))) | map(.from)) as $covered |
  .requirements | map(select(.id | startswith("HLR")) | select(.id | IN($covered[]) | not)) | .[].id
'

# Generate a CSV trace matrix
py cli.py graph | jq -r '
  ["ID","State","Uplinks","Downlinks"],
  (.requirements[] | select(.Requirement) |
    [.id, (.RequirementState // ""), (.uplinks | join(";")), (.downlinks | join(";"))]) |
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

Delete `.mdr/` at any time — it is fully reconstructed on the next run.

---

## This repo's example requirements

```
docs/requirements/
  authentication_HLR.md   — HLR-001, HLR-002
  authentication_LLR.md   — LLR-001, LLR-002
  data_storage_HLR.md     — HLR-003
  data_storage_LLR.md     — LLR-003

src/auth/
  mfa.py                  — annotated @mdr: LLR-001; linked from LLR-001 downlinks
  session.py              — annotated @mdr: LLR-002; linked from LLR-002 downlinks
```

Run the full workflow:

```sh
py cli.py graph --format summary   # parse everything, build the graph
py cli.py lint                     # validate — should be clean
py cli.py trace                    # view the traceability matrix
py cli.py show LLR-001             # inspect one requirement in full
py cli.py ids --filter-state Draft # list all draft requirements
```

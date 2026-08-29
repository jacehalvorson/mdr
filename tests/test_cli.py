"""
CLI-level tests via click.testing.CliRunner — flags, exit codes, and error
paths for each command. Complements test_golden_workflow.py (which covers
the documented happy-path workflow end to end).
"""
from __future__ import annotations

import json

from click.testing import CliRunner

from mdr.cli import cli

REQ = """\
## Req

```yaml
id: HLR-001
RequirementState: Draft
```

Body.
"""

REQ_NON_NORMATIVE = """\
## Context

```yaml
id: CTX-001
Requirement: false
```

Non-normative context block.
"""


def invoke(root, *args):
    runner = CliRunner()
    return runner.invoke(cli, ["--root", str(root), *args])


def test_graph_force_reparses_even_when_cache_is_warm(project):
    project.write_default_config()
    project.write({"requirements/a.md": REQ})
    invoke(project.root, "graph")  # warm the cache
    result = invoke(project.root, "graph", "--force")
    assert result.exit_code == 0
    assert json.loads(result.output)["requirements"]


def test_lint_exits_nonzero_on_error(project):
    project.write_default_config()
    project.write({"requirements/a.md": """\
## Req

```yaml
id: HLR-001
```

Body.

<!-- mdr:links
uplinks:
  - HLR-999-does-not-exist
-->
"""})
    result = invoke(project.root, "lint")
    assert result.exit_code == 1
    assert "broken-uplink" in result.output


def test_lint_no_warn_suppresses_warnings_but_not_errors(project):
    project.write_default_config()
    project.write({
        "requirements/a.md": """\
## Req

```yaml
id: HLR-001
```

Body.

<!-- mdr:links
downlinks:
  - src/missing.py#L1
-->
""",
    })
    result = invoke(project.root, "lint", "--no-warn", "--format", "json")
    assert result.exit_code == 0  # only a warning (missing code file), not an error
    assert json.loads(result.output) == []


def test_trace_requirements_only_excludes_non_normative_by_default(project):
    project.write_default_config()
    project.write({
        "requirements/a.md": REQ,
        "requirements/b.md": REQ_NON_NORMATIVE,
    })
    result = invoke(project.root, "trace", "--format", "json")
    ids = {row["id"] for row in json.loads(result.output)}
    assert ids == {"HLR-001"}


def test_trace_no_requirements_only_includes_non_normative(project):
    project.write_default_config()
    project.write({
        "requirements/a.md": REQ,
        "requirements/b.md": REQ_NON_NORMATIVE,
    })
    result = invoke(project.root, "trace", "--no-requirements-only", "--format", "json")
    ids = {row["id"] for row in json.loads(result.output)}
    assert ids == {"HLR-001", "CTX-001"}


def test_trace_filter_state_narrows_results(project):
    project.write_default_config()
    project.write({
        "requirements/a.md": REQ,  # RequirementState: Draft
        "requirements/b.md": REQ.replace("HLR-001", "HLR-002").replace("Draft", "Accepted"),
    })
    result = invoke(project.root, "trace", "--filter-state", "Accepted", "--format", "json")
    ids = {row["id"] for row in json.loads(result.output)}
    assert ids == {"HLR-002"}


def test_ids_all_includes_non_normative(project):
    project.write_default_config()
    project.write({
        "requirements/a.md": REQ,
        "requirements/b.md": REQ_NON_NORMATIVE,
    })
    result = invoke(project.root, "ids", "--all")
    assert set(result.output.split()) == {"HLR-001", "CTX-001"}


def test_ids_without_all_excludes_non_normative(project):
    project.write_default_config()
    project.write({
        "requirements/a.md": REQ,
        "requirements/b.md": REQ_NON_NORMATIVE,
    })
    result = invoke(project.root, "ids")
    assert set(result.output.split()) == {"HLR-001"}


def test_show_unknown_id_exits_nonzero(project):
    project.write_default_config()
    project.write({"requirements/a.md": REQ})
    result = invoke(project.root, "show", "NOT-A-REAL-ID")
    assert result.exit_code == 1


def test_show_known_id_prints_json(project):
    project.write_default_config()
    project.write({"requirements/a.md": REQ})
    result = invoke(project.root, "show", "HLR-001")
    assert json.loads(result.output)["id"] == "HLR-001"


def test_graph_json_is_valid_with_non_ascii_body_content(project):
    """Regression guard: this used to crash with UnicodeEncodeError on a
    Windows console. See mdr/cli.py's stdout/stderr UTF-8 reconfigure."""
    project.write_default_config()
    project.write({"requirements/a.md": """\
## Req

```yaml
id: HLR-001
```

Timing budget: ROM → Stage 1 — 200 ms.
"""})
    result = invoke(project.root, "graph")
    assert result.exit_code == 0
    graph = json.loads(result.output)
    assert "→" in graph["requirements"][0]["body"]

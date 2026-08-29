"""Tests for third-party lint plugin loading (mdr.yaml's lint_plugins)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from mdr.cli import cli

PLUGINS_DIR = Path(__file__).parent / "fixtures" / "plugins"

REQ_WITHOUT_ASIL = """\
## Req

```yaml
id: HLR-001
```

Body, no asil field.
"""

REQ_WITH_ASIL = """\
## Req

```yaml
id: HLR-001
asil: B
```

Body.
"""


@pytest.fixture(autouse=True)
def plugins_on_path(monkeypatch):
    """The fixture plugin is a plain module, not an installed package —
    put its directory on sys.path so `lint_plugins: [asil_check.run]` in
    mdr.yaml can import it, matching how a real third-party plugin package
    would already be on sys.path via its own installation."""
    monkeypatch.syspath_prepend(str(PLUGINS_DIR))
    yield
    sys.modules.pop("asil_check", None)


def invoke(root, *args):
    runner = CliRunner()
    return runner.invoke(cli, ["--root", str(root), *args])


def test_lint_plugin_runs_and_flags_violations(project):
    project.write_default_config(lint_plugins="\n  - asil_check.run")
    project.write({"requirements/a.md": REQ_WITHOUT_ASIL})

    result = invoke(project.root, "lint")
    assert result.exit_code == 1
    assert "missing-asil" in result.output
    assert "HLR-001" in result.output


def test_lint_plugin_produces_no_errors_when_satisfied(project):
    project.write_default_config(lint_plugins="\n  - asil_check.run")
    project.write({"requirements/a.md": REQ_WITH_ASIL})

    result = invoke(project.root, "lint")
    assert result.exit_code == 0


def test_unregistered_plugin_means_custom_rule_is_not_applied(project):
    """Without lint_plugins configured, the built-in rules alone must not
    invent a missing-asil error — proves the plugin, not a built-in rule,
    is the source of that finding above."""
    project.write_default_config()
    project.write({"requirements/a.md": REQ_WITHOUT_ASIL})

    result = invoke(project.root, "lint")
    assert result.exit_code == 0
    assert "missing-asil" not in result.output


def test_bad_plugin_dotted_path_raises_clear_error(project):
    project.write_default_config(lint_plugins="\n  - nonexistent_module.run")
    project.write({"requirements/a.md": REQ_WITH_ASIL})

    result = invoke(project.root, "lint")
    assert result.exit_code != 0
    assert isinstance(result.exception, ModuleNotFoundError)

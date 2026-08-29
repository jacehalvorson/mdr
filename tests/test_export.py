"""Tests for `mdr export` and the built-in HTML exporter."""
from __future__ import annotations

import sys

from click.testing import CliRunner

from mdr.cli import cli

REQ_A = """\
## Alpha

```yaml
id: HLR-001
RequirementState: Accepted
asil: B
```

The system shall do the **alpha** thing.

<!-- mdr:links
downlinks:
  - LLR-001
  - src/thing.py#L10
-->
"""

REQ_B = """\
## Beta

```yaml
id: LLR-001
```

The system shall do the beta thing, per HLR-001.

<!-- mdr:links
uplinks:
  - HLR-001
-->
"""

REQ_NON_NORMATIVE = """\
## Context

```yaml
id: CTX-001
Requirement: false
```

Non-normative context, should be excluded by default.
"""


def invoke(root, *args):
    runner = CliRunner()
    result = runner.invoke(cli, ["--root", str(root), *args])
    assert result.exit_code == 0, result.output
    return result.output


def _setup(project, extra_files=None, **config_overrides):
    project.write_default_config(**config_overrides)
    files = {"requirements/a.md": REQ_A, "requirements/b.md": REQ_B}
    files.update(extra_files or {})
    project.write(files)
    project.write({"src/thing.py": "def thing():  # @mdr: HLR-001\n    pass\n"})


def test_export_creates_report_in_default_output_dir(project):
    _setup(project)
    invoke(project.root, "export", "--no-open")
    report = project.root / "mdr-export" / "report.html"
    assert report.exists()
    text = report.read_text(encoding="utf-8")
    assert text.startswith("<!doctype")
    assert "HLR-001" in text
    assert "LLR-001" in text


def test_export_custom_output_dir(project):
    _setup(project)
    invoke(project.root, "export", "--no-open", "--output", "out/reports")
    assert (project.root / "out" / "reports" / "report.html").exists()


def test_export_renders_markdown_body(project):
    _setup(project)
    invoke(project.root, "export", "--no-open")
    text = (project.root / "mdr-export" / "report.html").read_text(encoding="utf-8")
    assert "<strong>alpha</strong>" in text


def test_export_shows_requirement_state_badge(project):
    _setup(project)
    invoke(project.root, "export", "--no-open")
    text = (project.root / "mdr-export" / "report.html").read_text(encoding="utf-8")
    assert 'class="badge state-accepted"' in text
    assert ">Accepted<" in text


def test_export_shows_custom_fields(project):
    _setup(project)
    invoke(project.root, "export", "--no-open")
    text = (project.root / "mdr-export" / "report.html").read_text(encoding="utf-8")
    assert "asil" in text
    assert "<b>asil:</b> B" in text


def test_export_links_uplinks_and_downlinks_to_anchors(project):
    _setup(project)
    invoke(project.root, "export", "--no-open")
    text = (project.root / "mdr-export" / "report.html").read_text(encoding="utf-8")
    assert 'href="#LLR-001"' in text
    assert 'href="#HLR-001"' in text


def test_export_code_downlink_without_repo_url_is_plain_text(project):
    _setup(project)
    invoke(project.root, "export", "--no-open")
    text = (project.root / "mdr-export" / "report.html").read_text(encoding="utf-8")
    assert "thing.py:10" in text
    assert 'href="https://' not in text


def test_export_code_downlink_with_repo_url_is_a_link(project):
    _setup(project)
    invoke(project.root, "export", "--no-open", "--repo-url", "https://example.com/blob/main")
    text = (project.root / "mdr-export" / "report.html").read_text(encoding="utf-8")
    assert 'href="https://example.com/blob/main/src/thing.py#L10"' in text


def test_export_requirements_only_excludes_non_normative_by_default(project):
    _setup(project, extra_files={"requirements/c.md": REQ_NON_NORMATIVE})
    invoke(project.root, "export", "--no-open")
    text = (project.root / "mdr-export" / "report.html").read_text(encoding="utf-8")
    assert "CTX-001" not in text


def test_export_no_requirements_only_includes_non_normative(project):
    _setup(project, extra_files={"requirements/c.md": REQ_NON_NORMATIVE})
    invoke(project.root, "export", "--no-open", "--no-requirements-only")
    text = (project.root / "mdr-export" / "report.html").read_text(encoding="utf-8")
    assert "CTX-001" in text


def test_export_filter_state_narrows_output(project):
    _setup(project)
    invoke(project.root, "export", "--no-open", "--filter-state", "Accepted")
    text = (project.root / "mdr-export" / "report.html").read_text(encoding="utf-8")
    assert 'id="HLR-001"' in text
    # LLR-001 has no card of its own (filtered out), but HLR-001's downlink to
    # it should still render — as an unresolved (non-clickable) pill — since
    # HLR-001 itself did survive the filter.
    assert 'id="LLR-001"' not in text
    assert 'class="link-pill unresolved"' in text


def test_export_title_option_is_used(project):
    _setup(project)
    invoke(project.root, "export", "--no-open", "--title", "My Cool Report")
    text = (project.root / "mdr-export" / "report.html").read_text(encoding="utf-8")
    assert "<title>My Cool Report</title>" in text


def test_export_theme_option_is_recorded(project):
    _setup(project)
    invoke(project.root, "export", "--no-open", "--theme", "dark")
    text = (project.root / "mdr-export" / "report.html").read_text(encoding="utf-8")
    assert 'data-theme-pref="dark"' in text


def test_export_unicode_body_does_not_crash(project):
    project.write_default_config()
    project.write({"requirements/a.md": """\
## Req

```yaml
id: HLR-001
```

Timing budget: ROM → Stage 1 — 200 ms.
"""})
    invoke(project.root, "export", "--no-open")
    text = (project.root / "mdr-export" / "report.html").read_text(encoding="utf-8")
    assert "→" in text


def test_export_open_flag_opens_default_browser(project, monkeypatch):
    _setup(project)
    calls = []
    monkeypatch.setattr("mdr.cli.webbrowser.open", lambda uri: calls.append(uri) or True)
    invoke(project.root, "export", "--open")
    assert len(calls) == 1
    assert calls[0].startswith("file:")
    assert calls[0].endswith("report.html") or "report.html" in calls[0]


def test_export_no_open_flag_does_not_open_browser(project, monkeypatch):
    _setup(project)
    calls = []
    monkeypatch.setattr("mdr.cli.webbrowser.open", lambda uri: calls.append(uri) or True)
    invoke(project.root, "export", "--no-open")
    assert calls == []


def test_export_plugin_is_invoked_with_graph_config_and_output_dir(project, monkeypatch):
    _setup(project)
    monkeypatch.syspath_prepend(str((project.root)))
    plugin_path = project.root / "capture_plugin.py"
    plugin_path.write_text("""\
calls = []

def run(graph, config, output_dir, **kwargs):
    calls.append((graph, config, output_dir, kwargs))
""", encoding="utf-8")

    project.write_default_config(export_plugins="\n  - capture_plugin.run")
    invoke(project.root, "export", "--no-open")

    sys.path.insert(0, str(project.root))
    import capture_plugin
    assert len(capture_plugin.calls) == 1
    graph, config, output_dir, kwargs = capture_plugin.calls[0]
    assert output_dir == (project.root / "mdr-export")
    assert kwargs["format"] == "html"
    assert any(r["id"] == "HLR-001" for r in graph["requirements"])
    sys.modules.pop("capture_plugin", None)

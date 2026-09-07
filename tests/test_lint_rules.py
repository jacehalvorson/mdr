"""Unit tests for each built-in lint rule in mdr/plugins/builtins/lint.py."""
from __future__ import annotations

from mdr.graph import build_graph
from mdr.plugins.builtins.lint import (
    check_broken_links,
    check_circular_links,
    check_duplicate_ids,
    check_link_consistency,
    check_stale_line_refs,
)


def _build(project, files: dict[str, str]):
    project.write_default_config()
    project.write(files)
    config = project.config()
    return build_graph(config, force=True), config


def _requirement(req_id: str, body: str = "Body.", **links) -> str:
    yaml_lines = [f"id: {req_id}"]
    links_block = ""
    if links:
        link_yaml = "\n".join(
            f"{key}:\n" + "\n".join(f"  - {v}" for v in values)
            for key, values in links.items()
        )
        links_block = f"\n<!-- mdr:links\n{link_yaml}\n-->\n"
    return f"""\
## {req_id}

```yaml
{chr(10).join(yaml_lines)}
```

{body}
{links_block}"""


def test_duplicate_id_flagged_when_same_id_in_two_files(project):
    graph, config = _build(project, {
        "requirements/a.md": _requirement("HLR-001"),
        "requirements/b.md": _requirement("HLR-001"),
    })
    errors = check_duplicate_ids(graph, config)
    assert len(errors) == 1
    assert errors[0].rule == "duplicate-id"
    assert errors[0].severity == "error"


def test_duplicate_id_not_flagged_for_unique_ids(project):
    graph, config = _build(project, {
        "requirements/a.md": _requirement("HLR-001"),
        "requirements/b.md": _requirement("HLR-002"),
    })
    assert check_duplicate_ids(graph, config) == []


def test_broken_uplink_to_missing_requirement_is_an_error(project):
    graph, config = _build(project, {
        "requirements/a.md": _requirement("LLR-001", uplinks=["HLR-999"]),
    })
    errors = check_broken_links(graph, config)
    assert len(errors) == 1
    assert errors[0].rule == "broken-uplink"
    assert errors[0].severity == "error"


def test_broken_downlink_to_missing_requirement_is_an_error(project):
    graph, config = _build(project, {
        "requirements/a.md": _requirement("HLR-001", downlinks=["LLR-999"]),
    })
    errors = check_broken_links(graph, config)
    assert len(errors) == 1
    assert errors[0].rule == "broken-downlink"
    assert errors[0].severity == "error"


def test_broken_downlink_to_missing_code_file_is_a_warning(project):
    graph, config = _build(project, {
        "requirements/a.md": _requirement("HLR-001", downlinks=["src/does_not_exist.py#L1"]),
    })
    errors = check_broken_links(graph, config)
    assert len(errors) == 1
    assert errors[0].rule == "broken-downlink"
    assert errors[0].severity == "warning"


def test_downlink_to_existing_code_file_is_clean(project):
    graph, config = _build(project, {
        "requirements/a.md": _requirement("HLR-001", downlinks=["src/thing.py#L1"]),
        "src/thing.py": "def f(): pass\n",
    })
    assert check_broken_links(graph, config) == []


def test_stale_downlink_flagged_when_line_no_longer_matches_annotation(project):
    # The downlink claims the annotation is on line 1, but it has since
    # moved to line 2 (e.g. a line was inserted above it) — nothing else
    # in lint catches this, only check_stale_line_refs does.
    graph, config = _build(project, {
        "requirements/a.md": _requirement("HLR-001", downlinks=["src/thing.py#L1"]),
        "src/thing.py": "# comment\ndef f():  # @mdr: HLR-001\n    pass\n",
    })
    errors = check_stale_line_refs(graph, config)
    assert len(errors) == 1
    assert errors[0].rule == "stale-downlink"
    assert errors[0].severity == "error"


def test_stale_downlink_not_flagged_when_line_matches_annotation(project):
    graph, config = _build(project, {
        "requirements/a.md": _requirement("HLR-001", downlinks=["src/thing.py#L1"]),
        "src/thing.py": "def f():  # @mdr: HLR-001\n    pass\n",
    })
    assert check_stale_line_refs(graph, config) == []


def test_stale_downlink_not_flagged_for_missing_code_file(project):
    # Already reported by check_broken_links — check_stale_line_refs must
    # not also fire (and must not raise) when the file doesn't exist.
    graph, config = _build(project, {
        "requirements/a.md": _requirement("HLR-001", downlinks=["src/does_not_exist.py#L1"]),
    })
    assert check_stale_line_refs(graph, config) == []


def test_stale_downlink_not_flagged_for_unresolved_symbol_form(project):
    # #symbol anchors haven't been resolved to a line yet, so there is
    # nothing to have drifted — that's mdr update's job to check.
    graph, config = _build(project, {
        "requirements/a.md": _requirement("HLR-001", downlinks=["src/thing.py#do_the_thing"]),
        "src/thing.py": "def do_the_thing(): pass\n",
    })
    assert check_stale_line_refs(graph, config) == []


def test_inconsistent_links_when_downlink_target_lacks_reciprocal_uplink(project):
    graph, config = _build(project, {
        "requirements/a.md": _requirement("HLR-001", downlinks=["LLR-001"]),
        # LLR-001 explicitly uplinks to something else, not HLR-001.
        "requirements/b.md": _requirement("LLR-001", uplinks=["HLR-999-does-not-exist"]),
    })
    errors = check_link_consistency(graph, config)
    assert any(e.rule == "inconsistent-links" for e in errors)


def test_consistent_reciprocal_links_produce_no_warning(project):
    graph, config = _build(project, {
        "requirements/a.md": _requirement("HLR-001", downlinks=["LLR-001"]),
        "requirements/b.md": _requirement("LLR-001", uplinks=["HLR-001"]),
    })
    assert check_link_consistency(graph, config) == []


def test_circular_link_two_cycle_is_detected(project):
    graph, config = _build(project, {
        "requirements/a.md": _requirement("HLR-001", uplinks=["HLR-002"]),
        "requirements/b.md": _requirement("HLR-002", uplinks=["HLR-001"]),
    })
    errors = check_circular_links(graph, config)
    assert any(e.rule == "circular-link" for e in errors)


def test_circular_link_self_loop_is_detected(project):
    graph, config = _build(project, {
        "requirements/a.md": _requirement("HLR-001", uplinks=["HLR-001"]),
    })
    errors = check_circular_links(graph, config)
    assert any(e.rule == "circular-link" for e in errors)


def test_acyclic_chain_produces_no_circular_link_error(project):
    graph, config = _build(project, {
        "requirements/a.md": _requirement("HLR-001"),
        "requirements/b.md": _requirement("LLR-001", uplinks=["HLR-001"]),
    })
    assert check_circular_links(graph, config) == []

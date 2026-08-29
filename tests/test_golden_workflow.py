"""
End-to-end regression test against the boot/dataloader example.

This is the single highest-value test in the suite: it walks the exact
workflow the README documents (graph -> update -> lint -> trace -> show)
against a real, representative requirement tree and asserts on the parsed
relationships. A parser regression that silently drops uplinks/downlinks
(as happened once already — see mdr/parser.py's _extract_links) shows up
here immediately as an edge-count/uplink assertion failure, without needing
to know which internal function regressed.
"""
from __future__ import annotations

import json

from click.testing import CliRunner

from mdr.cli import cli


def run(root, *args):
    runner = CliRunner()
    result = runner.invoke(cli, ["--root", str(root), *args])
    assert result.exit_code == 0, result.output
    return result.output


def test_graph_has_expected_requirements_and_edges(boot_dataloader):
    output = run(boot_dataloader, "graph")
    graph = json.loads(output)

    ids = {r["id"] for r in graph["requirements"]}
    assert ids == {
        "BOOT-SRD-001", "BOOT-SRD-002", "BOOT-SRD-003", "BOOT-SRD-004",
        "BOOT-SDD-001", "BOOT-SDD-002", "BOOT-SDD-003", "BOOT-SDD-004", "BOOT-SDD-005",
        "DATALOADER-SRD-001", "DATALOADER-SRD-002", "DATALOADER-SRD-003", "DATALOADER-SRD-004",
        "DATALOADER-SDD-001", "DATALOADER-SDD-002", "DATALOADER-SDD-003", "DATALOADER-SDD-004",
    }

    # Every requirement must have come through with its explicit links intact —
    # this is the exact case that was silently broken before the parser fix.
    by_id = {r["id"]: r for r in graph["requirements"]}
    assert by_id["BOOT-SDD-001"]["uplinks"] == ["BOOT-SRD-001"]
    assert by_id["BOOT-SDD-001"]["downlinks"] == [
        "src/boot/chain_of_trust.py#L23",
        "src/boot/chain_of_trust.py#L28",
    ]
    assert by_id["DATALOADER-SDD-001"]["uplinks"] == [
        "DATALOADER-SRD-001", "DATALOADER-SRD-002",
    ]

    # A requirement's <!-- mdr:links --> block must not leak into its prose body.
    assert "mdr:links" not in by_id["BOOT-SDD-001"]["body"]
    assert "<details>" not in by_id["BOOT-SDD-001"]["body"]

    assert len(graph["edges"]) > 0, "graph produced zero edges — links are not being parsed"
    assert len(graph["annotation_refs"]) == 16


def test_lint_is_clean(boot_dataloader):
    output = run(boot_dataloader, "lint")
    assert "No lint errors" in output


def test_lint_json_reports_no_errors(boot_dataloader):
    output = run(boot_dataloader, "lint", "--format", "json")
    errors = json.loads(output)
    assert errors == []


def test_trace_lists_every_requirement(boot_dataloader):
    output = run(boot_dataloader, "trace", "--format", "json")
    rows = json.loads(output)
    assert len(rows) == 17
    boot_sdd_001 = next(r for r in rows if r["id"] == "BOOT-SDD-001")
    assert "BOOT-SRD-001" in boot_sdd_001["uplinks"]


def test_show_returns_full_requirement_record(boot_dataloader):
    output = run(boot_dataloader, "show", "BOOT-SRD-001")
    req = json.loads(output)
    assert req["id"] == "BOOT-SRD-001"
    assert req["downlinks"] == ["BOOT-SDD-001", "BOOT-SDD-002"]


def test_update_is_idempotent(boot_dataloader):
    # All links in this fixture are already in #L<n> form, so `update`
    # should report nothing to do, both on the first and second run.
    first = run(boot_dataloader, "update")
    assert "up to date" in first
    second = run(boot_dataloader, "update")
    assert "up to date" in second


def test_ids_lists_every_requirement_id(boot_dataloader):
    output = run(boot_dataloader, "ids")
    ids = output.strip().splitlines()
    assert len(ids) == 17
    assert "BOOT-SRD-001" in ids

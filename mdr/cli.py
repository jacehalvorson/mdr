"""
MDR command-line interface.

Commands
--------
mdr graph          Build/refresh the requirement graph; print as JSON.
mdr lint           Run all lint rules; exit non-zero on errors.
mdr trace          Print a traceability matrix (text or JSON).
mdr ids            List all requirement IDs (one per line).
mdr show <ID>      Print one requirement as JSON.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table
from rich import box

from .schema import load_config
from .graph import build_graph, load_cached_graph, index_by_id
from .plugins.builtins.lint import run as builtin_lint
from ._types import LintError

console = Console(stderr=True)
out = Console()  # stdout


# ---------------------------------------------------------------------------
# Root group
# ---------------------------------------------------------------------------

@click.group()
@click.option(
    "--root",
    default=None,
    type=click.Path(exists=True, file_okay=False),
    help="Project root (defaults to nearest mdr.yaml ancestor, or cwd).",
)
@click.pass_context
def cli(ctx: click.Context, root: str | None) -> None:
    """MDR — MarkDown Requirements management tool."""
    ctx.ensure_object(dict)
    start = Path(root) if root else Path.cwd()
    ctx.obj["config"] = load_config(start)


# ---------------------------------------------------------------------------
# mdr graph
# ---------------------------------------------------------------------------

@cli.command("graph")
@click.option("--force", is_flag=True, help="Bypass cache and re-parse everything.")
@click.option(
    "--format",
    "fmt",
    default="json",
    type=click.Choice(["json", "summary"]),
    show_default=True,
)
@click.pass_context
def cmd_graph(ctx: click.Context, force: bool, fmt: str) -> None:
    """Build (or refresh) the requirement graph."""
    config = ctx.obj["config"]
    graph = build_graph(config, force=force)

    if fmt == "json":
        out.print_json(json.dumps(graph))
    else:
        n_reqs = len(graph["requirements"])
        n_edges = len(graph["edges"])
        n_ann = len(graph["annotation_refs"])
        console.print(
            f"[bold green]Graph built[/] — "
            f"{n_reqs} requirements, {n_edges} edges, {n_ann} code annotations"
        )


# ---------------------------------------------------------------------------
# mdr lint
# ---------------------------------------------------------------------------

@cli.command("lint")
@click.option("--format", "fmt", default="text", type=click.Choice(["text", "json"]))
@click.option("--no-warn", is_flag=True, help="Suppress warnings, only show errors.")
@click.pass_context
def cmd_lint(ctx: click.Context, fmt: str, no_warn: bool) -> None:
    """Lint all requirements and exit non-zero if errors are found."""
    config = ctx.obj["config"]
    graph = build_graph(config)

    errors: list[LintError] = builtin_lint(graph, config)

    # Run third-party lint plugins
    for plugin_fn in config.load_lint_plugins():
        errors.extend(plugin_fn(graph, config))

    if no_warn:
        errors = [e for e in errors if e.severity != "warning"]

    if fmt == "json":
        out.print_json(json.dumps([e.to_dict() for e in errors]))
    else:
        _print_lint_errors(errors)

    has_errors = any(e.severity == "error" for e in errors)
    sys.exit(1 if has_errors else 0)


def _print_lint_errors(errors: list[LintError]) -> None:
    if not errors:
        console.print("[bold green]✓ No lint errors[/]")
        return

    severity_style = {"error": "red", "warning": "yellow", "info": "blue"}
    for e in errors:
        style = severity_style.get(e.severity, "white")
        location = ""
        if e.file:
            location = f"[dim]{e.file}"
            if e.line:
                location += f":{e.line}"
            location += "[/]  "
        req_tag = f"[bold]{e.req_id}[/]  " if e.req_id else ""
        console.print(
            f"[{style}]{e.severity.upper()}[/]  "
            f"[dim cyan]{e.rule}[/]  "
            f"{req_tag}{location}{e.message}"
        )

    error_count = sum(1 for e in errors if e.severity == "error")
    warn_count = sum(1 for e in errors if e.severity == "warning")
    parts = []
    if error_count:
        parts.append(f"[red]{error_count} error(s)[/]")
    if warn_count:
        parts.append(f"[yellow]{warn_count} warning(s)[/]")
    console.print("  ".join(parts))


# ---------------------------------------------------------------------------
# mdr trace
# ---------------------------------------------------------------------------

@cli.command("trace")
@click.option("--format", "fmt", default="table", type=click.Choice(["table", "json"]))
@click.option("--filter-type", default=None, help="Only show requirements of this type.")
@click.option("--filter-status", default=None, help="Only show requirements with this status.")
@click.option("--filter-tag", default=None, help="Only show requirements with this tag.")
@click.pass_context
def cmd_trace(
    ctx: click.Context,
    fmt: str,
    filter_type: str | None,
    filter_status: str | None,
    filter_tag: str | None,
) -> None:
    """Print a traceability matrix."""
    config = ctx.obj["config"]
    graph = build_graph(config)
    by_id = index_by_id(graph)

    reqs = graph["requirements"]
    reqs = _apply_filters(reqs, filter_type, filter_status, filter_tag)

    # Build annotation lookup: req_id → list of {file, line}
    ann_by_req: dict[str, list[dict]] = {}
    for ann in graph.get("annotation_refs", []):
        ann_by_req.setdefault(ann["req_id"], []).append(ann)

    rows = []
    for req in reqs:
        parent_ids = req.get("links") or []
        parents = ", ".join(parent_ids) if parent_ids else "—"
        implements = req.get("implements") or []
        impl_str = ", ".join(implements) if implements else ""
        annotations = ann_by_req.get(req["id"], [])
        ann_str = ", ".join(f"{a['file']}:{a['line']}" for a in annotations)
        code_str = ", ".join(filter(None, [impl_str, ann_str])) or "—"
        rows.append({
            "id": req["id"],
            "type": req.get("type") or "",
            "status": req.get("status") or "",
            "title": req.get("title") or "",
            "parents": parents,
            "code": code_str,
        })

    if fmt == "json":
        out.print_json(json.dumps(rows))
        return

    table = Table(box=box.SIMPLE_HEAD, show_lines=False)
    table.add_column("ID", style="bold cyan", no_wrap=True)
    table.add_column("Type", style="dim")
    table.add_column("Status")
    table.add_column("Title")
    table.add_column("Links to")
    table.add_column("Code")

    status_styles = {
        "APPROVED": "green",
        "REVIEW": "yellow",
        "DRAFT": "dim",
        "DEPRECATED": "red",
    }
    for row in rows:
        status_style = status_styles.get(row["status"], "")
        table.add_row(
            row["id"],
            row["type"],
            f"[{status_style}]{row['status']}[/]" if status_style else row["status"],
            row["title"],
            row["parents"],
            row["code"],
        )
    out.print(table)


# ---------------------------------------------------------------------------
# mdr ids
# ---------------------------------------------------------------------------

@cli.command("ids")
@click.option("--filter-type", default=None)
@click.option("--filter-status", default=None)
@click.option("--filter-tag", default=None)
@click.pass_context
def cmd_ids(
    ctx: click.Context,
    filter_type: str | None,
    filter_status: str | None,
    filter_tag: str | None,
) -> None:
    """List all requirement IDs, one per line. Useful for scripting."""
    config = ctx.obj["config"]
    graph = build_graph(config)
    reqs = _apply_filters(graph["requirements"], filter_type, filter_status, filter_tag)
    for req in reqs:
        click.echo(req["id"])


# ---------------------------------------------------------------------------
# mdr show
# ---------------------------------------------------------------------------

@cli.command("show")
@click.argument("req_id")
@click.pass_context
def cmd_show(ctx: click.Context, req_id: str) -> None:
    """Print a single requirement as JSON."""
    config = ctx.obj["config"]
    graph = build_graph(config)
    by_id = index_by_id(graph)
    req = by_id.get(req_id)
    if not req:
        console.print(f"[red]No requirement with ID '{req_id}' found.[/]")
        sys.exit(1)
    out.print_json(json.dumps(req))


# ---------------------------------------------------------------------------
# Shared filter helper
# ---------------------------------------------------------------------------

def _apply_filters(
    reqs: list[dict],
    filter_type: str | None,
    filter_status: str | None,
    filter_tag: str | None,
) -> list[dict]:
    if filter_type:
        reqs = [r for r in reqs if r.get("type") == filter_type]
    if filter_status:
        reqs = [r for r in reqs if r.get("status") == filter_status]
    if filter_tag:
        reqs = [r for r in reqs if filter_tag in (r.get("tags") or [])]
    return reqs

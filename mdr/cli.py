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
import os
import re
import sys
from pathlib import Path

import yaml

import click
from rich.console import Console
from rich.table import Table
from rich import box

from .schema import load_config
from .graph import build_graph, load_cached_graph, index_by_id
from .parser import scan_files
from .plugins.builtins.lint import run as builtin_lint
from ._types import LintError

console = Console(stderr=True)
out = Console()  # stdout

_YAML_BLOCK_RE = re.compile(r"```yaml\n(.*?)```", re.DOTALL)
# Matches just the machine-readable opening comment. A block may be "minimal"
# (hand-authored, no display yet) or "full" (opening comment immediately
# followed by a previously generated <details> block and closing marker) —
# see _LINKS_TAIL_RE below, which detects which case applies.
_LINKS_OPEN_RE = re.compile(r"<!-- mdr:links\n(?P<yaml>.*?)-->", re.DOTALL)
_LINKS_TAIL_RE = re.compile(r"\n<details>.*?</details>\n<!-- /mdr:links -->", re.DOTALL)
_CODE_REF_RE = re.compile(r"^(?P<file>.+?)#(?P<anchor>.+)$")
_LINENO_RE = re.compile(r"^L\d+$")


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
@click.option("--filter-state", default=None, help="Only show requirements with this RequirementState.")
@click.option("--requirements-only", "req_only", is_flag=True, default=True,
              help="Only show blocks where Requirement is true (default: on).")
@click.pass_context
def cmd_trace(
    ctx: click.Context,
    fmt: str,
    filter_state: str | None,
    req_only: bool,
) -> None:
    """Print a traceability matrix."""
    config = ctx.obj["config"]
    graph = build_graph(config)

    reqs = graph["requirements"]
    reqs = _apply_filters(reqs, filter_state, req_only)

    # Build uplink/downlink lookups from edges (includes derived edges)
    # Downlinks to code refs (containing #) are separated into the code column.
    all_ids = {r["id"] for r in graph["requirements"]}
    uplinks_by_req: dict[str, list[str]] = {}
    downlinks_by_req: dict[str, list[str]] = {}
    for edge in graph.get("edges", []):
        if edge["type"] == "uplinks":
            uplinks_by_req.setdefault(edge["from"], []).append(edge["to"])
        elif edge["type"] == "downlinks" and edge["to"] in all_ids:
            downlinks_by_req.setdefault(edge["from"], []).append(edge["to"])

    # Build annotation lookup: req_id → list of {file, line}
    ann_by_req: dict[str, list[dict]] = {}
    for ann in graph.get("annotation_refs", []):
        ann_by_req.setdefault(ann["req_id"], []).append(ann)

    rows = []
    for req in reqs:
        parent_ids = uplinks_by_req.get(req["id"], [])
        parents = ", ".join(parent_ids) if parent_ids else "—"
        child_ids = downlinks_by_req.get(req["id"], [])
        children = ", ".join(child_ids) if child_ids else "—"
        implements = req.get("implements") or []
        impl_str = ", ".join(implements) if implements else ""
        annotations = ann_by_req.get(req["id"], [])
        ann_str = ", ".join(f"{a['file']}:{a['line']}" for a in annotations)
        code_str = ", ".join(filter(None, [impl_str, ann_str])) or "—"
        rows.append({
            "id": req["id"],
            "RequirementState": req.get("RequirementState") or "",
            "title": req.get("title") or "",
            "uplinks": parents,
            "downlinks": children,
            "code": code_str,
        })

    if fmt == "json":
        out.print_json(json.dumps(rows))
        return

    table = Table(box=box.SIMPLE_HEAD, show_lines=False)
    table.add_column("ID", style="bold cyan", no_wrap=True)
    table.add_column("State")
    table.add_column("Title")
    table.add_column("Uplinks")
    table.add_column("Downlinks")
    table.add_column("Code")

    state_styles = {
        "Accepted": "green",
        "ReviewComplete": "blue",
        "ReadyForReview": "yellow",
        "Draft": "dim",
    }
    for row in rows:
        state = row.get("RequirementState") or ""
        state_style = state_styles.get(state, "")
        table.add_row(
            row["id"],
            f"[{state_style}]{state}[/]" if state_style else state,
            row["title"],
            row["uplinks"],
            row["downlinks"],
            row["code"],
        )
    out.print(table)


# ---------------------------------------------------------------------------
# mdr ids
# ---------------------------------------------------------------------------

@cli.command("ids")
@click.option("--filter-state", default=None)
@click.option("--all", "include_all", is_flag=True, help="Include non-requirement blocks.")
@click.pass_context
def cmd_ids(
    ctx: click.Context,
    filter_state: str | None,
    include_all: bool,
) -> None:
    """List all requirement IDs, one per line. Useful for scripting."""
    config = ctx.obj["config"]
    graph = build_graph(config)
    reqs = _apply_filters(graph["requirements"], filter_state, req_only=not include_all)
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
# mdr update
# ---------------------------------------------------------------------------

@cli.command("update")
@click.pass_context
def cmd_update(ctx: click.Context) -> None:
    """Resolve #symbol code links to #L<n> by scanning @mdr annotations."""
    config = ctx.obj["config"]
    req_file_map = _build_req_file_map(config)
    changed = 0

    for md_path in scan_files(config):
        if _update_links_in_file(md_path, config, req_file_map):
            changed += 1

    if changed:
        console.print(f"\n[green]Updated {changed} file(s).[/]")
    else:
        console.print("[dim]All line numbers up to date.[/]")


def _build_req_file_map(config) -> dict[str, str]:
    """Return {req_id: repo-relative file path} for every requirement."""
    result: dict[str, str] = {}
    for md_path in scan_files(config):
        repo_key = md_path.resolve().relative_to(config.root.resolve()).as_posix()
        text = md_path.read_text(encoding="utf-8")
        for m in _YAML_BLOCK_RE.finditer(text):
            try:
                data = yaml.safe_load(m.group(1))
                if isinstance(data, dict) and "id" in data:
                    result[str(data["id"])] = repo_key
            except yaml.YAMLError:
                pass
    return result


def _find_annotation_line(file_path: Path, req_id: str, symbol: str, config) -> int | None:
    """Return the line number where `@mdr: req_id` and `symbol` appear together."""
    marker = config.annotation_marker
    try:
        lines = file_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for lineno, line in enumerate(lines, start=1):
        if symbol in line and f"{marker}: {req_id}" in line:
            return lineno
    return None


def _rel_href(link: str, current_dir: Path, config, req_file_map: dict[str, str]) -> str:
    """Compute a file-relative href for use inside a <details> display block."""
    m = _CODE_REF_RE.match(link)
    if m:
        target = config.root / m.group("file")
        rel = os.path.relpath(str(target), str(current_dir)).replace("\\", "/")
        return f"{rel}#{m.group('anchor')}"
    target_file = req_file_map.get(link)
    if target_file:
        target = config.root / target_file
        return os.path.relpath(str(target), str(current_dir)).replace("\\", "/")
    return link


def _display_text(link: str) -> str:
    """Human-readable label for a link entry in the <details> block."""
    m = _CODE_REF_RE.match(link)
    if m:
        anchor = m.group("anchor")
        filename = Path(m.group("file")).name
        if _LINENO_RE.match(anchor):
            return f"{filename}:{anchor[1:]}"  # chain_of_trust.py:23
        return anchor                           # symbol name
    return link


def _render_links_block(
    uplinks: list[str],
    downlinks: list[str],
    current_dir: Path,
    config,
    req_file_map: dict[str, str],
) -> str:
    """Regenerate the full <!-- mdr:links --> + <details> + <!-- /mdr:links --> block."""
    total = len(uplinks) + len(downlinks)

    yaml_lines: list[str] = []
    if uplinks:
        yaml_lines.append("uplinks:")
        for u in uplinks:
            yaml_lines.append(f"  - {u}")
    if downlinks:
        yaml_lines.append("downlinks:")
        for d in downlinks:
            yaml_lines.append(f"  - {d}")

    body: list[str] = [""]  # blank line after <summary>
    if uplinks:
        body.append("**Up:**")
        for u in uplinks:
            body.append(f"- [{u}]({_rel_href(u, current_dir, config, req_file_map)})")
        body.append("")
    if downlinks:
        body.append("**Down:**")
        for d in downlinks:
            body.append(f"- [{_display_text(d)}]({_rel_href(d, current_dir, config, req_file_map)})")
        body.append("")

    return (
        f"<!-- mdr:links\n{chr(10).join(yaml_lines)}\n-->\n"
        f"<details>\n"
        f"<summary>Links ({total})</summary>\n"
        f"{chr(10).join(body)}\n"
        f"</details>\n"
        f"<!-- /mdr:links -->"
    )


def _update_links_in_file(
    md_path: Path, config, req_file_map: dict[str, str]
) -> bool:
    """Resolve #symbol anchors to #L<n> in one file. Returns True if the file changed."""
    text = md_path.read_text(encoding="utf-8")
    current_dir = md_path.parent
    repo_key = md_path.resolve().relative_to(config.root.resolve()).as_posix()

    yaml_ids: list[tuple[int, str]] = []
    for m in _YAML_BLOCK_RE.finditer(text):
        try:
            data = yaml.safe_load(m.group(1))
            if isinstance(data, dict) and "id" in data:
                yaml_ids.append((m.end(), str(data["id"])))
        except yaml.YAMLError:
            pass

    updated = text
    offset = 0
    file_changed = False

    for m in _LINKS_OPEN_RE.finditer(text):
        req_id = None
        for end_pos, rid in yaml_ids:
            if end_pos <= m.start():
                req_id = rid
        if req_id is None:
            continue

        try:
            links = yaml.safe_load(m.group("yaml")) or {}
        except yaml.YAMLError:
            continue
        if not isinstance(links, dict):
            continue

        uplinks: list[str] = links.get("uplinks") or []
        downlinks: list[str] = links.get("downlinks") or []

        resolved: list[str] = []
        any_resolved = False
        for link in downlinks:
            cm = _CODE_REF_RE.match(link)
            if cm and not _LINENO_RE.match(cm.group("anchor")):
                lineno = _find_annotation_line(
                    config.root / cm.group("file"), req_id, cm.group("anchor"), config
                )
                if lineno is not None:
                    new_link = f"{cm.group('file')}#L{lineno}"
                    console.print(
                        f"  [cyan]{req_id}[/]  {link} → [green]#L{lineno}[/]"
                    )
                    link = new_link
                    any_resolved = True
            resolved.append(link)

        # A "minimal" block (no <details> + closing marker yet) always needs
        # its display generated, even if every anchor was already resolved.
        # A "full" block only needs rewriting when resolution changed something.
        tail_match = _LINKS_TAIL_RE.match(text, m.end())
        is_minimal = tail_match is None
        if not is_minimal and not any_resolved:
            continue

        block_end = tail_match.end() if tail_match else m.end()
        new_block = _render_links_block(uplinks, resolved, current_dir, config, req_file_map)
        start = m.start() + offset
        end = block_end + offset
        updated = updated[:start] + new_block + updated[end:]
        offset += len(new_block) - (block_end - m.start())
        file_changed = True

    if file_changed:
        md_path.write_text(updated, encoding="utf-8")
        console.print(f"[bold]{repo_key}[/]")

    return file_changed


# ---------------------------------------------------------------------------
# Shared filter helper
# ---------------------------------------------------------------------------

def _apply_filters(
    reqs: list[dict],
    filter_state: str | None = None,
    req_only: bool = True,
) -> list[dict]:
    if req_only:
        reqs = [r for r in reqs if r.get("Requirement", True)]
    if filter_state:
        reqs = [r for r in reqs if r.get("RequirementState") == filter_state]
    return reqs

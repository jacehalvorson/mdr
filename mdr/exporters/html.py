"""
Built-in HTML exporter: renders the requirement graph as a single,
self-contained, offline-viewable HTML report (no CDN dependencies — all
CSS/JS is inlined so the file can be archived, emailed, or opened straight
from disk).
"""
from __future__ import annotations

import html as html_escape
import re
import time
from pathlib import Path
from typing import Any

import mistune
from jinja2 import Environment, FileSystemLoader

from ..schema import MdrConfig

TEMPLATE_DIR = Path(__file__).parent / "templates"
TEMPLATE_NAME = "report.html.jinja"

_CODE_REF_RE = re.compile(r"^(?P<file>.+?)#(?P<anchor>.+)$")
_LINENO_RE = re.compile(r"^L(?P<line>\d+)$")

_STATE_ORDER = ["Draft", "ReadyForReview", "ReviewComplete", "Accepted"]

_markdown = mistune.create_markdown(escape=True, plugins=["table", "strikethrough"])


def export(
    graph: dict,
    config: MdrConfig,
    output_dir: Path,
    *,
    filename: str = "report.html",
    title: str | None = None,
    theme: str = "auto",
    repo_url: str | None = None,
    **_kwargs: Any,
) -> None:
    """
    Render *graph* (already filtered by the caller, if filtering was
    requested) as an HTML report at output_dir/filename.

    theme: "light", "dark", or "auto" (follow the viewer's OS preference,
    with a manual toggle that overrides it — see the template's script).
    repo_url: optional base URL (e.g. https://github.com/org/repo/blob/main)
    used to turn code downlinks into clickable links to the source line.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    context = _build_context(graph, config, title=title, theme=theme, repo_url=repo_url)

    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=True)
    template = env.get_template(TEMPLATE_NAME)
    rendered = template.render(**context)

    (output_dir / filename).write_text(rendered, encoding="utf-8")


def _build_context(
    graph: dict,
    config: MdrConfig,
    *,
    title: str | None,
    theme: str,
    repo_url: str | None,
) -> dict:
    requirements: list[dict] = graph.get("requirements", [])
    by_id = {r["id"]: r for r in requirements}

    documents = _group_by_document(requirements, by_id, repo_url)

    states_present = sorted(
        {r.get("RequirementState") for r in requirements if r.get("RequirementState")},
        key=lambda s: (_STATE_ORDER.index(s) if s in _STATE_ORDER else len(_STATE_ORDER), s),
    )

    state_counts: dict[str, int] = {}
    for r in requirements:
        state = r.get("RequirementState") or "(none)"
        state_counts[state] = state_counts.get(state, 0) + 1

    return {
        "title": title or "MDR Requirements Report",
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "theme": theme if theme in ("light", "dark", "auto") else "auto",
        "documents": documents,
        "states_present": states_present,
        "state_counts": state_counts,
        "stats": {
            "total": len(requirements),
            "documents": len(documents),
            "edges": len(graph.get("edges", [])),
            "code_annotations": len(graph.get("annotation_refs", [])),
        },
    }


def _group_by_document(requirements: list[dict], by_id: dict, repo_url: str | None) -> list[dict]:
    order: list[str] = []
    by_file: dict[str, list[dict]] = {}
    for req in requirements:
        file = req["file"]
        if file not in by_file:
            by_file[file] = []
            order.append(file)
        by_file[file].append(_render_requirement(req, by_id, repo_url))

    return [
        {
            "file": file,
            "slug": _slugify(file),
            "display_name": _display_name(file),
            "requirements": by_file[file],
        }
        for file in order
    ]


def _display_name(file: str) -> str:
    stem = Path(file).stem
    return stem.replace("_", " ").replace("-", " ")


def _slugify(file: str) -> str:
    return "doc-" + re.sub(r"[^a-zA-Z0-9]+", "-", file).strip("-").lower()


def _render_requirement(req: dict, by_id: dict, repo_url: str | None) -> dict:
    uplinks = [_resolve_requirement_link(rid, by_id) for rid in (req.get("uplinks") or [])]
    downlink_reqs = []
    downlink_code = []
    for target in req.get("downlinks") or []:
        m = _CODE_REF_RE.match(target)
        if m:
            downlink_code.append(_resolve_code_link(m, repo_url))
        else:
            downlink_reqs.append(_resolve_requirement_link(target, by_id))

    return {
        "id": req["id"],
        "title": req.get("title") or req["id"],
        "state": req.get("RequirementState"),
        "file": req["file"],
        "line": req.get("line"),
        "body_html": _markdown(req.get("body") or ""),
        "uplinks": uplinks,
        "downlink_reqs": downlink_reqs,
        "downlink_code": downlink_code,
        "custom_fields": req.get("custom_fields") or {},
    }


def _resolve_requirement_link(req_id: str, by_id: dict) -> dict:
    target = by_id.get(req_id)
    return {
        "id": req_id,
        "title": target.get("title") if target else None,
        "resolved": target is not None,
    }


def _resolve_code_link(match: re.Match, repo_url: str | None) -> dict:
    file = match.group("file")
    anchor = match.group("anchor")
    lineno_match = _LINENO_RE.match(anchor)
    line = lineno_match.group("line") if lineno_match else None
    label = f"{Path(file).name}:{line}" if line else f"{Path(file).name}#{anchor}"

    url = None
    if repo_url:
        base = repo_url.rstrip("/")
        url = f"{base}/{file}" + (f"#L{line}" if line else "")

    return {"file": file, "line": line, "label": label, "url": url}


# Re-exported for callers that only need to escape user-supplied strings
# (e.g. the CLI, when constructing the file:// URL to open).
escape = html_escape.escape

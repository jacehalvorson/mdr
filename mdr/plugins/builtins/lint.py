"""
Built-in lint rules.  Each rule is a function that receives the graph dict
and the MdrConfig and returns a (possibly empty) list of LintErrors.

All built-in rules are collected in RULES and run together by the CLI.
Third-party plugins follow the same signature and are appended at runtime.
"""
from __future__ import annotations

import re

from ..._types import LintError
from ...schema import MdrConfig
from ...graph import index_by_id

_CODE_REF_RE = re.compile(r"^(?P<file>.+?)#(?P<anchor>.+)$")
_LINENO_RE = re.compile(r"^L(?P<num>\d+)$")


# ---------------------------------------------------------------------------
# Rule: duplicate IDs
# ---------------------------------------------------------------------------

def check_duplicate_ids(graph: dict, config: MdrConfig) -> list[LintError]:
    seen: dict[str, list[str]] = {}
    for req in graph["requirements"]:
        seen.setdefault(req["id"], []).append(req["file"])

    errors: list[LintError] = []
    for req_id, files in seen.items():
        if len(files) > 1:
            errors.append(LintError(
                rule="duplicate-id",
                severity="error",
                message=f"ID '{req_id}' defined in multiple files: {', '.join(files)}",
                req_id=req_id,
            ))
    return errors


# ---------------------------------------------------------------------------
# Rule: broken uplinks/downlinks (reference a non-existent ID)
# ---------------------------------------------------------------------------

def check_broken_links(graph: dict, config: MdrConfig) -> list[LintError]:
    all_ids = {r["id"] for r in graph["requirements"]}
    errors: list[LintError] = []
    for req in graph["requirements"]:
        for target in req.get("uplinks") or []:
            if target not in all_ids:
                errors.append(LintError(
                    rule="broken-uplink",
                    severity="error",
                    message=f"'{req['id']}' uplinks to '{target}' which does not exist",
                    req_id=req["id"],
                    file=req["file"],
                    line=req["line"],
                ))
        for target in req.get("downlinks") or []:
            if "#" in target:
                # Code reference — check the file exists instead
                file_part = target.split("#")[0]
                if not (config.root / file_part).exists():
                    errors.append(LintError(
                        rule="broken-downlink",
                        severity="warning",
                        message=f"'{req['id']}' downlinks to '{target}' but '{file_part}' does not exist",
                        req_id=req["id"],
                        file=req["file"],
                        line=req["line"],
                    ))
            elif target not in all_ids:
                errors.append(LintError(
                    rule="broken-downlink",
                    severity="error",
                    message=f"'{req['id']}' downlinks to '{target}' which does not exist",
                    req_id=req["id"],
                    file=req["file"],
                    line=req["line"],
                ))
    return errors


# ---------------------------------------------------------------------------
# Rule: inconsistent explicit uplinks/downlinks
# If A explicitly uplinks to B, and B has explicit downlinks that don't
# include A, that is a contradiction.
# ---------------------------------------------------------------------------

def check_link_consistency(graph: dict, config: MdrConfig) -> list[LintError]:
    by_id = index_by_id(graph)
    errors: list[LintError] = []

    for req in graph["requirements"]:
        req_id = req["id"]

        for target_id in req.get("uplinks") or []:
            target = by_id.get(target_id)
            if not target:
                continue
            explicit_downlinks = target.get("downlinks") or []
            if explicit_downlinks and req_id not in explicit_downlinks:
                errors.append(LintError(
                    rule="inconsistent-links",
                    severity="warning",
                    message=(
                        f"'{req_id}' uplinks to '{target_id}', but '{target_id}' "
                        f"has explicit downlinks that do not include '{req_id}'"
                    ),
                    req_id=req_id,
                    file=req["file"],
                    line=req["line"],
                ))

        for target_id in req.get("downlinks") or []:
            if "#" in target_id:
                continue  # code refs have no reciprocal requirement entry
            target = by_id.get(target_id)
            if not target:
                continue
            explicit_uplinks = target.get("uplinks") or []
            if explicit_uplinks and req_id not in explicit_uplinks:
                errors.append(LintError(
                    rule="inconsistent-links",
                    severity="warning",
                    message=(
                        f"'{req_id}' downlinks to '{target_id}', but '{target_id}' "
                        f"has explicit uplinks that do not include '{req_id}'"
                    ),
                    req_id=req_id,
                    file=req["file"],
                    line=req["line"],
                ))
    return errors


# ---------------------------------------------------------------------------
# Rule: stale #L<n> code downlinks (line drifted since `mdr update` resolved it)
#
# `check_broken_links` above only confirms that the *file* a code downlink
# points at still exists — it says nothing about whether the *line* is still
# right. `mdr update` freezes a #symbol anchor into #L<n> the moment it
# resolves it, and never re-checks that snapshot on later runs unless the
# annotation moved to a line it can uniquely re-locate (see cli.py's
# `_update_links_in_file`). Without this rule, a line number that drifted out
# from under an edit — or that could not be auto-healed because the same
# requirement is annotated on more than one line in that file — passes both
# `mdr update` and `mdr lint` silently forever.
# ---------------------------------------------------------------------------

def check_stale_line_refs(graph: dict, config: MdrConfig) -> list[LintError]:
    annotated: set[tuple[str, int, str]] = {
        (a["file"], a["line"], a["req_id"]) for a in graph.get("annotation_refs", [])
    }
    errors: list[LintError] = []
    for req in graph["requirements"]:
        req_id = req["id"]
        for target in req.get("downlinks") or []:
            m = _CODE_REF_RE.match(target)
            if not m:
                continue
            lm = _LINENO_RE.match(m.group("anchor"))
            if not lm:
                continue  # #symbol form — not yet resolved, nothing to drift
            file_part = m.group("file")
            if not (config.root / file_part).exists():
                continue  # already reported by check_broken_links
            lineno = int(lm.group("num"))
            if (file_part, lineno, req_id) not in annotated:
                errors.append(LintError(
                    rule="stale-downlink",
                    severity="error",
                    message=(
                        f"'{req_id}' downlinks to '{target}', but no "
                        f"'{config.annotation_marker}: {req_id}' annotation was found "
                        f"at {file_part}:{lineno} — the line has likely drifted; run `mdr update`"
                    ),
                    req_id=req_id,
                    file=req["file"],
                    line=req["line"],
                ))
    return errors


# ---------------------------------------------------------------------------
# Rule: circular uplinks
# ---------------------------------------------------------------------------

def check_circular_links(graph: dict, config: MdrConfig) -> list[LintError]:
    adj: dict[str, list[str]] = {
        req["id"]: list(req.get("uplinks") or [])
        for req in graph["requirements"]
    }

    errors: list[LintError] = []
    visited: set[str] = set()
    rec_stack: set[str] = set()

    def dfs(node: str, path: list[str]) -> None:
        visited.add(node)
        rec_stack.add(node)
        for neighbour in adj.get(node, []):
            if neighbour not in visited:
                dfs(neighbour, path + [neighbour])
            elif neighbour in rec_stack:
                cycle = " → ".join(path + [neighbour])
                errors.append(LintError(
                    rule="circular-link",
                    severity="error",
                    message=f"Circular uplink detected: {cycle}",
                    req_id=node,
                ))
        rec_stack.discard(node)

    for req_id in list(adj):
        if req_id not in visited:
            dfs(req_id, [req_id])

    return errors


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

RULES = [
    check_duplicate_ids,
    check_broken_links,
    check_stale_line_refs,
    check_link_consistency,
    check_circular_links,
]


def run(graph: dict, config: MdrConfig) -> list[LintError]:
    errors: list[LintError] = []
    for rule_fn in RULES:
        errors.extend(rule_fn(graph, config))
    return errors

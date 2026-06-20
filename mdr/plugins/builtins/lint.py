"""
Built-in lint rules.  Each rule is a function that receives the graph dict
and the MdrConfig and returns a (possibly empty) list of LintErrors.

All built-in rules are collected in RULES and run together by the CLI.
Third-party plugins follow the same signature and are appended at runtime.
"""
from __future__ import annotations

from ..._types import LintError
from ...schema import MdrConfig
from ...graph import index_by_id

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
# Rule: required fields per type
# ---------------------------------------------------------------------------

def check_required_fields(graph: dict, config: MdrConfig) -> list[LintError]:
    errors: list[LintError] = []
    for req in graph["requirements"]:
        type_cfg = config.types.get(req.get("type") or "")
        if not type_cfg:
            continue
        for field in type_cfg.required:
            value = req.get(field) or req.get("custom_fields", {}).get(field)
            if not value:
                errors.append(LintError(
                    rule="missing-required-field",
                    severity="error",
                    message=f"'{req['id']}' is missing required field '{field}' (type: {req['type']})",
                    req_id=req["id"],
                    file=req["file"],
                    line=req["line"],
                ))
    return errors


# ---------------------------------------------------------------------------
# Rule: allowed status values
# ---------------------------------------------------------------------------

def check_status_values(graph: dict, config: MdrConfig) -> list[LintError]:
    errors: list[LintError] = []
    for req in graph["requirements"]:
        type_cfg = config.types.get(req.get("type") or "")
        if not type_cfg or not type_cfg.allowed_status:
            continue
        status = req.get("status")
        if status and status not in type_cfg.allowed_status:
            errors.append(LintError(
                rule="invalid-status",
                severity="error",
                message=(
                    f"'{req['id']}' has status '{status}' which is not allowed "
                    f"for type '{req['type']}'. Allowed: {type_cfg.allowed_status}"
                ),
                req_id=req["id"],
                file=req["file"],
                line=req["line"],
            ))
    return errors


# ---------------------------------------------------------------------------
# Rule: broken links (references a non-existent ID)
# ---------------------------------------------------------------------------

def check_broken_links(graph: dict, config: MdrConfig) -> list[LintError]:
    all_ids = {r["id"] for r in graph["requirements"]}
    errors: list[LintError] = []
    for req in graph["requirements"]:
        for target in req.get("links") or []:
            if target not in all_ids:
                errors.append(LintError(
                    rule="broken-link",
                    severity="error",
                    message=f"'{req['id']}' links to '{target}' which does not exist",
                    req_id=req["id"],
                    file=req["file"],
                    line=req["line"],
                ))
    return errors


# ---------------------------------------------------------------------------
# Rule: must-link-to type constraint
# ---------------------------------------------------------------------------

def check_must_link_to(graph: dict, config: MdrConfig) -> list[LintError]:
    by_id = index_by_id(graph)
    errors: list[LintError] = []
    for req in graph["requirements"]:
        type_cfg = config.types.get(req.get("type") or "")
        if not type_cfg or not type_cfg.must_link_to:
            continue
        links = req.get("links") or []
        if not links:
            errors.append(LintError(
                rule="missing-upward-link",
                severity="error",
                message=(
                    f"'{req['id']}' (type: {req['type']}) must link to a "
                    f"{type_cfg.must_link_to} requirement but has no links"
                ),
                req_id=req["id"],
                file=req["file"],
                line=req["line"],
            ))
            continue
        allowed_parent_types = set(type_cfg.must_link_to)
        for target_id in links:
            target = by_id.get(target_id)
            if target and target.get("type") not in allowed_parent_types:
                errors.append(LintError(
                    rule="wrong-link-type",
                    severity="error",
                    message=(
                        f"'{req['id']}' links to '{target_id}' (type: {target.get('type')}), "
                        f"but must link to one of: {type_cfg.must_link_to}"
                    ),
                    req_id=req["id"],
                    file=req["file"],
                    line=req["line"],
                ))
    return errors


# ---------------------------------------------------------------------------
# Rule: orphan requirements (LLR with no upward link, unconfigured fallback)
# ---------------------------------------------------------------------------

def check_orphans(graph: dict, config: MdrConfig) -> list[LintError]:
    """
    Warn on requirements whose type is not recognised in mdr.yaml at all.
    Known root types (e.g. HLR) intentionally have no upward links and are
    not warned about here; check_must_link_to covers the downward direction.
    """
    if not config.types:
        return []
    errors: list[LintError] = []
    for req in graph["requirements"]:
        req_type = req.get("type") or ""
        if req_type not in config.types:
            errors.append(LintError(
                rule="unknown-type",
                severity="warning",
                message=f"'{req['id']}' has unknown type '{req_type}' (not in mdr.yaml)",
                req_id=req["id"],
                file=req["file"],
                line=req["line"],
            ))
    return errors


# ---------------------------------------------------------------------------
# Rule: circular dependencies
# ---------------------------------------------------------------------------

def check_circular_links(graph: dict, config: MdrConfig) -> list[LintError]:
    adj: dict[str, list[str]] = {}
    for req in graph["requirements"]:
        adj[req["id"]] = list(req.get("links") or [])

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
                    message=f"Circular link detected: {cycle}",
                    req_id=node,
                ))

        rec_stack.discard(node)

    for req_id in list(adj):
        if req_id not in visited:
            dfs(req_id, [req_id])

    return errors


# ---------------------------------------------------------------------------
# Rule: implements references that point to non-existent files
# ---------------------------------------------------------------------------

def check_broken_implements(graph: dict, config: MdrConfig) -> list[LintError]:
    from pathlib import Path
    errors: list[LintError] = []
    for req in graph["requirements"]:
        for impl in req.get("implements") or []:
            file_part = impl.split("#")[0]
            abs_path = config.root / file_part
            if not abs_path.exists():
                errors.append(LintError(
                    rule="broken-implements",
                    severity="warning",
                    message=f"'{req['id']}' implements '{impl}' but '{file_part}' does not exist",
                    req_id=req["id"],
                    file=req["file"],
                    line=req["line"],
                ))
    return errors


# ---------------------------------------------------------------------------
# Registry — ordered list of all built-in rules
# ---------------------------------------------------------------------------

RULES = [
    check_duplicate_ids,
    check_required_fields,
    check_status_values,
    check_broken_links,
    check_must_link_to,
    check_orphans,
    check_circular_links,
    check_broken_implements,
]


def run(graph: dict, config: MdrConfig) -> list[LintError]:
    """Run all built-in rules and return the combined error list."""
    errors: list[LintError] = []
    for rule_fn in RULES:
        errors.extend(rule_fn(graph, config))
    return errors

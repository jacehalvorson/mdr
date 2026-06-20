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


def _requirements_only(graph: dict) -> list[dict]:
    """Return only blocks where Requirement is true."""
    return [r for r in graph["requirements"] if r.get("Requirement", True)]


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
# Rule: RequirementState present and valid on all Requirement: true blocks
# ---------------------------------------------------------------------------

def check_requirement_state(graph: dict, config: MdrConfig) -> list[LintError]:
    errors: list[LintError] = []
    for req in _requirements_only(graph):
        state = req.get("RequirementState")
        if not state:
            errors.append(LintError(
                rule="missing-requirement-state",
                severity="error",
                message=f"'{req['id']}' is missing RequirementState",
                req_id=req["id"],
                file=req["file"],
                line=req["line"],
            ))
        elif config.requirement_states and state not in config.requirement_states:
            errors.append(LintError(
                rule="invalid-requirement-state",
                severity="error",
                message=(
                    f"'{req['id']}' has RequirementState '{state}' which is not allowed. "
                    f"Allowed: {config.requirement_states}"
                ),
                req_id=req["id"],
                file=req["file"],
                line=req["line"],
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
    check_requirement_state,
    check_broken_links,
    check_link_consistency,
    check_circular_links,
]


def run(graph: dict, config: MdrConfig) -> list[LintError]:
    errors: list[LintError] = []
    for rule_fn in RULES:
        errors.extend(rule_fn(graph, config))
    return errors

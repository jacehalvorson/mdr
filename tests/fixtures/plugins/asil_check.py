"""A fixture lint plugin used by tests/test_plugins.py — flags requirements missing a custom `asil` field."""
from mdr._types import LintError


def run(graph, config):
    errors = []
    for req in graph["requirements"]:
        if req.get("Requirement") and not req.get("custom_fields", {}).get("asil"):
            errors.append(LintError(
                rule="missing-asil",
                severity="error",
                message=f"'{req['id']}' is missing a valid ASIL rating",
                req_id=req["id"],
                file=req["file"],
                line=req["line"],
            ))
    return errors

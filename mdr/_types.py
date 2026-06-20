"""Shared lightweight types used across mdr modules."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


Severity = Literal["error", "warning", "info"]


@dataclass
class LintError:
    rule: str           # stable machine-readable rule name, e.g. "missing-required-field"
    severity: Severity
    message: str
    req_id: str | None = None   # which requirement triggered this, if known
    file: str | None = None     # repo-relative file path
    line: int | None = None     # 1-based line number, if known

    def to_dict(self) -> dict:
        return {
            "rule": self.rule,
            "severity": self.severity,
            "message": self.message,
            "req_id": self.req_id,
            "file": self.file,
            "line": self.line,
        }

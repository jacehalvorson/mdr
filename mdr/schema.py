"""
Loads and validates mdr.yaml project configuration.
"""
from __future__ import annotations

import importlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import yaml

DEFAULT_ID_PATTERN = r"[A-Z][A-Z0-9]+-\d+"
DEFAULT_ANNOTATION_MARKER = "@mdr"
DEFAULT_REQUIREMENT_STATES = ["Draft", "ReadyForReview", "ReviewComplete", "Accepted"]
CONFIG_FILENAME = "mdr.yaml"


@dataclass
class MdrConfig:
    root: Path
    id_pattern: str = DEFAULT_ID_PATTERN
    annotation_marker: str = DEFAULT_ANNOTATION_MARKER
    requirement_states: list[str] = field(default_factory=lambda: list(DEFAULT_REQUIREMENT_STATES))
    relationships: list[str] = field(default_factory=lambda: ["uplinks", "downlinks"])
    lint_plugins: list[str] = field(default_factory=list)
    export_plugins: list[str] = field(default_factory=list)
    hooks: dict[str, str] = field(default_factory=dict)
    req_dirs: list[str] = field(default_factory=lambda: ["."])

    @property
    def id_regex(self) -> re.Pattern:
        return re.compile(self.id_pattern)

    def load_lint_plugins(self) -> list[Callable]:
        return [_import_dotted(dotted) for dotted in self.lint_plugins]

    def load_export_plugins(self) -> list[Callable]:
        return [_import_dotted(dotted) for dotted in self.export_plugins]


def _import_dotted(dotted: str) -> Callable:
    """Import 'pkg.module.attr' and return the attr (used for lint_plugins/export_plugins)."""
    module_path, _, attr = dotted.rpartition(".")
    module = importlib.import_module(module_path)
    return getattr(module, attr)


def find_config_root(start: Path) -> Path:
    """Walk up from start until mdr.yaml is found, or return start."""
    current = start.resolve()
    for parent in [current, *current.parents]:
        if (parent / CONFIG_FILENAME).exists():
            return parent
    return start.resolve()


def load_config(start: Path | None = None) -> MdrConfig:
    root = find_config_root(start or Path.cwd())
    config_path = root / CONFIG_FILENAME

    if not config_path.exists():
        return MdrConfig(root=root)

    raw: dict = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    return MdrConfig(
        root=root,
        id_pattern=raw.get("id_pattern", DEFAULT_ID_PATTERN),
        annotation_marker=raw.get("annotation_marker", DEFAULT_ANNOTATION_MARKER),
        requirement_states=raw.get("requirement_states", list(DEFAULT_REQUIREMENT_STATES)),
        relationships=raw.get("relationships", ["uplinks", "downlinks"]),
        lint_plugins=raw.get("lint_plugins", []),
        export_plugins=raw.get("export_plugins", []),
        hooks=raw.get("hooks", {}),
        req_dirs=raw.get("req_dirs", ["."]),
    )

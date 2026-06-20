"""
Loads and validates mdr.yaml project configuration.
"""
from __future__ import annotations

import importlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml

DEFAULT_ID_PATTERN = r"[A-Z][A-Z0-9]+-\d+"
DEFAULT_ANNOTATION_MARKER = "@mdr"
CONFIG_FILENAME = "mdr.yaml"


@dataclass
class TypeConfig:
    name: str
    required: list[str] = field(default_factory=list)
    allowed_status: list[str] = field(default_factory=list)
    must_link_to: list[str] = field(default_factory=list)
    custom_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class MdrConfig:
    root: Path
    id_pattern: str = DEFAULT_ID_PATTERN
    annotation_marker: str = DEFAULT_ANNOTATION_MARKER
    types: dict[str, TypeConfig] = field(default_factory=dict)
    relationships: list[str] = field(default_factory=lambda: ["links"])
    lint_plugins: list[str] = field(default_factory=list)
    export_plugins: list[str] = field(default_factory=list)
    hooks: dict[str, str] = field(default_factory=dict)
    req_dirs: list[str] = field(default_factory=lambda: ["."])

    @property
    def id_regex(self) -> re.Pattern:
        return re.compile(self.id_pattern)

    def load_lint_plugins(self) -> list[Callable]:
        plugins = []
        for dotted in self.lint_plugins:
            module_path, _, attr = dotted.rpartition(".")
            module = importlib.import_module(module_path)
            plugins.append(getattr(module, attr))
        return plugins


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

    types: dict[str, TypeConfig] = {}
    for type_name, type_raw in (raw.get("types") or {}).items():
        types[type_name] = TypeConfig(
            name=type_name,
            required=type_raw.get("required", []),
            allowed_status=type_raw.get("allowed_status", []),
            must_link_to=type_raw.get("must_link_to", []),
            custom_fields=type_raw.get("custom_fields", {}),
        )

    return MdrConfig(
        root=root,
        id_pattern=raw.get("id_pattern", DEFAULT_ID_PATTERN),
        annotation_marker=raw.get("annotation_marker", DEFAULT_ANNOTATION_MARKER),
        types=types,
        relationships=raw.get("relationships", ["links"]),
        lint_plugins=raw.get("lint_plugins", []),
        export_plugins=raw.get("export_plugins", []),
        hooks=raw.get("hooks", {}),
        req_dirs=raw.get("req_dirs", ["."]),
    )

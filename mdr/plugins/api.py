"""
Plugin interface contracts for MDR.

A lint plugin is any callable with the signature:
    def run(graph: dict, config: MdrConfig) -> list[LintError]

An export plugin is any callable with the signature:
    def run(graph: dict, config: MdrConfig, output_dir: Path, **kwargs) -> None

Plugins are discovered via dotted import paths in mdr.yaml:
    lint_plugins:
      - my_package.mdr_plugins.asil_check.run
    export_plugins:
      - my_package.mdr_plugins.confluence_sync.run

The Protocol classes below are the source of truth for these signatures.
Third-party plugins should satisfy them (duck-typing — no need to subclass).
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from .._types import LintError  # noqa: F401 — re-exported for plugin authors


@runtime_checkable
class LintPlugin(Protocol):
    def __call__(self, graph: dict, config: object) -> list[LintError]:
        ...


@runtime_checkable
class ExportPlugin(Protocol):
    def __call__(self, graph: dict, config: object, output_dir: Path, **kwargs) -> None:
        ...

"""Shared pytest fixtures for the MDR test suite."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from mdr.schema import MdrConfig, load_config

FIXTURES_DIR = Path(__file__).parent / "fixtures"

DEFAULT_ID_PATTERN = r"[A-Z][A-Z0-9]*(?:-[A-Z]+)*-\d+"


@pytest.fixture
def project(tmp_path: Path):
    """
    Return a helper for building a throwaway MDR project under tmp_path.

    Usage:
        root = project.write({
            "mdr.yaml": "req_dirs:\\n  - requirements\\n",
            "requirements/foo.md": "...",
        })
    """

    class _ProjectBuilder:
        def __init__(self, root: Path):
            self.root = root

        def write(self, files: dict[str, str]) -> Path:
            for rel_path, content in files.items():
                path = self.root / rel_path
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            return self.root

        def write_default_config(self, **overrides: str) -> Path:
            lines = [
                # Single-quoted YAML scalar: backslashes are literal, no escaping needed.
                f"id_pattern: '{DEFAULT_ID_PATTERN}'",
                'annotation_marker: "@mdr"',
                "req_dirs:",
                "  - requirements",
            ]
            for key, value in overrides.items():
                lines.append(f"{key}: {value}")
            return self.write({"mdr.yaml": "\n".join(lines) + "\n"})

        def config(self) -> MdrConfig:
            return load_config(self.root)

    return _ProjectBuilder(tmp_path)


@pytest.fixture
def boot_dataloader(tmp_path: Path) -> Path:
    """
    A fresh, writable copy of the boot/dataloader golden fixture tree.

    Copied per-test so tests that mutate files (mdr update, cache writes)
    never touch the checked-in fixture or interfere with each other.
    """
    dest = tmp_path / "boot_dataloader"
    shutil.copytree(FIXTURES_DIR / "boot_dataloader", dest)
    return dest

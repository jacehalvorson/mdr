"""
Parses .md files into Requirement objects.

Detection rule: a fenced ```yaml block whose contents deserialize to a dict
containing an 'id' key whose value matches the project's id_pattern.

A single .md file can contain any number of requirements.  Each requirement
"owns" the Markdown prose between its yaml block and the next requirement
heading (or end of file).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .schema import MdrConfig

# Matches ```yaml ... ``` fenced blocks (non-greedy, DOTALL)
_FENCE_RE = re.compile(
    r"```yaml\n(.*?)```",
    re.DOTALL,
)

# Matches Markdown headings  (# through ######)
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+)$", re.MULTILINE)

# Matches ![alt](src) image references
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")

# --- <!-- mdr:links --> block detection -------------------------------------
#
# A block may be "minimal" (just the machine-readable opening comment,
# hand-authored and not yet expanded by `mdr update`) or "full" (the opening
# comment immediately followed by a previously generated <details> display
# and closing marker). find_links_block() below is the single source of
# truth for recognizing both forms — it is used both here (to read
# uplinks/downlinks into the graph) and by mdr/cli.py's `mdr update` (to
# resolve anchors and expand a minimal block into full form). Keeping this
# logic in one place avoids the two call sites' regexes drifting apart.
_LINKS_OPEN_RE = re.compile(r"<!-- mdr:links\n(?P<yaml>.*?)-->", re.DOTALL)
_LINKS_TAIL_RE = re.compile(r"\n<details>.*?</details>\n<!-- /mdr:links -->", re.DOTALL)


@dataclass
class LinksBlockMatch:
    uplinks: list[str]
    downlinks: list[str]
    start: int          # start index of the whole block (opening comment)
    end: int             # end index — past the tail if present, else past the opening comment
    is_minimal: bool    # True if no <details> + closing marker followed the opening comment


def find_links_block(text: str, pos: int = 0) -> LinksBlockMatch | None:
    """Find the next <!-- mdr:links --> block in *text* at or after *pos*."""
    m = _LINKS_OPEN_RE.search(text, pos)
    if not m:
        return None

    try:
        data = yaml.safe_load(m.group("yaml")) or {}
    except yaml.YAMLError:
        data = {}
    if not isinstance(data, dict):
        data = {}

    uplinks = [str(u) for u in (data.get("uplinks") or [])]
    downlinks = [str(d) for d in (data.get("downlinks") or [])]

    tail_match = _LINKS_TAIL_RE.match(text, m.end())
    block_end = tail_match.end() if tail_match else m.end()

    return LinksBlockMatch(
        uplinks=uplinks,
        downlinks=downlinks,
        start=m.start(),
        end=block_end,
        is_minimal=tail_match is None,
    )


def find_all_links_blocks(text: str) -> list[LinksBlockMatch]:
    """Find every <!-- mdr:links --> block in *text*, left to right."""
    blocks: list[LinksBlockMatch] = []
    pos = 0
    while True:
        match = find_links_block(text, pos)
        if match is None:
            break
        blocks.append(match)
        pos = match.end
    return blocks


@dataclass
class Asset:
    alt: str
    src_original: str
    src_repo: str  # relative to repo root


@dataclass
class Requirement:
    id: str
    file: str          # repo-relative path
    line: int          # 1-based line where the yaml block opens
    title: str
    body: str          # raw Markdown prose after the yaml block (mdr:links block removed)
    raw_meta: dict[str, Any] = field(default_factory=dict)
    assets: list[Asset] = field(default_factory=list)
    link_uplinks: list[str] = field(default_factory=list)
    link_downlinks: list[str] = field(default_factory=list)

    # Convenience accessors for common fields (may be absent → None / [])
    @property
    def is_requirement(self) -> bool:
        val = self.raw_meta.get("Requirement")
        if val is None:
            return True  # default: treat all blocks with a valid ID as requirements
        return bool(val)

    @property
    def requirement_state(self) -> str | None:
        return self.raw_meta.get("RequirementState")

    @property
    def uplinks(self) -> list[str]:
        return self.link_uplinks

    @property
    def downlinks(self) -> list[str]:
        return self.link_downlinks

    def to_dict(self) -> dict:
        _reserved = {"id", "Requirement", "RequirementState", "uplinks", "downlinks", "title"}
        return {
            "id": self.id,
            "file": self.file,
            "line": self.line,
            "title": self.title,
            "Requirement": self.is_requirement,
            "RequirementState": self.requirement_state,
            "uplinks": self.uplinks,
            "downlinks": self.downlinks,
            "body": self.body,
            "assets": [
                {
                    "alt": a.alt,
                    "src_original": a.src_original,
                    "src_repo": a.src_repo,
                }
                for a in self.assets
            ],
            "custom_fields": {
                k: v for k, v in self.raw_meta.items() if k not in _reserved
            },
        }


def parse_file(path: Path, config: MdrConfig) -> list[Requirement]:
    """Return all requirements found in *path*."""
    text = path.read_text(encoding="utf-8")
    repo_relative = _repo_relative(path, config.root)
    return _extract_requirements(text, repo_relative, path.parent, config)


def _repo_relative(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _extract_requirements(
    text: str,
    file_repo_path: str,
    file_dir: Path,
    config: MdrConfig,
) -> list[Requirement]:
    requirements: list[Requirement] = []
    id_re = config.id_regex

    # Collect all yaml fence matches with their positions
    candidates: list[tuple[int, int, dict]] = []
    for match in _FENCE_RE.finditer(text):
        try:
            meta = yaml.safe_load(match.group(1))
        except yaml.YAMLError:
            continue
        if not isinstance(meta, dict):
            continue
        req_id = meta.get("id", "")
        if not req_id or not id_re.fullmatch(str(req_id)):
            continue
        candidates.append((match.start(), match.end(), meta))

    for i, (block_start, block_end, meta) in enumerate(candidates):
        req_id = str(meta["id"])
        line = text[:block_start].count("\n") + 1

        # Title: nearest heading at or before the yaml block
        title = meta.get("title") or _nearest_heading_before(text, block_start) or req_id

        # Body: text between end of this yaml block and the start of the next
        next_start = candidates[i + 1][0] if i + 1 < len(candidates) else len(text)
        # Trim to the preceding heading of the *next* requirement so prose
        # belonging to the next section is not included.
        body_raw = text[block_end:next_start].strip()
        body = _trim_body_to_next_heading(body_raw) if i + 1 < len(candidates) else body_raw

        uplinks, downlinks, body = _extract_links(body)

        assets = _resolve_assets(body, file_dir, config.root)

        requirements.append(
            Requirement(
                id=req_id,
                file=file_repo_path,
                line=line,
                title=title,
                body=body,
                raw_meta=meta,
                assets=assets,
                link_uplinks=uplinks,
                link_downlinks=downlinks,
            )
        )

    return requirements


def _nearest_heading_before(text: str, pos: int) -> str | None:
    """Return the text of the last Markdown heading before *pos*."""
    last: str | None = None
    for m in _HEADING_RE.finditer(text[:pos]):
        last = m.group(1).strip()
    return last


def _trim_body_to_next_heading(body: str) -> str:
    """
    If the body contains a heading, trim everything from that heading onward
    — it belongs to the next requirement's section.
    """
    m = _HEADING_RE.search(body)
    if m:
        return body[: m.start()].strip()
    return body


def _extract_links(body: str) -> tuple[list[str], list[str], str]:
    """
    Parse the <!-- mdr:links --> block out of *body*.

    Returns (uplinks, downlinks, body_without_links_block). If no block is
    present, returns empty lists and the body unchanged.
    """
    match = find_links_block(body)
    if match is None:
        return [], [], body

    stripped_body = (body[: match.start] + body[match.end:]).strip()
    return match.uplinks, match.downlinks, stripped_body


def _resolve_assets(body: str, file_dir: Path, root: Path) -> list[Asset]:
    assets: list[Asset] = []
    for m in _IMAGE_RE.finditer(body):
        alt, src = m.group(1), m.group(2)
        if src.startswith(("http://", "https://", "data:")):
            src_repo = src
        else:
            abs_path = (file_dir / src).resolve()
            try:
                src_repo = abs_path.relative_to(root.resolve()).as_posix()
            except ValueError:
                src_repo = src
        assets.append(Asset(alt=alt, src_original=src, src_repo=src_repo))
    return assets


def scan_files(config: MdrConfig) -> list[Path]:
    """Return all .md files under the configured req_dirs."""
    found: list[Path] = []
    for rel_dir in config.req_dirs:
        search_root = config.root / rel_dir
        if search_root.is_dir():
            found.extend(sorted(search_root.rglob("*.md")))
        elif search_root.is_file() and search_root.suffix == ".md":
            found.append(search_root)
    # Deduplicate while preserving order
    seen: set[Path] = set()
    unique: list[Path] = []
    for p in found:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            unique.append(p)
    return unique

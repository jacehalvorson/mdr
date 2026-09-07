"""
Builds the requirement graph and manages the content-hash cache.

Cache layout  (.mdr/ at repo root, gitignored):
  .mdr/manifest.json          maps repo-relative file path → sha256 hex
  .mdr/cache/<sha256>.json    per-file parse result (list of requirement dicts)
  .mdr/graph.json             last assembled full graph

Invalidation logic (per invocation):
  1. Stat all .md files — compare mtime against a fast mtime-shadow stored
     alongside the manifest.  If mtime unchanged, skip hashing.
  2. For changed-mtime files, compute sha256 of content.
  3. If hash changed (or no cache entry exists) → reparse file.
  4. If mdr.yaml hash changed → invalidate all per-file cache entries.
  5. Assemble graph.json from all current cache entries.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

from .parser import Requirement, parse_file, scan_files
from .schema import MdrConfig

SCHEMA_VERSION = "1.0"
CACHE_DIR_NAME = ".mdr"

# Regex that matches file.py#symbol_name in implements fields
_IMPL_RE = re.compile(r"^(?P<file>.+?)#(?P<symbol>.+)$")


# ---------------------------------------------------------------------------
# Hashing helpers
# ---------------------------------------------------------------------------

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_sha256(path: Path) -> str:
    return _sha256(path.read_bytes())


# ---------------------------------------------------------------------------
# Cache paths
# ---------------------------------------------------------------------------

def _cache_dir(root: Path) -> Path:
    return root / CACHE_DIR_NAME


def _manifest_path(root: Path) -> Path:
    return _cache_dir(root) / "manifest.json"


def _entry_path(root: Path, sha: str) -> Path:
    return _cache_dir(root) / "cache" / f"{sha}.json"


def _graph_path(root: Path) -> Path:
    return _cache_dir(root) / "graph.json"


# ---------------------------------------------------------------------------
# Manifest  {file_repo_path: {sha: str, mtime: float}}
# ---------------------------------------------------------------------------

def _load_manifest(root: Path) -> dict[str, dict]:
    p = _manifest_path(root)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def _save_manifest(root: Path, manifest: dict[str, dict]) -> None:
    p = _manifest_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Per-file cache entries
# ---------------------------------------------------------------------------

def _load_cache_entry(root: Path, sha: str) -> list[dict] | None:
    p = _entry_path(root, sha)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return None


def _save_cache_entry(root: Path, sha: str, reqs: list[dict]) -> None:
    p = _entry_path(root, sha)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(reqs, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Config-hash invalidation
# ---------------------------------------------------------------------------

def _config_sha(config: MdrConfig) -> str:
    config_path = config.root / "mdr.yaml"
    if config_path.exists():
        return _file_sha256(config_path)
    return "no-config"


_CONFIG_SHA_KEY = "__mdr_config_sha__"


def _cache_key(content_sha: str, config_sha: str) -> str:
    """
    Per-file cache entries must be scoped to the config that produced them —
    parsing depends on config.id_pattern (which fences count as requirements)
    and config.root (asset path resolution), so a config change can change
    the parse result for byte-identical file content.
    """
    return f"{content_sha}_{config_sha}"


# ---------------------------------------------------------------------------
# Main entry points
# ---------------------------------------------------------------------------

def build_graph(config: MdrConfig, *, force: bool = False) -> dict:
    """
    Return the full requirement graph as a dict, using the cache where valid.

    Set *force=True* to bypass the cache entirely (re-parse everything).
    """
    root = config.root
    cache_dir = _cache_dir(root)
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "cache").mkdir(exist_ok=True)

    manifest = {} if force else _load_manifest(root)

    # Invalidate everything if mdr.yaml changed
    current_config_sha = _config_sha(config)
    if not force and manifest.get(_CONFIG_SHA_KEY) != current_config_sha:
        manifest = {_CONFIG_SHA_KEY: current_config_sha}

    md_files = scan_files(config)
    all_reqs: list[dict] = []

    for md_path in md_files:
        repo_key = _repo_relative(md_path, root)
        stat = md_path.stat()
        current_mtime = stat.st_mtime
        entry = manifest.get(repo_key, {})

        # Fast path: mtime unchanged → skip hashing
        if not force and entry.get("mtime") == current_mtime:
            cached = _load_cache_entry(root, _cache_key(entry["sha"], current_config_sha))
            if cached is not None:
                all_reqs.extend(cached)
                continue

        # Slow path: compute hash
        sha = _file_sha256(md_path)

        # Try cache by hash (file renamed but content unchanged)
        if not force:
            cached = _load_cache_entry(root, _cache_key(sha, current_config_sha))
            if cached is not None:
                all_reqs.extend(cached)
                manifest[repo_key] = {"sha": sha, "mtime": current_mtime}
                continue

        # Cache miss → reparse
        reqs = parse_file(md_path, config)
        req_dicts = [r.to_dict() for r in reqs]
        _save_cache_entry(root, _cache_key(sha, current_config_sha), req_dicts)
        all_reqs.extend(req_dicts)
        manifest[repo_key] = {"sha": sha, "mtime": current_mtime}

    manifest[_CONFIG_SHA_KEY] = current_config_sha
    _save_manifest(root, manifest)

    graph = _assemble_graph(all_reqs, config)
    _graph_path(root).write_text(json.dumps(graph, indent=2), encoding="utf-8")
    return graph


def load_cached_graph(config: MdrConfig) -> dict | None:
    """Return the last saved graph without revalidating, or None."""
    p = _graph_path(config.root)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return None


# ---------------------------------------------------------------------------
# Graph assembly
# ---------------------------------------------------------------------------

def _assemble_graph(req_dicts: list[dict], config: MdrConfig) -> dict:
    # Keyed by (from, to, type) to deduplicate derived vs explicit
    edge_map: dict[tuple, dict] = {}
    code_refs: list[dict] = []

    def _add_edge(frm: str, to: str, kind: str, explicit: bool) -> None:
        key = (frm, to, kind)
        if key not in edge_map or explicit:
            edge_map[key] = {"from": frm, "to": to, "type": kind, "explicit": explicit}

    for req in req_dicts:
        req_id = req["id"]

        for target in req.get("uplinks") or []:
            _add_edge(req_id, target, "uplinks", explicit=True)
            _add_edge(target, req_id, "downlinks", explicit=False)

        for target in req.get("downlinks") or []:
            m = _IMPL_RE.match(target)
            if m:
                # Code reference — no reverse requirement edge
                _add_edge(req_id, target, "downlinks", explicit=True)
                code_refs.append(
                    {
                        "req_id": req_id,
                        "file": m.group("file"),
                        "symbol": m.group("symbol"),
                    }
                )
            else:
                # Requirement reference — derive reverse uplink
                _add_edge(req_id, target, "downlinks", explicit=True)
                _add_edge(target, req_id, "uplinks", explicit=False)

    edges = list(edge_map.values())

    # Scan source files for @mdr annotations
    annotation_refs = _scan_code_annotations(config)

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "requirements": req_dicts,
        "edges": edges,
        "code_refs": code_refs,
        "annotation_refs": annotation_refs,
    }


# ---------------------------------------------------------------------------
# Source-code annotation scanning
# ---------------------------------------------------------------------------

def annotation_regex(config: MdrConfig) -> re.Pattern:
    """Compiled regex matching one or more comma-separated IDs after the
    configured annotation marker, e.g. ``# @mdr: HLR-001, HLR-002``."""
    marker = re.escape(config.annotation_marker)
    id_pat = config.id_pattern
    return re.compile(rf"{marker}:\s*(?P<ids>{id_pat}(?:\s*,\s*{id_pat})*)")


def annotation_ids(line: str, config: MdrConfig, regex: re.Pattern | None = None) -> list[str]:
    """
    Return every requirement ID annotated on *line*, or [] if none.

    This is the single source of truth for recognizing an `@mdr: ID` marker —
    used here and by `mdr/cli.py`'s `mdr update` (to locate/re-locate the
    line an anchor should resolve to). A naive `f"{marker}: {req_id}" in line`
    substring check (the previous approach in cli.py) false-positives when
    one ID is a prefix of another (e.g. req_id "HLR-1" matches a line
    annotated "HLR-10", since "@mdr: HLR-1" is a substring of "@mdr: HLR-10")
    — matching through this regex's parsed `ids` list avoids that.
    """
    regex = regex or annotation_regex(config)
    m = regex.search(line)
    if not m:
        return []
    return [s.strip() for s in m.group("ids").split(",")]


def _scan_code_annotations(config: MdrConfig) -> list[dict]:
    """
    Scan all non-.md files for lines containing  # @mdr: <ID>  (or whatever
    annotation_marker is configured).  Returns one record per annotation line.
    """
    regex = annotation_regex(config)

    results: list[dict] = []
    # Only scan inside configured req_dirs' siblings — scan entire repo root
    # but skip .mdr/ and hidden directories
    for path in sorted(config.root.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix == ".md":
            continue
        parts = path.parts
        if any(p.startswith(".") for p in parts):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        repo_key = _repo_relative(path, config.root)
        for lineno, line in enumerate(text.splitlines(), start=1):
            for req_id in annotation_ids(line, config, regex):
                results.append({"file": repo_key, "line": lineno, "req_id": req_id})
    return results


def _repo_relative(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


# ---------------------------------------------------------------------------
# Convenience: requirement lookup
# ---------------------------------------------------------------------------

def index_by_id(graph: dict) -> dict[str, dict]:
    return {r["id"]: r for r in graph.get("requirements", [])}

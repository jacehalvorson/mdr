"""
Tests for mdr/graph.py's content-hash cache: mtime shortcut, hash-based
invalidation, config-change invalidation, and --force bypass.
"""
from __future__ import annotations

import os
import time

from mdr.graph import build_graph

REQ = """\
## Req

```yaml
id: HLR-001
```

Body.
"""


def test_second_build_uses_cache_without_reparsing(project, monkeypatch):
    project.write_default_config()
    project.write({"requirements/a.md": REQ})
    config = project.config()

    build_graph(config)  # populate cache

    calls = []
    import mdr.graph as graph_mod
    original = graph_mod.parse_file

    def spy(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(graph_mod, "parse_file", spy)
    build_graph(config)

    assert calls == [], "unchanged file was reparsed instead of using the cache"


def test_editing_a_file_invalidates_its_cache_entry(project):
    project.write_default_config()
    project.write({"requirements/a.md": REQ})
    config = project.config()

    graph = build_graph(config)
    assert len(graph["requirements"]) == 1

    # Bump mtime forward so the fast mtime-shortcut path doesn't short-circuit.
    path = project.root / "requirements/a.md"
    new_content = REQ.replace("HLR-001", "HLR-002")
    path.write_text(new_content, encoding="utf-8")
    os.utime(path, (time.time() + 5, time.time() + 5))

    graph = build_graph(config)
    assert graph["requirements"][0]["id"] == "HLR-002"


def test_force_bypasses_cache_even_when_unchanged(project, monkeypatch):
    project.write_default_config()
    project.write({"requirements/a.md": REQ})
    config = project.config()
    build_graph(config)

    calls = []
    import mdr.graph as graph_mod
    original = graph_mod.parse_file

    def spy(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(graph_mod, "parse_file", spy)
    build_graph(config, force=True)

    assert calls == [1]


def test_changing_mdr_yaml_invalidates_all_cache_entries(project, monkeypatch):
    project.write_default_config()
    project.write({"requirements/a.md": REQ})
    config = project.config()
    build_graph(config)

    # Change the config (annotation_marker), forcing a config-hash mismatch.
    project.write_default_config(annotation_marker='"@custom"')
    config2 = project.config()

    calls = []
    import mdr.graph as graph_mod
    original = graph_mod.parse_file

    def spy(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(graph_mod, "parse_file", spy)
    build_graph(config2)

    assert calls == [1], "mdr.yaml change did not invalidate the cache"


def test_deleting_cache_dir_forces_full_rebuild(project):
    project.write_default_config()
    project.write({"requirements/a.md": REQ})
    config = project.config()
    graph1 = build_graph(config)

    import shutil
    shutil.rmtree(project.root / ".mdr")

    graph2 = build_graph(config)
    assert graph1["requirements"] == graph2["requirements"]


def test_annotation_scan_skips_markdown_and_hidden_directories(project):
    project.write_default_config()
    project.write({
        "requirements/a.md": REQ,
        "src/thing.py": "def f(): pass  # @mdr: HLR-001\n",
        "requirements/not_scanned.md": "# @mdr: HLR-001 (inside a .md file, should be ignored)\n",
        ".hidden/also_not_scanned.py": "# @mdr: HLR-001\n",
    })
    config = project.config()
    graph = build_graph(config, force=True)

    files_with_annotations = {a["file"] for a in graph["annotation_refs"]}
    assert files_with_annotations == {"src/thing.py"}

"""Unit tests for mdr/parser.py — fence detection, body/link extraction, assets."""
from __future__ import annotations

from mdr.parser import parse_file, scan_files


def _parse_single(project, filename: str, body: str):
    project.write_default_config()
    project.write({f"requirements/{filename}": body})
    config = project.config()
    [path] = scan_files(config)
    return parse_file(path, config)


def test_basic_requirement_is_detected(project):
    reqs = _parse_single(project, "a.md", """\
## My Requirement

```yaml
id: HLR-001
Requirement: true
```

The system shall do the thing.
""")
    assert len(reqs) == 1
    r = reqs[0]
    assert r.id == "HLR-001"
    assert r.title == "My Requirement"
    assert r.is_requirement is True
    assert "The system shall do the thing." in r.body


def test_id_not_matching_pattern_is_ignored(project):
    reqs = _parse_single(project, "a.md", """\
## Not a requirement

```yaml
id: not-an-id
```

Body text.
""")
    assert reqs == []


def test_requirement_false_marks_non_normative_block(project):
    reqs = _parse_single(project, "a.md", """\
## Glossary

```yaml
id: CTX-001
Requirement: false
```

Some context.
""")
    assert reqs[0].is_requirement is False


def test_title_override_takes_precedence_over_heading(project):
    reqs = _parse_single(project, "a.md", """\
## Heading Text

```yaml
id: HLR-001
title: Custom Title
```

Body.
""")
    assert reqs[0].title == "Custom Title"


def test_multiple_requirements_in_one_file_split_correctly(project):
    reqs = _parse_single(project, "a.md", """\
## First

```yaml
id: HLR-001
```

First body.

## Second

```yaml
id: HLR-002
```

Second body.
""")
    assert len(reqs) == 2
    assert reqs[0].id == "HLR-001"
    assert "First body." in reqs[0].body
    assert "Second body." not in reqs[0].body
    assert reqs[1].id == "HLR-002"
    assert "Second body." in reqs[1].body


def test_links_block_is_parsed_into_uplinks_and_downlinks(project):
    reqs = _parse_single(project, "a.md", """\
## Req

```yaml
id: LLR-001
```

Body text.

<!-- mdr:links
uplinks:
  - HLR-001
downlinks:
  - src/x.py#L10
-->
<details>
<summary>Links (2)</summary>

**Up:**
- [HLR-001](a.md)

**Down:**
- [x.py:10](../src/x.py#L10)

</details>
<!-- /mdr:links -->
""")
    r = reqs[0]
    assert r.uplinks == ["HLR-001"]
    assert r.downlinks == ["src/x.py#L10"]
    # The links block (comment + details) must not leak into prose.
    assert "mdr:links" not in r.body
    assert "<details>" not in r.body
    assert "Body text." in r.body


def test_minimal_links_block_with_no_details_is_parsed(project):
    """A hand-authored block with no <details> yet must still be readable."""
    reqs = _parse_single(project, "a.md", """\
## Req

```yaml
id: LLR-001
```

Body text.

<!-- mdr:links
downlinks:
  - src/x.py#some_symbol
-->
""")
    r = reqs[0]
    assert r.downlinks == ["src/x.py#some_symbol"]
    assert "mdr:links" not in r.body


def test_requirement_with_no_links_block_has_empty_links(project):
    reqs = _parse_single(project, "a.md", """\
## Req

```yaml
id: LLR-001
```

Body text, no links at all.
""")
    r = reqs[0]
    assert r.uplinks == []
    assert r.downlinks == []


def test_malformed_yaml_in_links_block_does_not_crash(project):
    reqs = _parse_single(project, "a.md", """\
## Req

```yaml
id: LLR-001
```

Body.

<!-- mdr:links
  this: [ is not : valid yaml
-->
""")
    r = reqs[0]
    assert r.uplinks == []
    assert r.downlinks == []


def test_custom_fields_are_preserved(project):
    reqs = _parse_single(project, "a.md", """\
## Req

```yaml
id: LLR-001
asil: B
owner: jsmith
```

Body.
""")
    d = reqs[0].to_dict()
    assert d["custom_fields"] == {"asil": "B", "owner": "jsmith"}


def test_requirement_state_is_exposed(project):
    reqs = _parse_single(project, "a.md", """\
## Req

```yaml
id: LLR-001
RequirementState: Accepted
```

Body.
""")
    assert reqs[0].requirement_state == "Accepted"


def test_image_asset_is_resolved_relative_to_repo_root(project):
    project.write_default_config()
    project.write({
        "requirements/sub/a.md": """\
## Req

```yaml
id: LLR-001
```

![diagram](../../images/diagram.png)
""",
        "images/diagram.png": "not a real png",
    })
    config = project.config()
    [path] = scan_files(config)
    reqs = parse_file(path, config)
    assert len(reqs[0].assets) == 1
    asset = reqs[0].assets[0]
    assert asset.src_repo == "images/diagram.png"


def test_unicode_body_content_does_not_crash_parsing(project):
    """Regression guard for the Windows console encoding crash: parsing
    itself must never depend on the terminal's codepage."""
    reqs = _parse_single(project, "a.md", """\
## Req

```yaml
id: LLR-001
```

Timing budget: ROM → Stage 1 — 200 ms.
""")
    assert "→" in reqs[0].body

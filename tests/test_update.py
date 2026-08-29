"""
Tests for `mdr update` — the one command that rewrites the user's own
requirement files, so it gets the most scrutiny: bootstrapping a minimal
hand-authored links block into full form, idempotency, leaving unresolvable
anchors alone, and not touching unrelated content.
"""
from __future__ import annotations

from click.testing import CliRunner

from mdr.cli import cli
from mdr.parser import find_links_block


def invoke(root, *args):
    runner = CliRunner()
    result = runner.invoke(cli, ["--root", str(root), *args])
    assert result.exit_code == 0, result.output
    return result.output


def test_minimal_block_is_expanded_to_full_form_with_resolved_anchor(project):
    project.write_default_config()
    project.write({
        "requirements/a.md": """\
## Req

```yaml
id: HLR-001
```

Body.

<!-- mdr:links
downlinks:
  - src/thing.py#do_the_thing
-->
""",
        "src/thing.py": "def do_the_thing():  # @mdr: HLR-001\n    pass\n",
    })

    output = invoke(project.root, "update")
    assert "Updated 1 file" in output

    text = (project.root / "requirements/a.md").read_text(encoding="utf-8")
    assert "#L1" in text
    assert "<details>" in text
    assert "<!-- /mdr:links -->" in text

    block = find_links_block(text)
    assert block.downlinks == ["src/thing.py#L1"]
    assert block.is_minimal is False


def test_update_is_idempotent_after_bootstrapping(project):
    project.write_default_config()
    project.write({
        "requirements/a.md": """\
## Req

```yaml
id: HLR-001
```

Body.

<!-- mdr:links
downlinks:
  - src/thing.py#do_the_thing
-->
""",
        "src/thing.py": "def do_the_thing():  # @mdr: HLR-001\n    pass\n",
    })

    invoke(project.root, "update")
    before = (project.root / "requirements/a.md").read_text(encoding="utf-8")
    output = invoke(project.root, "update")
    after = (project.root / "requirements/a.md").read_text(encoding="utf-8")

    assert "up to date" in output
    assert before == after


def test_unresolvable_symbol_is_left_as_is_without_crashing(project):
    project.write_default_config()
    project.write({
        "requirements/a.md": """\
## Req

```yaml
id: HLR-001
```

Body.

<!-- mdr:links
downlinks:
  - src/thing.py#symbol_that_does_not_exist
-->
""",
        "src/thing.py": "def something_else(): pass\n",
    })

    output = invoke(project.root, "update")
    text = (project.root / "requirements/a.md").read_text(encoding="utf-8")

    # A minimal block always gets its <details> generated, even when nothing
    # resolved — but the unresolved anchor itself must be left untouched.
    assert "symbol_that_does_not_exist" in text
    assert "#L" not in text.split("<!-- mdr:links")[1].split("-->")[0]


def test_update_does_not_touch_unrelated_prose(project):
    project.write_default_config()
    original = """\
## Req

```yaml
id: HLR-001
custom_field: keep-me-exactly-as-is
```

This prose must survive update byte-for-byte, including trailing
punctuation and *markdown* emphasis.

<!-- mdr:links
downlinks:
  - src/thing.py#do_the_thing
-->
"""
    project.write({
        "requirements/a.md": original,
        "src/thing.py": "def do_the_thing():  # @mdr: HLR-001\n    pass\n",
    })

    invoke(project.root, "update")
    text = (project.root / "requirements/a.md").read_text(encoding="utf-8")

    assert "custom_field: keep-me-exactly-as-is" in text
    assert "*markdown* emphasis" in text


def test_update_reports_up_to_date_when_no_links_blocks_exist(project):
    project.write_default_config()
    project.write({"requirements/a.md": """\
## Req

```yaml
id: HLR-001
```

No links at all.
"""})
    output = invoke(project.root, "update")
    assert "up to date" in output


def test_update_handles_multiple_blocks_in_one_file(project):
    project.write_default_config()
    project.write({
        "requirements/a.md": """\
## First

```yaml
id: HLR-001
```

Body one.

<!-- mdr:links
downlinks:
  - src/thing.py#first_fn
-->

## Second

```yaml
id: HLR-002
```

Body two.

<!-- mdr:links
downlinks:
  - src/thing.py#second_fn
-->
""",
        "src/thing.py": (
            "def first_fn():  # @mdr: HLR-001\n    pass\n\n"
            "def second_fn():  # @mdr: HLR-002\n    pass\n"
        ),
    })

    invoke(project.root, "update")
    text = (project.root / "requirements/a.md").read_text(encoding="utf-8")

    blocks = []
    pos = 0
    while True:
        m = find_links_block(text, pos)
        if m is None:
            break
        blocks.append(m)
        pos = m.end

    assert len(blocks) == 2
    assert blocks[0].downlinks == ["src/thing.py#L1"]
    assert blocks[1].downlinks == ["src/thing.py#L4"]

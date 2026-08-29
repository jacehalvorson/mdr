"""
Built-in exporters for `mdr export`.

An exporter is any callable satisfying the same contract as a third-party
export plugin (see mdr/plugins/api.py's ExportPlugin protocol):

    def export(graph: dict, config: MdrConfig, output_dir: Path, **kwargs) -> None

Built-ins are registered in BUILTIN_EXPORTERS below under the name used by
`mdr export --format <name>`. Adding a new built-in format (PDF, DOCX, a
static site, ...) means writing one such callable and adding it to that
dict — mdr/cli.py's `mdr export` command, the --format choice list, and the
export_plugins wiring are all format-agnostic.
"""
from __future__ import annotations

from .html import export as export_html

BUILTIN_EXPORTERS = {
    "html": export_html,
}

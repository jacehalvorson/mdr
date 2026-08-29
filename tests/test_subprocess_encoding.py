"""
Real-subprocess regression test for the Windows console UnicodeEncodeError.

CliRunner (used elsewhere in this suite) replaces sys.stdout with an
in-memory buffer, which sidesteps the actual OS-level stream encoding
entirely — it would not have caught the original bug. This test launches a
real `python -m mdr` subprocess so stdout is a genuine OS pipe/console
stream, exercising the same code path a real user hits.
"""
from __future__ import annotations

import json
import subprocess
import sys


def test_graph_json_over_real_subprocess_with_non_ascii_body(project):
    project.write_default_config()
    project.write({"requirements/a.md": """\
## Req

```yaml
id: HLR-001
```

Timing budget: ROM → Stage 1 — 200 ms.
"""})

    result = subprocess.run(
        [sys.executable, "-m", "mdr", "--root", str(project.root), "graph"],
        capture_output=True,
        cwd=str(project.root),
        timeout=30,
    )

    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    graph = json.loads(result.stdout.decode("utf-8"))
    assert "→" in graph["requirements"][0]["body"]

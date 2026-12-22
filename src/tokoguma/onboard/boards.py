"""Common revision checks for CAD, assembly drawings and offline archives."""

import json
import re

REVISIONS = {"PWR1": "0.5", "PDB1": "0.4"}


def revision(source, name):
    """A board and its schematic must describe the same supported revision."""
    expected = REVISIONS[name]
    for suffix in ("kicad_pcb", "kicad_sch"):
        path = source / f"{name}.{suffix}"
        revs = re.findall(r'\(rev\s+"([^"]+)"\)', path.read_text(encoding="utf-8"))
        if revs != [expected]:
            raise ValueError(f"{path.name}: expected Rev {expected}, found {revs}")
    return expected


def drawing_parts(html, name, rev):
    """Check the human-readable header too, not just the drawing payload."""
    heading = f"<h1><strong>{name}</strong>基板と実装の照合</h1><small>tokoguma　/　Rev {rev}　/"
    if html.count(heading) != 1 or html.count("const data=") != 1:
        raise ValueError(f"{name} Rev {rev}: wrong assembly drawing or header")
    drawing, _ = json.JSONDecoder().raw_decode(html.split("const data=", 1)[1])
    rows = drawing["parts"]
    if not rows or len({r["ref"] for r in rows}) != len(rows):
        raise ValueError(f"{name}: missing or duplicate references in assembly drawing")
    return rows

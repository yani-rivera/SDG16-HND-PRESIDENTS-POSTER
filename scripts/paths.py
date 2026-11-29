"""Project layout and config loading, shared by main.py and make_web.py.

Layout (project root = the folder above scripts/):
    config/config.json   settings; every path in it is relative to the project root
    data/                input spreadsheet + data/boundaries/*.geojson
    output/              everything the scripts write
    scripts/             the code

Paths written to provenance records are made relative to the project root, so a
published record never carries a local user name or home folder.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config" / "config.json"


def load_config(args, output_key=None):
    """Read the config, apply CLI overrides, and chdir to the project root.

    --input / --output given on the command line are resolved against the folder the
    user ran the command from, before the chdir.
    """
    config_path = Path(args.config).resolve() if args.config else DEFAULT_CONFIG
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    if getattr(args, "input", None):
        cfg["input"] = str(Path(args.input).resolve())
    out_override = getattr(args, "output", None)
    out_override = str(Path(out_override).resolve()) if out_override else None
    os.chdir(ROOT)
    return cfg, config_path, out_override


def rel(path):
    """Path relative to the project root; outside it, only the file name is kept."""
    p = Path(path).resolve()
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return f"<outside project>/{p.name}"


def command():
    """The command line, with any absolute path reduced by rel()."""
    parts = []
    for a in sys.argv:
        parts.append(rel(a) if os.path.isabs(a) or Path(a).exists() else a)
    return "python " + " ".join(parts)

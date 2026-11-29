"""Provenance record written next to every output (paths relative to the project root)."""
import hashlib
import json
import platform
from datetime import datetime, timezone
from pathlib import Path

import geopandas
import matplotlib
import pandas

from paths import command, rel


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def environment():
    return {"python": platform.python_version(), "pandas": pandas.__version__,
            "geopandas": geopandas.__version__, "matplotlib": matplotlib.__version__}


def record(script, cfg, config_path, n_rows, output):
    """Common record: script + version, run time, command, environment, SHA-256 of every input."""
    return {
        "script": f"scripts/{script}",
        "script_version": cfg["script_version"],
        "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "command": command(),
        "environment": environment(),
        "config": {"path": rel(config_path), "sha256": sha256(config_path)},
        "input": {"path": rel(cfg["input"]), "sha256": sha256(cfg["input"]), "rows": n_rows},
        "boundaries": {k: {"path": rel(v), "sha256": sha256(v)} for k, v in cfg["boundaries"].items()},
        "boundaries_source": cfg["boundaries_source"],
        "output": {"path": rel(output), "sha256": sha256(output)},
    }


def write(rec, out_path):
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

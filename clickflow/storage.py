"""Versioned JSON, private atomic writes and recovery copies."""

import json
import os
from pathlib import Path
import tempfile


def read(path, limit=None):
    try:
        if limit and path.stat().st_size > limit:
            raise ValueError("File exceeds the import size limit.")
        with path.open(encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            raise ValueError("Expected a JSON object.")
        return raw
    except (RecursionError, UnicodeError) as e:
        raise ValueError("Malformed or deeply nested JSON.") from e


def write(path, data, backup=False):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".clickflow-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        if backup and path.is_file():
            write(path.with_suffix(".previous.json"), read(path))
        os.replace(temp, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(temp).unlink(missing_ok=True)


def document(kind, data):
    return dict(clickflow=kind, version=2, data=data)


def unpack(raw, kind):
    if (
        not isinstance(raw, dict)
        or raw.get("clickflow") != kind
        or raw.get("version") != 2
        or set(raw) != {"clickflow", "version", "data"}
        or not isinstance(raw["data"], dict)
    ):
        raise ValueError(f"Expected a ClickFlow v2 {kind} file.")
    return raw["data"]

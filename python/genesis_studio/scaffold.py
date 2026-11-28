"""``gs-studio new-extension NAME`` and ``gs-studio new-distribution NAME``: project templates."""

from __future__ import annotations

import re
from pathlib import Path

TEMPLATES = Path(__file__).parent / "templates"


def names(raw: str, kind: str) -> dict[str, str]:
    words = [w for w in re.split(r"[^A-Za-z0-9]+", raw) if w]
    if not words:
        raise ValueError(f"Can't make a {kind} name from {raw!r}")
    dist = "-".join(w.lower() for w in words)
    package = "_".join(w.lower() for w in words)
    if package[0].isdigit():
        package = "_" + package
    return {
        "__DIST_NAME__": dist,
        "__PACKAGE__": package,
        "__CLASS__": "".join(w[:1].upper() + w[1:] for w in words),
        "__TITLE__": " ".join(w[:1].upper() + w[1:] for w in words),
        "__EXT_ID__": dist.replace("-", "."),
    }


def render(kind: str, raw_name: str, dest: Path) -> Path:
    """Copy ``templates/<kind>`` to ``dest/<dist-name>``, substituting the names in paths and file contents."""
    subs = names(raw_name, kind)
    root = dest / subs["__DIST_NAME__"]
    if root.exists():
        raise FileExistsError(f"{root} already exists")
    src_root = TEMPLATES / kind
    for src in sorted(src_root.rglob("*")):
        if src.is_dir() or "__pycache__" in src.parts:
            continue
        rel = str(src.relative_to(src_root))
        for k, v in subs.items():
            rel = rel.replace(k, v)
        out = root / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        text = src.read_text()
        for k, v in subs.items():
            text = text.replace(k, v)
        out.write_text(text)
    return root

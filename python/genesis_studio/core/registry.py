"""Resolve Genesis option classes by stable type keys and describe them for the inspector.

A type key is the public path under the ``gs`` namespace, e.g. ``"morphs.URDF"``, ``"materials.MPM.Sand"`` or
``"options.SimOptions"``. Keys are what the stage document stores, so they must stay stable across Genesis versions.
"""

from __future__ import annotations

import functools
import inspect
import re
import types
import warnings
from typing import Any

ROOTS = ("morphs", "materials", "surfaces", "options")


def _gs():
    import genesis as gs

    return gs


def _options_base():
    from genesis.options.options import Options

    return Options


@functools.cache
def _index() -> dict[str, type]:
    """Map every public type key to its class by walking the gs.<root> namespaces (two levels deep)."""
    gs, base = _gs(), _options_base()
    index: dict[str, type] = {}

    def visit(prefix: str, ns: Any, depth: int) -> None:
        for attr in dir(ns):
            if attr.startswith("_"):
                continue
            obj = getattr(ns, attr, None)
            key = f"{prefix}.{attr}"
            if inspect.isclass(obj) and issubclass(obj, base) and obj is not base:
                index.setdefault(key, obj)
            elif depth > 0 and (isinstance(obj, types.ModuleType) or inspect.isclass(obj)) and _is_genesis(obj):
                visit(key, obj, depth - 1)

    for root in ROOTS:
        visit(root, getattr(gs, root), 1)
    return index


def _is_genesis(obj: Any) -> bool:
    return (getattr(obj, "__module__", None) or getattr(obj, "__name__", "")).startswith("genesis")


def resolve(type_key: str) -> type:
    try:
        return _index()[type_key]
    except KeyError:
        raise KeyError(f"Unknown Genesis option type {type_key!r}") from None


@functools.cache
def _reverse() -> dict[type, str]:
    rev: dict[type, str] = {}
    # Prefer the shortest key when a class is reachable from several paths.
    for key, cls in sorted(_index().items(), key=lambda kv: (len(kv[0]), kv[0])):
        rev.setdefault(cls, key)
    return rev


def type_key(cls: type) -> str:
    return _reverse()[cls]


def keys(root: str | None = None) -> list[str]:
    return sorted(k for k in _index() if root is None or k.startswith(root + "."))


_PARAM_HEADER = re.compile(r"^\s*Parameters\s*\n\s*-{3,}\s*$", re.MULTILINE)
_SECTION_END = re.compile(r"^\s*(Returns|Raises|Notes?|Tip|Warning|Examples?|See Also|Attributes)\s*\n\s*-{3,}", re.MULTILINE)
_PARAM_LINE = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*)$")


def parse_numpydoc_params(doc: str | None) -> dict[str, dict[str, str]]:
    """Extract ``{name: {"type": ..., "doc": ...}}`` from a numpydoc ``Parameters`` section."""
    if not doc:
        return {}
    doc = inspect.cleandoc(doc)
    m = _PARAM_HEADER.search(doc)
    if not m:
        return {}
    body = doc[m.end():]
    end = _SECTION_END.search(body)
    if end:
        body = body[: end.start()]
    out: dict[str, dict[str, str]] = {}
    current: str | None = None
    base_indent = None
    for line in body.splitlines():
        pm = _PARAM_LINE.match(line)
        indent = len(line) - len(line.lstrip())
        if pm and (base_indent is None or indent <= base_indent):
            base_indent = indent
            current = pm.group(2)
            out[current] = {"type": pm.group(3).strip(), "doc": ""}
        elif current and line.strip():
            sep = " " if out[current]["doc"] else ""
            out[current]["doc"] += sep + line.strip()
    return out


@functools.cache
def describe(type_key_: str) -> dict[str, Any]:
    """JSON-serializable description of an option class for the schema-driven inspector."""
    cls = resolve(type_key_)
    docs: dict[str, dict[str, str]] = {}
    for klass in reversed(cls.__mro__):
        docs.update(parse_numpydoc_params(klass.__dict__.get("__doc__")))
    schema = None
    error = None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            schema = cls.model_json_schema()
        except Exception as e:  # noqa: BLE001 - some classes hold callables; they get custom widgets later
            error = f"{type(e).__name__}"
    summary = inspect.cleandoc(cls.__doc__ or "").split("\n\n")[0].strip()
    return {
        "type": type_key_,
        "summary": summary,
        "schema": schema,
        "schemaError": error,
        "fields": {
            name: {"doc": docs.get(name, {}).get("doc", ""), "pyType": docs.get(name, {}).get("type", "")}
            for name in cls.model_fields
        },
    }

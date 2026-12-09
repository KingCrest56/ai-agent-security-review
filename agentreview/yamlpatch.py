"""Small, verified edits to a manifest's YAML text, so a proposed fix keeps the team's own layout.

A fix is a list of changes (a path and a new value). Applying them to the parsed manifest is easy;
the hard part is showing the team the same change as a few edited lines they can accept with one
click. This module edits the text, then parses the result and compares it with the change applied
to the parsed manifest. If they differ in any way, it gives up rather than show a wrong edit.
"""

from __future__ import annotations

import copy
import datetime as dt
import difflib
import json
import re
from dataclasses import dataclass

import yaml

REMOVE = object()  # a change that deletes the field
PLAIN = re.compile(r"^[A-Za-z_][A-Za-z0-9_.@/-]*$")
RESERVED = {"true", "false", "yes", "no", "on", "off", "null", "y", "n", "~"}


class Unpatchable(Exception):
    """The text is laid out in a way this editor does not handle."""


@dataclass(frozen=True)
class Change:
    path: tuple      # ("controls", "kill_switch") or ("tools", 1, "requires_human_approval")
    value: object    # the new value, or REMOVE


def apply(raw: dict, changes) -> dict:
    """The changes applied to the parsed manifest (a copy)."""
    out = copy.deepcopy(raw)
    for ch in changes:
        node = out
        for key in ch.path[:-1]:
            if isinstance(key, int):
                node = node[key]
            else:
                node = node.setdefault(key, {})
        if ch.value is REMOVE:
            node.pop(ch.path[-1], None)
        else:
            node[ch.path[-1]] = copy.deepcopy(ch.value)
    return out


def fmt(value) -> str:
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, list):
        return "[" + ", ".join(fmt(v) for v in value) + "]"
    text = str(value)
    if PLAIN.match(text) and text.lower() not in RESERVED:
        return text
    return json.dumps(text)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _is_content(line: str) -> bool:
    s = line.strip()
    return bool(s) and not s.startswith("#")


def _split_flow(inner: str) -> list[str]:
    """Split 'a: 1, b: [x, y], c: "p, q"' at top-level commas."""
    parts, depth, quote, start = [], 0, None, 0
    for i, ch in enumerate(inner):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(inner[start:i])
            start = i + 1
    parts.append(inner[start:])
    return [p.strip() for p in parts if p.strip()]


def _edit_flow_mapping(line: str, key: str, value) -> str:
    """Edit 'prefix{a: 1, b: 2}suffix' so that key has value (or is removed)."""
    open_, close = line.index("{"), line.rindex("}")
    items = _split_flow(line[open_ + 1:close])
    out, found = [], False
    for item in items:
        k = item.split(":", 1)[0].strip()
        if k == key:
            found = True
            if value is not REMOVE:
                out.append(f"{key}: {fmt(value)}")
        else:
            out.append(item)
    if not found and value is not REMOVE:
        out.append(f"{key}: {fmt(value)}")
    return line[:open_ + 1] + ", ".join(out) + line[close:]


def _block_end(lines: list[str], start: int, indent: int) -> int:
    """Index after the last line belonging to the block that starts after lines[start]."""
    i = start + 1
    while i < len(lines) and (not _is_content(lines[i]) or _indent(lines[i]) > indent):
        i += 1
    # do not swallow trailing blank or comment lines
    while i - 1 > start and not _is_content(lines[i - 1]):
        i -= 1
    return i


def _find_key(lines: list[str], key: str, lo: int, hi: int, indent: int) -> int | None:
    pat = re.compile(rf"^ {{{indent}}}{re.escape(key)}:(\s|$)")
    for i in range(lo, hi):
        if pat.match(lines[i]):
            return i
    return None


def _set_in_mapping(lines: list[str], lo: int, hi: int, indent: int, key: str, value,
                    anchor_after: int) -> list[str]:
    """Set key in the block mapping held in lines[lo:hi] at this indent."""
    i = _find_key(lines, key, lo, hi, indent)
    pad = " " * indent
    if i is None:
        if value is REMOVE:
            return lines
        return lines[:anchor_after] + [f"{pad}{key}: {fmt(value)}"] + lines[anchor_after:]
    rest = lines[i].split(":", 1)[1].strip()
    end = i + 1
    if not rest or rest.startswith("#"):  # a nested block value: replace it whole
        end = _block_end(lines, i, indent)
    if value is REMOVE:
        return lines[:i] + lines[end:]
    return lines[:i] + [f"{pad}{key}: {fmt(value)}"] + lines[end:]


def _item_starts(lines: list[str], lo: int, hi: int) -> list[int]:
    starts = []
    for i in range(lo, hi):
        if lines[i].lstrip().startswith("- ") and (not starts or _indent(lines[i]) == _indent(lines[starts[0]])):
            starts.append(i)
    return starts


def _apply_text(lines: list[str], ch: Change) -> list[str]:
    path, value = ch.path, ch.value
    top = path[0]
    header = _find_key(lines, top, 0, len(lines), 0)
    if len(path) == 1:
        if header is None:
            anchor = (_find_key(lines, "customer_facing", 0, len(lines), 0)
                      or _find_key(lines, "autonomy", 0, len(lines), 0))
            if anchor is None or value is REMOVE:
                raise Unpatchable(top)
            return lines[:anchor + 1] + [f"{top}: {fmt(value)}"] + lines[anchor + 1:]
        return _set_in_mapping(lines, 0, len(lines), 0, top, value, header + 1)
    if header is None:
        if value is REMOVE:
            return lines
        if len(path) != 2:
            raise Unpatchable(".".join(map(str, path)))
        while lines and not lines[-1].strip():
            lines = lines[:-1]
        return lines + [f"{top}:", f"  {path[1]}: {fmt(value)}"]
    rest = lines[header].split(":", 1)[1].strip()
    if len(path) == 2:
        key = path[1]
        if rest.startswith("{"):
            return lines[:header] + [_edit_flow_mapping(lines[header], key, value)] + lines[header + 1:]
        if rest and not rest.startswith("#"):
            raise Unpatchable(top)
        end = _block_end(lines, header, 0)
        child = next((_indent(lines[i]) for i in range(header + 1, end) if _is_content(lines[i])), 2)
        return _set_in_mapping(lines, header + 1, end, child, key, value, end)
    if len(path) == 3 and isinstance(path[1], int):
        index, key = path[1], path[2]
        end = _block_end(lines, header, 0)
        starts = _item_starts(lines, header + 1, end)
        if index >= len(starts):
            raise Unpatchable(f"{top}[{index}]")
        i = starts[index]
        item_rest = lines[i].lstrip()[2:].strip()
        if item_rest.startswith("{"):
            return lines[:i] + [_edit_flow_mapping(lines[i], key, value)] + lines[i + 1:]
        item_end = starts[index + 1] if index + 1 < len(starts) else end
        item_indent = _indent(lines[i]) + 2
        first_key = item_rest.split(":", 1)[0]
        if first_key == key:
            raise Unpatchable(f"{top}[{index}].{key} is the item's first line")
        return _set_in_mapping(lines, i + 1, item_end, item_indent, key, value, item_end)
    raise Unpatchable(".".join(map(str, path)))


def patch_text(text: str, raw: dict, changes) -> str | None:
    """The manifest text with the changes made, or None if that cannot be done exactly."""
    lines = text.rstrip("\n").split("\n")
    try:
        for ch in changes:
            lines = _apply_text(lines, ch)
    except (Unpatchable, ValueError, IndexError):
        return None
    out = "\n".join(lines) + "\n"
    try:
        parsed = yaml.safe_load(out)
    except yaml.YAMLError:
        return None
    return out if parsed == apply(raw, changes) else None


@dataclass(frozen=True)
class Hunk:
    start: int            # first original line replaced, 1-based
    end: int              # last original line replaced, 1-based (inclusive)
    new: tuple[str, ...]  # the lines that replace them


def hunks(original: str, patched: str) -> list[Hunk]:
    """The edit as line replacements on the original, the shape a one-click suggestion needs."""
    a, b = original.rstrip("\n").split("\n"), patched.rstrip("\n").split("\n")
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        if i1 == i2:  # pure insertion: replace the line before it with itself plus the new lines
            if i1 == 0:
                out.append(Hunk(1, 1, tuple(b[j1:j2]) + (a[0],)))
            else:
                out.append(Hunk(i1, i1, (a[i1 - 1],) + tuple(b[j1:j2])))
        else:
            out.append(Hunk(i1 + 1, i2, tuple(b[j1:j2])))
    return out

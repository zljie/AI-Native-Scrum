#!/usr/bin/env python3
"""Resolve opt-in OpenSpec references without copying specifications or owning state.

The existing requirement-contract remains the AC/TC/Goal traceability record.
This module only resolves its selected external sections and required inputs.
It does not invoke OpenSpec, synchronize checkboxes, approve work or discover
semantic dependencies outside the selected Story documents.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
import re

from project_context import ContextError, MAX_BYTES, MAX_FILES, safe_path


SCHEMA = "openspec-binding/v1"
CONTRACT = "requirement-contract/v1"
FENCE = re.compile(r"^```json requirement-contract[ \t]*\n(.*?)^```[ \t]*$", re.M | re.S)
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---(?:\n|$)", re.S)
ITEM_ID = re.compile(r"[A-Z]+(?:-[A-Z]+)*-[0-9]+\Z")
CHANGE_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
VIEW_PREFIXES = {"ARCH", "AC", "UJ", "DEV", "DM", "UI", "PG", "BR"}


class OpenSpecBindingError(ValueError):
    def __init__(self, code, detail=""):
        self.code = code
        super().__init__(code + (": " + detail if detail else ""))


def fail(code, detail=""):
    raise OpenSpecBindingError(code, detail)


def source_path(root, name, must_exist=True):
    """Reuse Context Pack path/size boundaries, with one spelling per source."""
    try:
        path = safe_path(root, name, must_exist)
    except (ContextError, OSError) as exc:
        fail("OPENSPEC_SOURCE_PATH", str(exc) if isinstance(exc, ContextError) else "unreadable path")
    if Path(name).as_posix() != name:
        fail("OPENSPEC_SOURCE_PATH", "non-canonical path")
    return path


def read_source(root, name):
    try:
        return source_path(root, name).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        fail("OPENSPEC_SOURCE_UNREADABLE", name)


def load_story_contract(root, story_ref):
    """Read exactly one versioned contract; errors never include source text."""
    text = read_source(root, story_ref)
    blocks = FENCE.findall(text)
    if len(blocks) != 1:
        fail("OPENSPEC_STORY_CONTRACT_COUNT", story_ref)
    try:
        contract = json.loads(blocks[0])
    except ValueError:
        fail("OPENSPEC_STORY_CONTRACT_JSON", story_ref)
    if not isinstance(contract, dict) or contract.get("contract") != CONTRACT:
        fail("OPENSPEC_STORY_CONTRACT_VERSION", story_ref)
    return contract


def headings(text):
    """ATX headings outside fenced code and HTML comments, including boundaries."""
    text = re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.S)
    lines, found, fence = text.splitlines(), [], None
    for number, line in enumerate(lines):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if marker:
            run, suffix = marker.groups()
            if fence is None:
                fence = run
            elif run[0] == fence[0] and len(run) >= len(fence) and not suffix.strip():
                fence = None
            continue
        if fence is not None:
            continue
        match = re.match(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*$", line)
        if match:
            title = re.sub(r"[ \t]+#+[ \t]*$", "", match[2]).strip()
            found.append((len(match[1]), title, number))
    return lines, found


def section_end(selected, entries, size):
    return next((line for level, _, line in entries
                 if line > selected[2] and level <= selected[0]), size)


def unique_section(entries, title, ref, kind, level=None, start=-1, end=None):
    matches = [entry for entry in entries if entry[1] == title
               and (level is None or entry[0] == level)
               and entry[2] > start and (end is None or entry[2] < end)]
    if len(matches) != 1:
        fail("OPENSPEC_" + ("MISSING_" if not matches else "AMBIGUOUS_") + kind, ref)
    return matches[0]


def resolve_binding(root: Path, contract: dict) -> dict:
    """Resolve selected IDs; legacy contracts return disabled without filesystem IO."""
    empty = {"enabled": False, "change": None, "change_ref": None,
             "item_ids": [], "case_ids": [], "source_refs": []}
    if not isinstance(contract, dict):
        fail("OPENSPEC_CONTRACT_INVALID")
    if "openspec" not in contract:
        return empty
    binding = contract["openspec"]
    if not isinstance(binding, dict) or not {"schema", "change", "items"} <= set(binding) \
            or not set(binding) <= {"schema", "change", "change_ref", "context_refs", "items"}:
        fail("OPENSPEC_BINDING_FIELDS")
    if binding["schema"] != SCHEMA:
        fail("OPENSPEC_BINDING_SCHEMA")
    change = binding["change"]
    if not isinstance(change, str) or not CHANGE_ID.fullmatch(change):
        fail("OPENSPEC_CHANGE_ID")
    root = Path(root).resolve()
    active_ref = "openspec/changes/" + change
    change_ref = binding.get("change_ref", active_ref)
    if not isinstance(change_ref, str):
        fail("OPENSPEC_CHANGE_REF")
    if change_ref != active_ref:
        archived = re.fullmatch(r"openspec/changes/archive/([0-9]{4}-[0-9]{2}-[0-9]{2})-" + re.escape(change), change_ref)
        if not archived:
            fail("OPENSPEC_CHANGE_REF", change_ref)
        try:
            date.fromisoformat(archived[1])
        except ValueError:
            fail("OPENSPEC_ARCHIVE_DATE", change_ref)
    if change == "archive" or not source_path(root, change_ref, False).is_dir():
        fail("OPENSPEC_CHANGE_NOT_ACTIVE", change_ref)
    contexts = binding.get("context_refs", [])
    if not isinstance(contexts, list) or any(not isinstance(ref, str) for ref in contexts) \
            or len(contexts) != len(set(contexts)):
        fail("OPENSPEC_CONTEXT_REFS")
    items = binding["items"]
    if not isinstance(items, dict) or not items:
        fail("OPENSPEC_ITEMS_REQUIRED")
    refs, parsed = set(contexts), {}
    for item_id, selector in items.items():
        if not isinstance(item_id, str) or not ITEM_ID.fullmatch(item_id) \
                or (not item_id.startswith("TC-") and item_id.rsplit("-", 1)[0] not in VIEW_PREFIXES):
            fail("OPENSPEC_ITEM_ID")
        if not isinstance(selector, dict):
            fail("OPENSPEC_ITEM_FIELDS", item_id)
        keys = set(selector)
        wanted = {"ref", "requirement", "scenario"} if item_id.startswith("TC-") else {"ref", "requirement"}
        if keys != wanted and not (not item_id.startswith(("AC-", "TC-")) and keys == {"ref", "heading"}):
            fail("OPENSPEC_ITEM_FIELDS", item_id)
        if any(not isinstance(value, str) or not value.strip() or value != value.strip()
               or "\n" in value or "\r" in value for value in selector.values()):
            fail("OPENSPEC_ITEM_FIELDS", item_id)
        ref = selector["ref"]
        if not ref.startswith((change_ref + "/", "openspec/specs/")) or not ref.endswith(".md"):
            fail("OPENSPEC_ITEM_SCOPE", ref)
        if Path(ref).name == "tasks.md":
            fail("OPENSPEC_TASKS_NOT_BEHAVIOR", ref)
        if "requirement" in selector and not (ref.endswith("/spec.md") and "/specs/" in ref):
            fail("OPENSPEC_REQUIREMENT_SOURCE", ref)
        if ref not in parsed:
            parsed[ref] = headings(read_source(root, ref))
        lines, entries = parsed[ref]
        if "heading" in selector:
            selected = unique_section(entries, selector["heading"], ref, "HEADING")
        else:
            selected = unique_section(entries, "Requirement: " + selector["requirement"], ref, "REQUIREMENT", 3)
            if "scenario" in selector:
                end = section_end(selected, entries, len(lines))
                selected = unique_section(entries, "Scenario: " + selector["scenario"], ref, "SCENARIO", 4,
                                          start=selected[2], end=end)
        end = section_end(selected, entries, len(lines))
        if not any(line.strip() and not re.match(r"^ {0,3}#{1,6}[ \t]", line)
                   for line in lines[selected[2] + 1:end]):
            fail("OPENSPEC_EMPTY_SECTION", ref)
        refs.add(ref)
    for optional in ("openspec/config.yaml", change_ref + "/.openspec.yaml"):
        path = root / optional
        if path.exists() or path.is_symlink():
            refs.add(optional)
    if len(refs) > MAX_FILES:
        fail("OPENSPEC_SOURCE_LIMIT")
    for ref in sorted(refs):
        if Path(ref).name == "tasks.md":
            fail("OPENSPEC_TASKS_NOT_BEHAVIOR", ref)
        if ref.startswith("openspec/changes/") and not ref.startswith(change_ref + "/"):
            fail("OPENSPEC_CONTEXT_SCOPE", ref)
        source_path(root, ref)
    return {"enabled": True, "change": change, "change_ref": change_ref, "item_ids": sorted(items),
            "case_ids": sorted(item for item in items if item.startswith("TC-")), "source_refs": sorted(refs)}


def header_field(text, key):
    header = FRONTMATTER.match(text)
    found = re.search(rf"^{re.escape(key)}:[ \t]*(.*?)[ \t]*$", header[1], re.M) if header else None
    return found[1].strip().strip("\"'") if found else ""


def find_workitem(root, wanted):
    matches = []
    folder = root / "wiki/workitems"
    for path in sorted(folder.rglob("*.md")) if folder.is_dir() else []:
        ref = path.relative_to(root).as_posix()
        try:
            # Discovery only reads bounded frontmatter. Large/unreadable bodies
            # unrelated to this Task must not enable an OpenSpec restriction.
            candidate = source_path(root, ref, False)
            if not candidate.is_file():
                continue
            with candidate.open("rb") as stream:
                first = stream.readline(6)
                header, remaining, complete = [], MAX_BYTES, False
                if first in (b"---\n", b"---\r\n"):
                    while remaining:
                        line = stream.readline(remaining)
                        if not line:
                            break
                        remaining -= len(line)
                        if line.rstrip(b"\r\n") == b"---":
                            complete = True
                            break
                        header.append(line)
            prefix = b"".join(header).decode("utf-8", errors="replace")
            identity = re.search(r"^id:[ \t]*(.*?)[ \t]*$", prefix, re.M) if complete else None
            hinted_id = identity[1].strip().strip("\"'") if identity else path.stem
        except (OpenSpecBindingError, OSError):
            # Never follow an unrelated symlink to discover its metadata.
            # An explicitly named target still receives the strict rejection.
            if path.stem == wanted:
                read_source(root, ref)
            continue
        if hinted_id != wanted:
            continue
        text = read_source(root, ref)
        if (header_field(text, "id") or path.stem) == wanted:
            matches.append((ref, text))
    if len(matches) > 1:
        fail("OPENSPEC_WORKITEM_AMBIGUOUS", wanted)
    return matches[0] if matches else None


def evidence_inputs(root: Path, task: str, covers: list[str]) -> list[str]:
    """Return bound Story + sources, including a Task's opt-in parent Story.

    Existing work without an OpenSpec binding returns no additional inputs.
    Callers compare these with recorded inputs so older evidence lacking a newly
    required source cannot remain CURRENT. This function never changes files.
    """
    root = Path(root).resolve()
    stories = {case.split("#", 1)[0] for case in covers if case.startswith(("STORY-", "BUG-"))}
    task_item = find_workitem(root, task)
    if task_item:
        parent = header_field(task_item[1], "parent_story")
        if parent:
            stories.add(parent)
    refs = set()
    for story_id in sorted(stories):
        item = find_workitem(root, story_id)
        if not item:
            continue
        story_ref, text = item
        blocks = FENCE.findall(text)
        # Do not change how old, unbound contracts are handled. A malformed
        # opt-in contract is an error, never a reason to silently disable binding.
        opted_in = False
        for block in blocks:
            try:
                candidate = json.loads(block)
            except ValueError:
                opted_in |= bool(re.search(r'"openspec"\s*:', block))
            else:
                opted_in |= isinstance(candidate, dict) and "openspec" in candidate
        if not opted_in:
            continue
        contract = load_story_contract(root, story_ref)
        resolved = resolve_binding(root, contract)
        if resolved["enabled"]:
            refs.add(story_ref)
            refs.update(resolved["source_refs"])
    return sorted(refs)

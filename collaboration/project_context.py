#!/usr/bin/env python3
"""V1.5 project context snapshot: evidence-bound inventory, not a semantic classifier.

This tool reads only explicitly supplied repository-relative files. It does not
invoke a model, authorize delegation, inspect secrets, or infer database needs.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import uuid

SCHEMA = "project-context-pack/v1"
CATEGORIES = ("architecture", "database", "interfaces", "implementation", "tests", "requirements")
BLOCKED = {".git", ".env", ".ssh", ".ai", ".claude", ".codex", "node_modules", "secrets", "credentials"}
MAX_BYTES = 2_000_000
MAX_FILES = 80
SHA = re.compile(r"[0-9a-f]{64}\Z")


class ContextError(ValueError):
    pass


def fail(code):
    raise ContextError(code)


def safe_path(root: Path, name: str, must_exist=True) -> Path:
    if not isinstance(name, str) or not name or len(name) > 300 or "\\" in name or "\x00" in name:
        fail("INVALID_PATH")
    relative = Path(name)
    if relative.is_absolute() or any(x in ("", ".", "..") for x in relative.parts):
        fail("UNSAFE_PATH")
    if any(x in BLOCKED or x.startswith(".env.") or x.endswith((".pem", ".key", ".p12")) for x in relative.parts):
        fail("SENSITIVE_PATH")
    original = root / relative
    if any(p.is_symlink() for p in [original, *list(original.parents)[:-1]] if p != root):
        fail("SYMLINK_REF")
    resolved = original.resolve()
    if not resolved.is_relative_to(root):
        fail("PATH_ESCAPE")
    if must_exist:
        if not resolved.is_file() or resolved.is_symlink():
            fail("MISSING_FILE")
        if resolved.stat().st_size > MAX_BYTES:
            fail("FILE_TOO_LARGE")
    return resolved


def load_spec(root: Path, name: str) -> dict:
    path = safe_path(root, name)
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeError, ValueError):
        fail("INVALID_SPEC")
    if not isinstance(spec, dict) or set(spec) != {"schema", "goal_ref", "task_ref", "sources"}:
        fail("SPEC_FIELDS")
    if spec["schema"] != "project-context-request/v1":
        fail("SPEC_SCHEMA")
    for field in ("goal_ref", "task_ref"):
        safe_path(root, spec[field])
    sources = spec["sources"]
    if not isinstance(sources, dict) or set(sources) != set(CATEGORIES):
        fail("SOURCE_CATEGORIES")
    paths = []
    for category in CATEGORIES:
        entries = sources[category]
        if not isinstance(entries, list) or any(not isinstance(x, str) for x in entries):
            fail("SOURCE_LIST")
        paths.extend(entries)
    if len(paths) > MAX_FILES or len(paths) != len(set(paths)):
        fail("SOURCE_LIMIT_OR_DUPLICATE")
    if not paths:
        fail("NO_SOURCES")
    return spec


def fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bound_story_inputs(root: Path, task_ref: str, story_ref=None) -> list[str]:
    """Current opt-in specification dependencies, including newly added config.

    Reuse the resolver rather than introducing a second manifest. Legacy tasks
    have no extra dependencies; callers still hash the explicit source files.
    """
    sys.dont_write_bytecode = True
    from openspec_binding import OpenSpecBindingError, evidence_inputs, header_field
    try:
        task_id = header_field(safe_path(root, task_ref).read_text(encoding="utf-8"), "id")
        covers = []
        if story_ref:
            story_id = header_field(safe_path(root, story_ref).read_text(encoding="utf-8"), "id")
            if story_id:
                covers.append(story_id + "#binding")
        return evidence_inputs(root, task_id, covers) if task_id or covers else []
    except OpenSpecBindingError as exc:
        fail(str(exc))


def snapshot(root: Path, spec_ref: str) -> dict:
    spec = load_spec(root, spec_ref)
    required = set(bound_story_inputs(root, spec["task_ref"]))
    supplied = {name for names in spec["sources"].values() for name in names}
    if required - supplied:
        fail("OPENSPEC_CONTEXT_INPUTS_MISSING: " + ", ".join(sorted(required - supplied)))
    sources = {}
    for category in CATEGORIES:
        sources[category] = [
            {"ref": name, "sha256": fingerprint(safe_path(root, name)),
             "size_bytes": safe_path(root, name).stat().st_size}
            for name in spec["sources"][category]
        ]
    dependencies = {name: fingerprint(safe_path(root, name))
                    for name in (spec_ref, spec["goal_ref"], spec["task_ref"])}
    return {
        "schema": SCHEMA,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "request_ref": spec_ref,
        "goal_ref": spec["goal_ref"],
        "task_ref": spec["task_ref"],
        "dependencies": dependencies,
        "sources": sources,
        "classification": "not_performed",
        "agent_dispatch": "not_performed",
        "authorization": "not_granted"
    }


def validate(root: Path, pack: dict) -> dict:
    if not isinstance(pack, dict) or pack.get("schema") != SCHEMA:
        fail("PACK_SCHEMA")
    if pack.get("classification") != "not_performed" or pack.get("authorization") != "not_granted" or pack.get("agent_dispatch") != "not_performed":
        fail("PACK_AUTHORITY")
    expected = pack.get("dependencies")
    if not isinstance(expected, dict) or not expected:
        fail("PACK_DEPENDENCIES")
    identity = (pack.get("request_ref"), pack.get("goal_ref"), pack.get("task_ref"))
    if any(not isinstance(name, str) or not name for name in identity):
        fail("PACK_REFERENCES")
    # A pack must cover exactly the request, Goal and Task that produced it.
    # Merely hashing a subset would allow an omitted dependency to look current.
    if len(set(identity)) != 3 or set(expected) != set(identity):
        fail("PACK_DEPENDENCIES")
    try:
        spec_current = fingerprint(safe_path(root, identity[0])) == expected[identity[0]]
    except (ContextError, OSError):
        spec_current = False
    refs = dict(expected)
    sizes = {}
    sources = pack.get("sources")
    if not isinstance(sources, dict) or set(sources) != set(CATEGORIES):
        fail("PACK_SOURCES")
    for category in CATEGORIES:
        if not isinstance(sources[category], list):
            fail("PACK_SOURCES")
        for entry in sources[category]:
            if not isinstance(entry, dict) or set(entry) != {"ref", "sha256", "size_bytes"}:
                fail("PACK_ENTRY")
            if not isinstance(entry["ref"], str) or not entry["ref"]:
                fail("PACK_REF")
            if entry["ref"] in refs:
                fail("PACK_DUPLICATE")
            if type(entry["size_bytes"]) is not int or entry["size_bytes"] < 0 or entry["size_bytes"] > MAX_BYTES:
                fail("PACK_SIZE")
            refs[entry["ref"]] = entry["sha256"]
            sizes[entry["ref"]] = entry["size_bytes"]
    if len(sizes) > MAX_FILES or not sizes:
        fail("PACK_SOURCE_LIMIT")
    # Only compare inventories while the request is unchanged. When the
    # request itself drifted, preserve the existing stale-pack diagnostic.
    if spec_current:
        spec = load_spec(root, identity[0])
        if spec["goal_ref"] != identity[1] or spec["task_ref"] != identity[2]:
            fail("PACK_REFERENCE_MISMATCH")
        for category in CATEGORIES:
            if [item["ref"] for item in sources[category]] != spec["sources"][category]:
                fail("PACK_SOURCE_MISMATCH")
    changed = []
    # A source introduced after the pack was built is not present in its old
    # hashes. Re-resolve the bound Story so a newly effective config cannot hide.
    try:
        changed.extend(sorted(set(bound_story_inputs(root, identity[2])) - set(refs)))
    except (ContextError, OSError, UnicodeError):
        changed.append(identity[2])
    for name, expected_hash in refs.items():
        if not isinstance(expected_hash, str) or not SHA.fullmatch(expected_hash):
            fail("PACK_DIGEST")
        try:
            path = safe_path(root, name)
            actual = fingerprint(path)
        except (ContextError, OSError):
            changed.append(name)
            continue
        if actual != expected_hash:
            changed.append(name)
        elif name in sizes and path.stat().st_size != sizes[name]:
            fail("PACK_SIZE_MISMATCH")
    return {"schema": "project-context-check/v1", "current": not changed,
            "changed_refs": list(dict.fromkeys(changed)), "checked_files": len(refs),
            "delegation_authorized": False}


def write_once(root: Path, output: str, data: dict):
    path = safe_path(root, output, False)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() or path.is_symlink():
        fail("OUTPUT_EXISTS")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", default=".")
    sub = p.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("--spec", required=True)
    build.add_argument("--output", required=True)
    check = sub.add_parser("check")
    check.add_argument("--pack", required=True)
    args = p.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        if args.command == "build":
            data = snapshot(root, args.spec)
            write_once(root, args.output, data)
            print(json.dumps({"pack_ref": args.output, "source_count": sum(map(len, data["sources"].values())),
                              "dispatch": "not_performed"}))
            return 0
        pack = json.loads(safe_path(root, args.pack).read_text(encoding="utf-8"))
        result = validate(root, pack)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["current"] else 1
    except (ContextError, OSError, UnicodeError, ValueError) as exc:
        print("CONTEXT_ERROR " + (str(exc) if isinstance(exc, ContextError) else "INVALID_INPUT"), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Inspect a pinned OpenSpec CLI or extend an existing ANS Context Pack request.

This optional adapter owns no execution state. Inspection never applies tasks,
syncs specs, archives changes, installs tools or authorizes work. Context output
uses project-context-request/v1 and the existing write-once file boundary.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
from project_context import ContextError, MAX_BYTES, MAX_FILES, load_spec, safe_path, write_once
from openspec_binding import (
    CHANGE_ID, OpenSpecBindingError, header_field, load_story_contract, resolve_binding,
)


SUPPORTED_CLI_VERSION = "2.3.0"


class BridgeError(ValueError):
    def __init__(self, code, *, command=None, exit_code=None):
        self.code, self.command, self.exit_code = code, command, exit_code
        super().__init__(code)


def cli_result(root, executable, args, *, parse=True):
    # An argv list prevents change IDs, paths or CLI output becoming shell code.
    environment = dict(os.environ, OPENSPEC_TELEMETRY="0", CI="1")
    try:
        result = subprocess.run([executable, *args], cwd=root, capture_output=True,
                                text=True, timeout=45, env=environment)
    except FileNotFoundError:
        raise BridgeError("OPENSPEC_CLI_NOT_FOUND") from None
    except subprocess.TimeoutExpired:
        raise BridgeError("OPENSPEC_CLI_TIMEOUT", command=args) from None
    except (OSError, UnicodeError):
        raise BridgeError("OPENSPEC_CLI_UNAVAILABLE", command=args) from None
    if len(result.stdout.encode("utf-8")) > MAX_BYTES:
        raise BridgeError("OPENSPEC_CLI_OUTPUT_TOO_LARGE", command=args, exit_code=result.returncode)
    if not parse:
        return result.returncode, result.stdout.strip()
    try:
        data = json.loads(result.stdout)
    except ValueError:
        raise BridgeError("OPENSPEC_CLI_INVALID_JSON", command=args, exit_code=result.returncode) from None
    if not isinstance(data, dict):
        raise BridgeError("OPENSPEC_CLI_CONTRACT", command=args, exit_code=result.returncode)
    return result.returncode, data


def project_ref(root, value):
    if not isinstance(value, str) or not Path(value).is_absolute():
        raise BridgeError("OPENSPEC_CLI_PATH_CONTRACT")
    try:
        relative = Path(value).relative_to(root).as_posix()
    except ValueError:
        raise BridgeError("OPENSPEC_CLI_PROJECT_MISMATCH") from None
    safe_path(root, relative)
    return relative


def check_root(root, data):
    location = data.get("root")
    if not isinstance(location, dict) or location.get("path") != str(root):
        raise BridgeError("OPENSPEC_CLI_PROJECT_MISMATCH")


def inspect_change(root, change, cli):
    if not CHANGE_ID.fullmatch(change):
        raise BridgeError("OPENSPEC_CHANGE_ID")
    change_ref = "openspec/changes/" + change
    if not safe_path(root, change_ref, False).is_dir():
        raise BridgeError("OPENSPEC_CHANGE_NOT_ACTIVE")
    executable = shutil.which(cli)
    if not executable:
        raise BridgeError("OPENSPEC_CLI_NOT_FOUND")
    code, version = cli_result(root, executable, ["--version"], parse=False)
    if code or version != SUPPORTED_CLI_VERSION:
        raise BridgeError("OPENSPEC_CLI_VERSION_UNSUPPORTED", command=["--version"], exit_code=code)
    commands = {
        "status": ["status", "--change", change, "--json"],
        "apply": ["instructions", "apply", "--change", change, "--json"],
        "validate": ["validate", change, "--type", "change", "--strict", "--json"],
    }
    outputs, exits = {}, {}
    for name, command in commands.items():
        code, data = cli_result(root, executable, command)
        if code and name != "validate":
            raise BridgeError("OPENSPEC_CLI_COMMAND_FAILED", command=command, exit_code=code)
        check_root(root, data)
        outputs[name], exits[name] = data, code
    status, apply, validation = (outputs[name] for name in ("status", "apply", "validate"))
    expected_dir = str(root / change_ref)
    if status.get("changeName") != change or apply.get("changeName") != change \
            or status.get("changeRoot") != expected_dir or apply.get("changeDir") != expected_dir:
        raise BridgeError("OPENSPEC_CLI_CHANGE_MISMATCH")
    if status.get("schemaName") != "spec-driven" or apply.get("schemaName") != "spec-driven":
        raise BridgeError("OPENSPEC_SCHEMA_UNSUPPORTED")
    state = apply.get("state")
    if state not in ("ready", "blocked", "all_done"):
        raise BridgeError("OPENSPEC_CLI_STATE_CONTRACT")
    contexts = apply.get("contextFiles")
    if not isinstance(contexts, dict) or any(not isinstance(value, list) for value in contexts.values()):
        raise BridgeError("OPENSPEC_CLI_CONTEXT_CONTRACT")
    context_refs = {}
    for kind, paths in contexts.items():
        context_refs[kind] = [project_ref(root, path) for path in paths]
        if any(not ref.startswith(change_ref + "/") for ref in context_refs[kind]):
            raise BridgeError("OPENSPEC_CLI_CHANGE_MISMATCH")
    tasks = apply.get("tasks")
    if not isinstance(tasks, list):
        raise BridgeError("OPENSPEC_CLI_TASK_CONTRACT")
    task_refs = []
    for task in tasks:
        if not isinstance(task, dict) or not isinstance(task.get("id"), str) \
                or type(task.get("done")) is not bool or type(task.get("line")) is not int \
                or task["line"] < 1 or not isinstance(task.get("description"), str):
            raise BridgeError("OPENSPEC_CLI_TASK_CONTRACT")
        reference = project_ref(root, task.get("sourcePath"))
        if not reference.startswith(change_ref + "/"):
            raise BridgeError("OPENSPEC_CLI_CHANGE_MISMATCH")
        task_refs.append({"id": task["id"], "description": task["description"],
                          "checked": task["done"], "ref": reference, "line": task["line"]})
    items = validation.get("items")
    if validation.get("version") != "1.0" or not isinstance(items, list) or len(items) != 1 \
            or not isinstance(items[0], dict) or items[0].get("id") != change \
            or items[0].get("type") != "change" or type(items[0].get("valid")) is not bool:
        raise BridgeError("OPENSPEC_CLI_VALIDATION_CONTRACT")
    valid = exits["validate"] == 0 and items[0]["valid"]
    return {
        "schema": "openspec-inspection/v1", "change": change, "cli_version": version,
        "upstream_state": state, "structural_validation": "PASS" if valid else "FAIL",
        "cli_exit_codes": exits, "context_refs": context_refs, "tasks": task_refs,
        "missing_prerequisites": apply.get("missingPrerequisites", []),
        "validation_issues": items[0].get("issues", []),
        "execution_authorized": False, "implementation_verified": False,
        "business_accepted": False, "agent_dispatch": "not_performed",
    }, 0 if valid and state != "blocked" else 1


def context_request(root, story_ref, spec_ref, output):
    original = load_spec(root, spec_ref)
    for names in original["sources"].values():
        for name in names:
            safe_path(root, name)
    contract = load_story_contract(root, story_ref)
    binding = resolve_binding(root, contract)
    if not binding["enabled"]:
        raise BridgeError("OPENSPEC_NOT_ENABLED")
    story_id = header_field(safe_path(root, story_ref).read_text(), "id")
    parent = header_field(safe_path(root, original["task_ref"]).read_text(), "parent_story")
    goal_id = header_field(safe_path(root, original["goal_ref"]).read_text(), "id")
    links = contract.get("links", {})
    if not isinstance(links, dict) or any(not isinstance(link, dict) or not isinstance(link.get("goal", []), list)
                                          for link in links.values()):
        raise BridgeError("OPENSPEC_WORKITEM_BINDING_MISMATCH")
    linked_goals = {value.split("#", 1)[0] for link in links.values()
                    for value in link.get("goal", []) if isinstance(value, str)}
    if not story_id.startswith(("STORY-", "BUG-")) or parent != story_id or goal_id not in linked_goals:
        raise BridgeError("OPENSPEC_WORKITEM_BINDING_MISMATCH")
    sources = original["sources"]
    existing = {ref for refs in sources.values() for ref in refs}
    required = set(binding["source_refs"]) | {story_ref}
    architecture = {selector["ref"] for item, selector in contract["openspec"]["items"].items()
                    if item.startswith("ARCH-")}
    for ref in sorted(required - existing):
        sources["architecture" if ref in architecture else "requirements"].append(ref)
    all_refs = [ref for refs in sources.values() for ref in refs]
    if len(all_refs) > MAX_FILES or set(all_refs) & {original["goal_ref"], original["task_ref"], output}:
        raise BridgeError("OPENSPEC_CONTEXT_SOURCE_CONFLICT")
    write_once(root, output, original)
    return {"request_ref": output, "change": binding["change"], "source_count": len(all_refs),
            "added_refs": sorted(required - existing), "dispatch": "not_performed"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    commands = parser.add_subparsers(dest="command", required=True)
    inspect = commands.add_parser("inspect", help="read-only fixed-version CLI preflight; no execution approval")
    inspect.add_argument("--change", required=True)
    inspect.add_argument("--cli", default="openspec", help="installed 2.3.0 executable; no automatic installation")
    context = commands.add_parser("context", help="write a new existing-format Context Pack request")
    context.add_argument("--story", required=True)
    context.add_argument("--spec", required=True)
    context.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        if args.command == "inspect":
            result, code = inspect_change(root, args.change, args.cli)
        else:
            result, code = context_request(root, args.story, args.spec, args.output), 0
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return code
    except (BridgeError, OpenSpecBindingError, ContextError, OSError, UnicodeError, ValueError) as exc:
        error = {"error": str(exc) if isinstance(exc, (BridgeError, OpenSpecBindingError, ContextError))
                 else "OPENSPEC_INPUT_ERROR", "execution_authorized": False}
        if isinstance(exc, BridgeError) and exc.command is not None:
            error.update(command=exc.command, upstream_exit_code=exc.exit_code)
        print(json.dumps(error, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

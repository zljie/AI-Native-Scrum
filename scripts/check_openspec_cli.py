#!/usr/bin/env python3
"""Run the pinned upstream OpenSpec CLI through ANS's existing evidence tools.

All commands run in a disposable project. This verifies real CLI compatibility
and deterministic framework behavior, not an authenticated coding host or native
sub-agent lifecycle. The CLI must already be installed; this script downloads
nothing and changes no global tool configuration.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from openspec_fixture import CHANGE, CHANGE_REF, COVERS, GOAL_REF, REQUEST_REF, SPEC_REF, STORY_REF, TASK_REF, fixture_contract, setup_project, write_story


REPO = Path(__file__).resolve().parents[1]
VERSION = "2.3.0"
DEFAULT_CLI = REPO / "examples/openspec-integration/toolchain/node_modules/.bin/openspec"
SOURCE_PATHS = (
    "initdir.sh", "00_AI_WARMUP.md",
    "collaboration/openspec_binding.py", "collaboration/openspec_bridge.py",
    "collaboration/project_context.py", "collaboration/agent_collaboration.py",
    "collaboration/embed.py", "collaboration/openspec_skill.md",
    "collaboration/test_openspec_binding.py", "collaboration/test_openspec_integration.py",
    "docs/openspec-integration.md",
    "scripts/check_bootstrap.py", "scripts/openspec_fixture.py", "scripts/check_openspec_cli.py",
    "examples/report_subscription/__init__.py", "examples/report_subscription/service.py",
    "examples/report_subscription/cli.py", "examples/report_subscription/tests/test_service.py",
    "examples/report_subscription/scenarios/feature.json",
    "examples/report_subscription/scenarios/bugfix.json",
    "examples/report_subscription/scenarios/change_request.json",
    "examples/openspec-integration/toolchain/package.json",
    "examples/openspec-integration/toolchain/package-lock.json",
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_provenance():
    """Record the tested source bytes separately from the eventual report commit."""
    commit, dirty = None, None
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO,
                              capture_output=True, text=True, timeout=10)
        status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=normal"],
                                cwd=REPO, capture_output=True, text=True, timeout=10)
        if head.returncode == 0:
            commit = head.stdout.strip() or None
        if status.returncode == 0:
            dirty = bool(status.stdout)
    except (OSError, subprocess.SubprocessError):
        pass
    hashes = {}
    for ref in SOURCE_PATHS:
        try:
            hashes[ref] = digest(REPO / ref)
        except OSError:
            hashes[ref] = None
    return {"git_commit": commit, "git_dirty": dirty, "sha256": hashes}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class Run:
    def __init__(self, output):
        self.output = output
        self.commands = []
        self.checks = []
        # Per-process documented options; no global settings are written.
        self.env = {**os.environ, "OPENSPEC_TELEMETRY": "0", "OPENSPEC_NO_UPDATE_CHECK": "1", "CI": "1", "NO_COLOR": "1"}

    def command(self, label, command, root, expected=0):
        command = [str(arg) for arg in command]
        started = time.monotonic()
        result = subprocess.run(command, cwd=root, env=self.env, capture_output=True, text=True, timeout=120)
        record = {
            "label": label, "command": command, "cwd": str(root),
            "exit_code": result.returncode, "expected_exit": expected,
            "duration_seconds": round(time.monotonic() - started, 3),
            "stdout": result.stdout, "stderr": result.stderr,
        }
        self.commands.append(record)
        if self.output:
            (self.output / f"{len(self.commands):02d}-{label}.json").write_text(json.dumps(record, indent=2) + "\n")
        require(result.returncode == expected,
                f"{label}: exit {result.returncode}, expected {expected}\n{result.stdout}\n{result.stderr}")
        return result.stdout

    def check(self, label, condition):
        require(condition, label)
        self.checks.append(label)
        print("PASS " + label, flush=True)


def exercise(run, cli, root):
    upstream = lambda label, *args, expected=0: run.command(label, [cli, *args], root, expected)
    tool = lambda label, name, *args, expected=0: run.command(
        label, [sys.executable, root / ".ai/tools" / name, "--root", root, *args], root, expected)
    version = upstream("version", "--version").strip()
    require(version == VERSION, f"OpenSpec {VERSION} required; received {version!r}")
    run.command("bootstrap", ["bash", REPO / "initdir.sh"], root)
    upstream("openspec-init", "init", "--tools", "none", "--scope", "project", "--no-animation")
    empty = json.loads(upstream("empty-status", "status", "--json"))
    run.check("empty project is not a completed change", empty.get("changes") == [])
    missing = json.loads(upstream("missing-status", "status", "--change", "missing-change", "--json", expected=1))
    run.check("missing change preserves upstream error", missing["status"][0]["severity"] == "error")
    upstream("new-change", "new", "change", CHANGE, "--schema", "spec-driven")
    blocked = json.loads(upstream("blocked-apply", "instructions", "apply", "--change", CHANGE, "--json"))
    run.check("zero exit does not hide blocked apply", blocked["state"] == "blocked")
    blocked_inspection = json.loads(tool("bridge-blocked", "openspec_bridge.py", "inspect", "--change", CHANGE, "--cli", cli, expected=1))
    run.check("ANS bridge reports blocked upstream state", blocked_inspection["upstream_state"] == "blocked"
              and blocked_inspection["execution_authorized"] is False)
    fixture = setup_project(root, bootstrap=False)
    validation = json.loads(upstream("strict-validation", "validate", CHANGE, "--type", "change", "--strict", "--json"))
    run.check("real upstream strict validation passes the selected change", validation["items"][0]["valid"] is True)
    status = json.loads(upstream("planning-status", "status", "--change", CHANGE, "--json"))
    apply = json.loads(upstream("apply-instructions", "instructions", "apply", "--change", CHANGE, "--json"))
    shown = json.loads(upstream("show-change", "show", CHANGE, "--type", "change", "--json"))
    run.check("v2.3.0 JSON paths and task locations are understood",
              status["planningHome"]["root"] == str(root) and apply["state"] == "ready"
              and all(isinstance(paths, list) for paths in apply["contextFiles"].values())
              and all("sourcePath" in task and "line" in task for task in apply["tasks"])
              and shown["id"] == CHANGE and shown["deltaCount"] == 1)

    inspected = json.loads(tool("bridge-inspect", "openspec_bridge.py", "inspect", "--change", CHANGE, "--cli", cli))
    run.check("installed ANS bridge consumes the real upstream CLI without granting authority",
              inspected["cli_version"] == VERSION and inspected["upstream_state"] == "ready"
              and inspected["structural_validation"] == "PASS"
              and inspected["cli_exit_codes"] == {"status": 0, "apply": 0, "validate": 0}
              and inspected["execution_authorized"] is False and inspected["implementation_verified"] is False
              and inspected["business_accepted"] is False and inspected["agent_dispatch"] == "not_performed")
    ready = tool("requirements-ready", "check_requirements.py")
    run.check("ANS resolves AC and TC without duplicated Story prose", "STORY-001 READY" in ready
              and "### Requirement:" not in (root / STORY_REF).read_text()
              and "## AC-01" not in (root / STORY_REF).read_text())

    tasks_path = root / CHANGE_REF / "tasks.md"
    task_before = (root / TASK_REF).read_bytes()
    goal_before = (root / GOAL_REF).read_bytes()
    tasks_path.write_text(tasks_path.read_text().replace("- [ ]", "- [x]"))
    all_done = json.loads(upstream("checkboxes-all-done", "instructions", "apply", "--change", CHANGE, "--json"))
    done_inspection = json.loads(tool("bridge-all-done", "openspec_bridge.py", "inspect", "--change", CHANGE, "--cli", cli))
    no_evidence = tool("checkboxes-no-evidence", "evidence.py", "verify")
    acceptance = tool("checkboxes-no-acceptance", "check_acceptance.py")
    run.check("all_done cannot create ANS execution evidence or business acceptance",
              all_done["state"] == "all_done" and done_inspection["upstream_state"] == "all_done"
              and done_inspection["implementation_verified"] is False and done_inspection["business_accepted"] is False
              and "TASK-001 NONE" in no_evidence
              and "GOAL-001 GAPS" in acceptance
              and (root / TASK_REF).read_bytes() == task_before and (root / GOAL_REF).read_bytes() == goal_before)

    bound_request = "intake/openspec-bound-context-request.json"
    tool("context-request", "openspec_bridge.py", "context", "--story", STORY_REF,
         "--spec", REQUEST_REF, "--output", bound_request)
    request = json.loads((root / bound_request).read_text())
    source_refs = {ref for refs in request["sources"].values() for ref in refs}
    required_sources = {STORY_REF, SPEC_REF, "openspec/config.yaml", f"{CHANGE_REF}/.openspec.yaml"}
    run.check("existing Context Pack request includes specification and config versions", required_sources <= source_refs)
    pack_ref = "generated/openspec-context-pack.json"
    tool("context-build", "project_context.py", "build", "--spec", bound_request, "--output", pack_ref)
    current = json.loads(tool("context-current", "project_context.py", "check", "--pack", pack_ref))
    run.check("existing Context Pack is current without authorizing dispatch", current["current"] is True and current["delegation_authorized"] is False)

    verify = tool("execute-existing-tests", "evidence.py", "run", "--task", "TASK-001", "--phase", "verify",
                  "--tests", fixture["test_ref"], "--covers", *COVERS,
                  "--inputs", *fixture["inputs"], "--", *fixture["test_command"])
    run.check("existing service tests produce actual VERIFY evidence", "VERIFY recorded" in verify)
    evidence_records = sorted((root / "raw/evidence/TASK-001").glob("*.json"))
    latest = json.loads(evidence_records[-1].read_text())
    recorded_inputs = {item["path"] for item in latest["inputs"]}
    test_output = (root / latest["log"]).read_text()
    run.check("evidence automatically hashes selected OpenSpec sources", required_sources <= recorded_inputs
              and set(latest["covers"]) == set(COVERS) and latest["exit_code"] == 0
              and "Ran 7 tests" in test_output and "OK" in test_output)
    verified = tool("evidence-current", "evidence.py", "verify")
    acceptance = tool("acceptance-engineering-only", "check_acceptance.py")
    run.check("current evidence remains distinct from human acceptance", "TASK-001 CURRENT" in verified
              and "AC-01 COVERED" in acceptance and (root / GOAL_REF).read_bytes() == goal_before)

    original_spec = (root / SPEC_REF).read_bytes()
    (root / SPEC_REF).write_text((root / SPEC_REF).read_text().replace("10-500 character limit", "20-500 character limit"))
    stale = tool("evidence-spec-drift", "evidence.py", "verify")
    drift = json.loads(tool("context-spec-drift", "project_context.py", "check", "--pack", pack_ref, expected=1))
    run.check("specification drift invalidates both existing evidence and Context Pack",
              "TASK-001 STALE" in stale and SPEC_REF in stale
              and drift["current"] is False and SPEC_REF in drift["changed_refs"])
    (root / TASK_REF).write_text(task_before.decode().replace("status: in_progress", "status: done"))
    rejected = tool("done-with-stale-evidence", "evidence.py", "verify", expected=1)
    run.check("done cannot override stale specification evidence", "DONE_WITHOUT_CURRENT_GREEN" in rejected)
    (root / TASK_REF).write_bytes(task_before)
    (root / SPEC_REF).write_bytes(original_spec)

    # Real CLI structure validation rejects a damaged scenario even though file
    # existence alone still reports complete planning artifacts.
    (root / SPEC_REF).write_text(original_spec.decode().replace("#### Scenario:", "### Example:"))
    bad = json.loads(upstream("invalid-spec-validation", "validate", CHANGE, "--type", "change", "--strict", "--json", expected=1))
    still_present = json.loads(upstream("invalid-spec-status", "status", "--change", CHANGE, "--json"))
    invalid_inspection = json.loads(tool("bridge-invalid-spec", "openspec_bridge.py", "inspect", "--change", CHANGE, "--cli", cli, expected=1))
    run.check("artifact existence cannot substitute for strict spec validation",
              bad["items"][0]["valid"] is False and still_present["isPlanningComplete"] is True
              and invalid_inspection["structural_validation"] == "FAIL" and invalid_inspection["cli_exit_codes"]["validate"] == 1)
    (root / SPEC_REF).write_bytes(original_spec)

    protected = [STORY_REF, TASK_REF, GOAL_REF, SPEC_REF, "openspec/config.yaml", "AGENTS.md", "schema/policies.yaml"]
    (root / "AGENTS.md").write_text((root / "AGENTS.md").read_text() + "\nProject-local fixture customization.\n")
    (root / "schema/policies.yaml").write_text((root / "schema/policies.yaml").read_text() + "\n# Project-local fixture customization.\n")
    protected_hashes = {ref: digest(root / ref) for ref in protected}
    run.command("bootstrap-upgrade-preview", ["bash", REPO / "initdir.sh", "--upgrade"], root)
    run.command("bootstrap-upgrade-apply", ["bash", REPO / "initdir.sh", "--upgrade", "--apply"], root)
    run.check("bootstrap upgrade preserves project specifications and customizations",
              all(digest(root / ref) == expected for ref, expected in protected_hashes.items()))

    archive_root = root / "openspec/changes/archive"
    old_archives = set(archive_root.iterdir()) if archive_root.exists() else set()
    upstream("archive-change", "archive", CHANGE, "--yes")
    new_archives = set(archive_root.iterdir()) - old_archives
    require(len(new_archives) == 1, "CLI archive must create one identifiable fixture directory")
    archive_ref = new_archives.pop().relative_to(root).as_posix()
    upstream("archived-status", "status", "--change", CHANGE, "--json", expected=1)
    archived_requirement = tool("archived-requirements", "check_requirements.py", expected=1)
    archived_evidence = tool("archived-evidence", "evidence.py", "verify")
    archived_pack = json.loads(tool("archived-context", "project_context.py", "check", "--pack", pack_ref, expected=1))
    run.check("archiving cannot keep old active-change bindings current",
              "OPENSPEC_CHANGE_NOT_ACTIVE" in archived_requirement
              and "TASK-001 STALE" in archived_evidence and archived_pack["current"] is False)
    run.check("archive leaves ANS Task and Goal authority unchanged",
              (root / TASK_REF).read_bytes() == task_before and (root / GOAL_REF).read_bytes() == goal_before)

    # Rebinding is explicit application work. The resolver must not discover or
    # silently choose an archive on its own. Keep all old evidence immutable.
    old_evidence_hashes = {path.name: digest(path) for path in evidence_records}
    old_pack_hash = digest(root / pack_ref)
    archived_contract = fixture_contract()
    binding = archived_contract["openspec"]
    binding["change_ref"] = archive_ref
    binding["context_refs"] = [ref.replace(CHANGE_REF + "/", archive_ref + "/", 1) for ref in binding["context_refs"]]
    for selector in binding["items"].values():
        selector["ref"] = selector["ref"].replace(CHANGE_REF + "/", archive_ref + "/", 1)
    write_story(root, archived_contract)
    rebound_ready = tool("archive-rebound-requirements", "check_requirements.py")
    run.check("explicit archive binding resolves the existing requirement contract", "STORY-001 READY" in rebound_ready)
    archive_request = "intake/openspec-archive-context-request.json"
    tool("archive-rebound-request", "openspec_bridge.py", "context", "--story", STORY_REF,
         "--spec", REQUEST_REF, "--output", archive_request)
    archive_pack = "generated/openspec-archive-context-pack.json"
    tool("archive-rebound-context-build", "project_context.py", "build", "--spec", archive_request, "--output", archive_pack)
    archive_current = json.loads(tool("archive-rebound-context-check", "project_context.py", "check", "--pack", archive_pack))
    rebound_verify = tool("archive-rebound-tests", "evidence.py", "run", "--task", "TASK-001", "--phase", "verify",
                         "--tests", fixture["test_ref"], "--covers", *COVERS,
                         "--inputs", *fixture["inputs"], "--", *fixture["test_command"])
    rebound_evidence = tool("archive-rebound-evidence", "evidence.py", "verify")
    new_evidence_records = sorted((root / "raw/evidence/TASK-001").glob("*.json"))
    archive_latest = json.loads(new_evidence_records[-1].read_text())
    archive_spec = SPEC_REF.replace(CHANGE_REF + "/", archive_ref + "/", 1)
    run.check("explicit archive rebind plus fresh verification restores CURRENT",
              archive_current["current"] is True and "VERIFY recorded" in rebound_verify
              and "TASK-001 CURRENT" in rebound_evidence
              and archive_spec in {item["path"] for item in archive_latest["inputs"]})
    run.check("archive recovery preserves prior evidence and never accepts the Goal",
              len(new_evidence_records) == len(evidence_records) + 1
              and all(digest(root / "raw/evidence/TASK-001" / name) == sha for name, sha in old_evidence_hashes.items())
              and digest(root / pack_ref) == old_pack_hash and (root / GOAL_REF).read_bytes() == goal_before
              and (root / TASK_REF).read_bytes() == task_before)
    if run.output:
        shutil.copytree(root / "raw/evidence", run.output / "ans-evidence")
        shutil.copyfile(root / pack_ref, run.output / "context-pack.json")
        shutil.copyfile(root / archive_pack, run.output / "archived-context-pack.json")
        shutil.copyfile(root / STORY_REF, run.output / "story-contract.md")
    return {"upstream_version": version, "fixture": "existing-report-subscription",
            "actual_service_tests": 7, "source_hashes_at_verification": latest["inputs"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--openspec", "--cli", dest="openspec", default=str(DEFAULT_CLI), help="installed upstream executable; no automatic download")
    parser.add_argument("--output", type=Path, help="new directory to retain raw command/evidence records")
    args = parser.parse_args(argv)
    candidate = Path(args.openspec).expanduser()
    cli = candidate.resolve() if candidate.is_file() else Path(shutil.which(args.openspec) or candidate).resolve()
    if not cli.is_file() or not os.access(cli, os.X_OK):
        print(f"NOT_RUN: installed OpenSpec {VERSION} CLI not found at {cli}", file=sys.stderr)
        return 2
    output = args.output.resolve() if args.output else None
    if output:
        output.mkdir(parents=True, exist_ok=False)
    run = Run(output)
    source_before = source_provenance()
    summary = {"kind": "actual-upstream-cli-isolated-integration", "status": "FAIL",
               "authenticated_host": "NOT_RUN", "native_spawn_agent": "NOT_RUN",
               "deployment": "NOT_RUN", "business_acceptance": "NOT_RUN", "measured_benefit": "NOT_RUN"}
    code = 1
    try:
        require(all(source_before["sha256"].values()), "Required ANS source files are missing or unreadable")
        with tempfile.TemporaryDirectory(prefix="ans-openspec-cli-") as temporary:
            summary.update(exercise(run, cli, Path(temporary).resolve()))
        summary["status"] = "PASS"
        code = 0
    except (OSError, ValueError, RuntimeError, KeyError, IndexError, subprocess.SubprocessError) as exc:
        summary["failure"] = str(exc)
        print("FAIL " + str(exc), file=sys.stderr)
    source_after = source_provenance()
    changed = [ref for ref in SOURCE_PATHS if source_before["sha256"][ref] != source_after["sha256"][ref]]
    dirty_states = (source_before["git_dirty"], source_after["git_dirty"])
    dirty = True if True in dirty_states else False if dirty_states == (False, False) else None
    summary["ans_source"] = {
        "git_commit": source_before["git_commit"],
        "git_commit_at_end": source_after["git_commit"],
        "git_dirty": dirty,
        "git_dirty_at_start": source_before["git_dirty"],
        "git_dirty_at_end": source_after["git_dirty"],
        "sha256": source_before["sha256"],
        "changed_during_run": changed,
        "changed_sha256_at_end": {ref: source_after["sha256"][ref] for ref in changed},
    }
    if changed:
        summary["status"] = "FAIL"
        summary.setdefault("failure", "ANS source files changed during the compatibility run")
        code = 1
        print("FAIL ANS source files changed during the compatibility run: " + ", ".join(changed), file=sys.stderr)
    summary["checks"] = run.checks
    summary["command_count"] = len(run.commands)
    if output:
        (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())

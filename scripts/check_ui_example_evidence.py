#!/usr/bin/env python3
"""Bind real before/after reports and exercise the normal work-order gate in an isolated project."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "examples/codex-list-contract"
GOAL = "raw/goals/GOAL-FORM.md"
STORY = "wiki/workitems/STORY-FORM.md"
TASK = "wiki/workitems/TASK-FORM.md"
PACK = "intake/page-pack.json"
FACTS = "example/page-facts.json"
CARD = "generated/page-card.json"
BEFORE = "generated/before-result.json"
EVIDENCE = "generated/before-snapshot.json"
COMMON_SOURCES = ["index.html", "list-theme.css", "package-lock.json"]
COMMON_TESTS = ["tests/before.spec.cjs", "fixture.cjs", "playwright.config.cjs", "contract-reporter.cjs"]


def register(root, after=False):
    sources = ["example/" + name for name in COMMON_SOURCES + (["retrofit.js", "retrofit.css"] if after else [])]
    tests = ["example/" + name for name in COMMON_TESTS +
             (["tests/list.spec.cjs", "tests/retrofit.spec.cjs"] if after else [])]
    pages = [{"id": page_id, "route": "file:///example/index.html?list=" + view,
              "layout": "example/index.html", "sources": sources, "tests": tests,
              "fieldMapping": {"createdBy": "fixture.author", "updatedAt": "fixture.updated"}}
             for page_id, view in [("demo-list", "reports"), ("archive-list", "archive")]]
    if after:
        pages[0]["acceptanceChecks"] = ["pointer-hit", "keyboard-focus", "dismiss-restore",
                                        "error-retains-input", "success-refresh"]
        pages[1]["acceptanceChecks"] = ["reference-intact"]
    write(root, "schema/ui/pages.json", {"pages": pages})
    return sources, tests


def write(root, name, value):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run_case(root, evidence_dir):
    subprocess.run(["bash", str(REPO / "initdir.sh")], cwd=root, check=True, stdout=subprocess.DEVNULL)
    shutil.copytree(EXAMPLE, root / "example", ignore=shutil.ignore_patterns("node_modules", "test-results", "playwright-report"))
    for name in ("before-result.json", "after-result.json"):
        shutil.copyfile(EXAMPLE / "test-results" / name, root / "generated" / name)
    sources, tests = register(root)
    for ref, body in [(GOAL, "Fixture Goal: extend the existing reports page.\n"),
                      (STORY, "Fixture Story: add a report, preserve list interactions.\n"),
                      (TASK, "---\nexisting_page_id: demo-list\n---\nIsolated fixture work order.\n")]:
        path = root / ref
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
    write(root, "intake/page-pack-request.json", {
        "schema": "project-context-request/v1", "goal_ref": GOAL, "task_ref": TASK,
        "sources": {"requirements": [FACTS, "example/fixture-reference.md"], "database": [],
                    "architecture": ["schema/ui/pages.json"], "implementation": sources, "interfaces": [], "tests": tests}})
    def tool(name, *argv, expected=0):
        result = subprocess.run([sys.executable, "-B", ".ai/tools/" + name + ".py", *argv],
                                cwd=root, capture_output=True, text=True)
        if result.returncode != expected:
            raise RuntimeError(f"{name} {argv} returned {result.returncode}: {result.stderr} {result.stdout}")
        return result.stdout

    tool("project_context", "build", "--spec", "intake/page-pack-request.json", "--output", PACK)
    before_args = ("--report", BEFORE, "--evidence", EVIDENCE)
    for mode in ("snapshot", "verify"):
        tool("check_ui_contracts", mode, *before_args)
    preflight = ("preflight", "--page", "demo-list", "--task", TASK, "--pack", PACK, "--facts", FACTS, *before_args)
    card = json.loads(tool("check_ui_contracts", *preflight))
    assert card["status"] == "PASS" and card["referencePage"]["id"] == "archive-list"
    write(root, CARD, card)

    # Keep a partial card from the same real report to show exactly which item must be resolved.
    missing_facts = "intake/unresolved-facts.json"
    gap = json.loads((root / FACTS).read_text())
    del gap["facts"]["portal"]
    write(root, missing_facts, gap)
    spec = json.loads((root / "intake/page-pack-request.json").read_text())
    spec["sources"]["requirements"][0] = missing_facts
    write(root, "intake/unresolved-request.json", spec)
    tool("project_context", "build", "--spec", "intake/unresolved-request.json", "--output", "intake/unresolved-pack.json")
    blocked = json.loads(tool("check_ui_contracts", "preflight", "--page", "demo-list", "--task", TASK,
                              "--pack", "intake/unresolved-pack.json", "--facts", missing_facts, *before_args, expected=1))
    assert blocked["status"] == "BLOCKED" and [gap["field"] for gap in blocked["missing"]] == ["portal"]

    # Prepare test-only authorization for planning. The example never dispatches a model.
    auth = "intake/fixture-authorization.json"
    (root / "intake/fixture-consent.md").write_text("Synthetic permission for fixture planning only.\n")
    write(root, auth, {"schema":"collaboration-authorization/v1", "actor":"fixture_owner",
          "at":"2026-12-03T00:00:00+00:00", "confirmation_ref":"intake/fixture-consent.md", "task_refs":[TASK],
          "allow_delegation": True, "write_paths":["outputs"], "validation_commands":[["npm","test"]],
          "max_attempts":2, "max_parallel":1, "sample_kind":"fixture"})
    request = {"schema":"activation-request/v1", "run_id":"FORM-FIXTURE", "goal_ref":GOAL, "story_ref":STORY,
          "task_ref":TASK, "authorization_ref":auth, "sample_kind":"fixture", "context_pack_ref":PACK,
          "signals":["ui_flow"], "signal_evidence":{"ui_flow":["example/index.html"]}, "scopes":{}}
    request_ref = "intake/fixture-request.json"
    activate = ("--request", request_ref)
    write(root, request_ref, request)
    tool("v15_activation", *activate, expected=2)  # A marked Task cannot omit the card.
    request["existing_page"] = {"page_id":"demo-list", "facts_ref":FACTS, "report_ref":BEFORE,
                                "evidence_ref":EVIDENCE, "card_ref":CARD}
    write(root, request_ref, request)
    write(root, CARD, {**card, "route": "/other"})
    tool("v15_activation", *activate, expected=2)
    write(root, CARD, card)
    result = json.loads(tool("v15_controller", "plan", *activate, "--context-out", "intake/work-order.json"))
    assert result["execution"] == "not_started"
    ctx = json.loads((root / "intake/work-order.json").read_text())
    assert CARD in ctx["inputs"] and BEFORE not in ctx["inputs"]
    assert any(step["role"] == "developer_agent" for step in result["activation"]["assignments"])

    # Alter only the recorded report after plan: the existing Engine must stop before dispatch.
    report = root / BEFORE
    original = report.read_bytes()
    report.write_bytes(original + b"\n")
    graph = json.loads(tool("v15_controller", "--run-id", "FORM-FIXTURE", "graph", expected=1))
    assert graph["new_plan_required"]
    report.write_bytes(original)
    register(root, after=True)
    tool("check_ui_contracts", "verify", *before_args, expected=1)
    after_args = ("--report", "generated/after-result.json", "--evidence", "generated/after-snapshot.json")
    after_report = root / "generated/after-result.json"
    original_after = after_report.read_bytes()
    altered = json.loads(original_after)
    assert altered["phase"] == "after-change"
    altered["pageBindings"]["demo-list"]["checks"].remove("pointer-hit")
    write(root, "generated/after-result.json", altered)
    tool("check_ui_contracts", "snapshot", *after_args, expected=1)
    after_report.write_bytes(original_after)
    for mode in ("snapshot", "verify"):
        tool("check_ui_contracts", mode, *after_args)
    if evidence_dir:
        evidence_dir.mkdir(parents=True, exist_ok=True)
        for ref in (CARD, BEFORE, EVIDENCE, "generated/after-result.json", "generated/after-snapshot.json",
                    "intake/work-order.json", PACK):
            shutil.copyfile(root / ref, evidence_dir / Path(ref).name)
        write(evidence_dir, "blocked-card.json", blocked)
        write(evidence_dir, "plan-result.json", result)
        write(evidence_dir, "report-drift.json", graph)
    print("PASS: actual two-route before/after reports, page card, marked Task gate, saved-card mismatch, "
          "developer plan, stale report and original Engine drift. Fixture only; host NOT_RUN.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, help="retain cards, real reports and Engine planning evidence")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        run_case(Path(tmp), args.evidence_dir)

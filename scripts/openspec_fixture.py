#!/usr/bin/env python3
"""Shared isolated fixture for the OpenSpec adapter and real CLI checks.

The example reuses report_subscription. Its approval record is synthetic test
data, not a user decision, a business acceptance, or live-host evidence.
"""
from pathlib import Path
import json
import shutil

from check_bootstrap import initialize, requirement_contract


REPO = Path(__file__).resolve().parents[1]
CHANGE = "bind-report-request"
GOAL_REF = "raw/goals/GOAL-001.md"
STORY_REF = "wiki/workitems/STORY-001.md"
TASK_REF = "wiki/workitems/TASK-001.md"
CHANGE_REF = f"openspec/changes/{CHANGE}"
SPEC_REF = f"{CHANGE_REF}/specs/report-requests/spec.md"
DESIGN_REF = f"{CHANGE_REF}/design.md"
REQUEST_REF = "intake/openspec-context-request.json"
TEST_REF = "examples/report_subscription/tests/test_service.py"
COVERS = ["STORY-001#TC-P-01", "STORY-001#TC-N-01"]


def fixture_contract():
    contract = requirement_contract(change_type="integration")
    for name in contract["views"]:
        if name != "acceptance":
            contract["views"][name] = {
                "applicable": False,
                "reason": "This fixture binds an existing service; it changes no UI, architecture or business implementation.",
            }
    contract["views"]["acceptance"] = {"applicable": True, "items": ["AC-01"]}
    contract["links"] = {
        "AC-01": {"goal": ["GOAL-001#GSC-01"], "rules": [],
                  "tests": ["TC-P-01", "TC-N-01"], "verification": "automated"},
    }
    requirement = {"ref": SPEC_REF, "requirement": "Submit a report request"}
    contract["openspec"] = {
        "schema": "openspec-binding/v1",
        "change": CHANGE,
        "context_refs": [f"{CHANGE_REF}/proposal.md", DESIGN_REF],
        "items": {
            "AC-01": dict(requirement),
            "TC-P-01": {**requirement, "scenario": "Valid submission"},
            "TC-N-01": {**requirement, "scenario": "Rejected submission"},
        },
    }
    return contract


def write_story(root, contract=None):
    """Write only references/traceability; requirement/scenario prose stays upstream."""
    contract = fixture_contract() if contract is None else contract
    text = (
        "---\nid: STORY-001\ntype: work_item\nwork_type: story\n"
        "title: Bind the existing report request behavior\nstatus: refining\n"
        "goal_success_criteria: [GOAL-001#GSC-01]\ndepends_on: []\n---\n\n"
        "# OpenSpec integration fixture\n\n"
        "The specification referenced below is the only behavioral prose. "
        "This Story owns ANS traceability, not a duplicate specification.\n\n"
        "```json requirement-contract\n"
        + json.dumps(contract, ensure_ascii=False, indent=2) + "\n```\n"
    )
    (Path(root) / STORY_REF).write_text(text)


def setup_project(root, bootstrap=True):
    """Create a disposable project; the caller must supply an isolated directory.

    CLI integration callers run the real init/new commands first. Deterministic
    adapter tests can use this helper alone; those are explicitly file fixtures.
    """
    root = Path(root).resolve()
    if root == REPO:
        raise ValueError("The compatibility fixture must not replace repository assets")
    root.mkdir(parents=True, exist_ok=True)
    if bootstrap:
        initialize(root)
    change_root = root / CHANGE_REF
    files = {
        f"{CHANGE_REF}/proposal.md": """# Bind existing report request behavior

## Why
ANS needs to consume an existing OpenSpec behavior contract without maintaining a second specification.

## What Changes
- Bind the current report request examples to ANS acceptance and evidence references.

## Capabilities
### New Capabilities
- `report-requests`: Document the existing valid and rejected report request behavior in this isolated fixture.
### Modified Capabilities
None.

## Impact
Only this disposable example is affected. The implementation comes from examples/report_subscription.
""",
        DESIGN_REF: """# Design

## Context
See proposal.md. The existing SQLite-backed report_subscription example is reused unchanged.

## Decisions
Keep requirement/scenario prose in the OpenSpec change and ANS traceability in its existing Story contract.
Reuse the existing Python tests, Context Pack, and evidence collector. No production service is contacted.
""",
        SPEC_REF: """# Report requests

## Purpose
Allow users to submit meaningful report requests while rejecting invalid descriptions before they become stored requests.

## ADDED Requirements

### Requirement: Submit a report request
The service SHALL accept a valid report request as submitted and reject descriptions outside the 10-500 character limit.

#### Scenario: Valid submission
- **WHEN** a valid user submits a meaningful report description
- **THEN** the service creates a request with status submitted, without approving it

#### Scenario: Rejected submission
- **WHEN** a user submits a description shorter than 10 or longer than 500 characters
- **THEN** the service raises a validation error
""",
        f"{CHANGE_REF}/tasks.md": """# Tasks

## 1. Bind the existing behavior
- [ ] 1.1 Bind the existing request scenarios and verify the report_subscription unit tests.
""",
    }
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    config = root / "openspec/config.yaml"
    if not config.exists():
        config.write_text("schema: spec-driven\n")
    metadata = change_root / ".openspec.yaml"
    if not metadata.exists():
        metadata.write_text("schema: spec-driven\ncreated: 2026-12-09\n")
    for directory in ("raw/goals", "wiki/workitems", "intake"):
        (root / directory).mkdir(parents=True, exist_ok=True)
    goal = (root / "schema/templates/goal.md").read_text()
    goal = goal.replace("id: GOAL-XXX", "id: GOAL-001").replace("status: draft", "status: approved", 1)
    goal = goal.replace("approval:\n  by:\n  at:\n  ref:",
                        "approval:\n  by: fixture-owner\n  at: 2026-12-09\n"
                        "  ref: fixture-only-synthetic-approval-not-a-user-record")
    goal += "\nThis entire Goal is synthetic fixture data. No actual human approval or acceptance is claimed.\n"
    (root / GOAL_REF).write_text(goal)
    write_story(root)
    (root / TASK_REF).write_text(
        "---\nid: TASK-001\nparent_story: STORY-001\nstatus: in_progress\n---\n\n"
        "# Verify the existing report request example\n\n"
        "This is isolated test work, not a live-host dispatch.\n"
    )
    shutil.copytree(REPO / "examples/report_subscription", root / "examples/report_subscription",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"), dirs_exist_ok=True)
    request = {
        "schema": "project-context-request/v1", "goal_ref": GOAL_REF, "task_ref": TASK_REF,
        "sources": {
            "architecture": [], "database": [], "interfaces": [],
            "implementation": ["examples/report_subscription/service.py"],
            "tests": [TEST_REF], "requirements": [],
        },
    }
    (root / REQUEST_REF).write_text(json.dumps(request, indent=2) + "\n")
    return {
        "change": CHANGE, "change_ref": CHANGE_REF, "goal_ref": GOAL_REF,
        "story_ref": STORY_REF, "task_ref": TASK_REF, "spec_ref": SPEC_REF,
        "request_ref": REQUEST_REF, "test_ref": TEST_REF, "covers": COVERS,
        "inputs": ["examples/report_subscription/service.py"],
        "test_command": ["python3", "-m", "unittest", "examples.report_subscription.tests.test_service"],
    }

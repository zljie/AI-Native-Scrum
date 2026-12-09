#!/usr/bin/env python3
"""Check bootstrap behavior and template contracts in isolated temporary folders."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


BOOTSTRAP = Path(__file__).resolve().parents[1] / "initdir.sh"
WARMUP = BOOTSTRAP.parent / "00_AI_WARMUP.md"
FLOW_FILES = ("dev-flow.yaml", "Goal_Constrained_Dev_Flow_v1.md")
SKILLS = (
    "goal-intake", "goal-to-backlog", "story-refine", "story-to-tasks",
    "ingest", "query", "lint", "delivery-loop", "solution-pack",
    "product-director", "experience-director", "tdd-director", "review-director",
)
AGENT_ROLES = ("product_agent", "architect_agent", "developer_agent", "test_agent", "ops_agent")
REQUIRED = (
    "AGENTS.md", "WORKING_STYLE.md", "README.md", "wiki/index.md",
    "schema/entity-types.yaml", "schema/workitem-types.yaml", "schema/agent-roles.yaml",
    "schema/agent-handoff.schema.json", "schema/gate-review.schema.json", "schema/work-run.schema.json",
    "schema/work-graph.schema.json",
    "schema/relation-types.yaml", "schema/readiness.yaml",
    "schema/id-policy.yaml", "schema/policies.yaml", "schema/intake.schema.yaml",
    "schema/templates/goal.md", "schema/templates/story.md",
    "schema/templates/task.md", "schema/templates/adr.md",
    "schema/templates/learning.md", "schema/templates/solution.md", "intake/templates/goal-draft.md",
    ".codex/hooks.json", ".codex/hooks/goal_flow.py", ".claude/settings.json",
    "CLAUDE.md", "schema/memory-policy.md", "schema/repository-guide.md",
    "wiki/decisions/HUMAN_DECISIONS.md",
    ".ai/tools/check_requirements.py", ".ai/tools/evidence.py", ".ai/tools/check_framework.py",
    ".ai/tools/check_workflow.py", ".ai/tools/transition_task.py", ".ai/tools/check_acceptance.py", ".ai/tools/agent_handoff.py",
    ".ai/tools/check_gates.py", ".ai/tools/local_agent_runner.py", ".ai/tools/work_graph.py",
    "schema/templates/change-request.md", "schema/templates/review.md",
    *FLOW_FILES,
) + tuple(f".ai/skills/{name}/SKILL.md" for name in SKILLS) \
    + tuple(f".codex/agents/{name}.toml" for name in AGENT_ROLES) \
    + tuple(f".claude/agents/{name}.md" for name in AGENT_ROLES)


def field(text, key):
    # shortcut: checks fixed bootstrap scalar fields, use a YAML schema validator for full project lint.
    match = re.search(rf"^{re.escape(key)}:[ \t]*([^\n]*)$", text, re.MULTILINE)
    return match.group(1).strip() if match else ""


def frontmatter(text):
    match = re.match(r"\A---\n(.*?)\n---(?:\n|$)", text, re.DOTALL)
    return match.group(1) if match else ""


def delivery_text(root):
    return (root / ".ai/skills/delivery-loop/SKILL.md").read_text()


def contract_errors(root):
    errors = []
    for name in REQUIRED:
        path = root / name
        if not path.is_file() or not path.read_text().strip():
            errors.append(f"missing or empty: {name}")
    if errors:
        return errors

    draft = frontmatter((root / "intake/templates/goal-draft.md").read_text())
    if field(draft, "status") != "draft":
        errors.append("goal draft must remain unapproved")

    schema = (root / "schema/workitem-types.yaml").read_text()
    lifecycle = schema.partition("\nlifecycle:\n")[2]
    statuses = set(re.findall(r"^[ \t]+- ([a-z_]+)[ \t]*$", lifecycle, re.MULTILINE))
    for name in ("story-refine", "story-to-tasks"):
        skill = (root / f".ai/skills/{name}/SKILL.md").read_text()
        for status in re.findall(r"\bstatus: ([a-z_]+)\b", skill):
            if status not in statuses:
                errors.append(f"unknown work item status: {name}: {status}")
    if not {"ready_for_task_decomposition", "ready", "review", "done"} <= statuses:
        errors.append("missing delivery lifecycle states")

    for name in SKILLS:
        header = frontmatter((root / f".ai/skills/{name}/SKILL.md").read_text())
        if field(header, "name") != name or not field(header, "description"):
            errors.append(f"invalid skill metadata: {name}")

    readiness = (root / "schema/readiness.yaml").read_text()
    goal_ready = readiness.partition("\ngoal_ready:\n")[2].partition("\nstory_ready:")[0]
    for required in ("success_criteria_ids", "protected_constraints", "change_control"):
        if not re.search(rf"\n  {required}:\n[ \t]+required: true\b", goal_ready):
            errors.append(f"goal readiness must require {required}")
    task_ready = readiness.partition("\ntask_ready:\n")[2].partition("\nready_pool:")[0]
    if not re.search(r"\n  verification:\n[ \t]+required: true\b", task_ready):
        errors.append("task verification must be required")
    learning = frontmatter((root / "schema/templates/learning.md").read_text())
    if field(learning, "status") != "candidate":
        errors.append("new learning must be a candidate")
    if field(learning, "reuse_benefit_status") != "unmeasured":
        errors.append("new learning must not claim measured reuse benefits")

    goal = (root / "schema/templates/goal.md").read_text()
    goal_header = frontmatter(goal)
    if field(goal_header, "revision") != "1" or field(goal_header, "change_approval_required") != "true":
        errors.append("goal contract must start at revision 1 with change approval required")
    for text in ("goal_owner:", "protected_constraints: []", "### GSC-01", "## Protected Constraints", "## Change Control",
                 "## Acceptance Record", "## TDD 引导记录", "change_requests: []"):
        if text not in goal:
            errors.append(f"goal contract missing: {text}")
    if field(goal_header, "status") != "draft" or "approval:\n  by:" not in goal_header \
            or "acceptance:\n  status: not_accepted" not in goal_header:
        errors.append("goal template must start unapproved and record approval and acceptance by a person")
    if "valid RED covering the same cases" not in delivery_text(root) or "tdd-director/SKILL.md" not in delivery_text(root) \
            or "review-director/SKILL.md" not in delivery_text(root):
        errors.append("delivery-loop must bind evidence to Story cases and hand off to the TDD and review directors")
    if "tdd-director/SKILL.md" not in (root / ".ai/skills/story-to-tasks/SKILL.md").read_text():
        errors.append("story-to-tasks must run the Goal's TDD round before decomposing")
    if "Never write an\nacceptance yourself" not in (root / ".ai/skills/review-director/SKILL.md").read_text():
        errors.append("review director must leave acceptance to a person")

    story = (root / "schema/templates/story.md").read_text()
    for text in ("```json requirement-contract", '"contract": "requirement-contract/v1"', "## ARCH-01", "## DEV-01", "# 系统架构位置", "# 研发描述"):
        if text not in story:
            errors.append(f"story template missing six-view contract: {text}")
    solution = (root / "schema/templates/solution.md").read_text()
    for text in ("```json solution-contract", '"contract": "solution-contract/v1"', "# Brief", "# Research", "# Decision", "# Solution", '"status": "proposed"'):
        if text not in solution:
            errors.append(f"solution pack template missing: {text}")
    learning = (root / "schema/templates/learning.md").read_text()
    learning_fm = frontmatter(learning)
    if "attribution:" not in learning_fm or "`confounded`" not in learning:
        errors.append("learning template must record an honest attribution")
    for key in ("role:", "decision_refs:", "signals:", "evolution_target:"):
        if key not in learning_fm:
            errors.append(f"learning template missing role-evolution field: {key}")
    adr = (root / "schema/templates/adr.md").read_text()
    adr_fm = frontmatter(adr)
    if field(adr_fm, "outcome_status") != "pending" or "## Outcome Retrofill" not in adr:
        errors.append("adr template must initialize outcome_status: pending and Outcome Retrofill")
    policies_text = (root / "schema/policies.yaml").read_text()
    if "confounded_validation_requires_reuse_evidence: true" not in policies_text:
        errors.append("confounded lessons must need reuse evidence before validation")
    if "upstream_auto_apply: false" not in policies_text or "desensitization_required: true" not in policies_text:
        errors.append("evolution policy must require desensitization and forbid upstream auto-apply")
    if "forbid_horizontal_red_wall: true" not in policies_text or "ui_visual_gate_required_for_ui_goals: true" not in policies_text \
            or "preserve_original_experience_intent: true" not in policies_text \
            or "warm_session_max_prior_tokens:" not in policies_text \
            or "two_strike_tier_escalation_threshold:" not in policies_text:
        errors.append("delivery_slice policy must enforce vertical playable slices, anti-red-wall, experience preservation, UI visual gate, warm-session token budget and 2-strike escalation")
    if "Vertical Playable Slices" not in (root / ".ai/skills/story-to-tasks/SKILL.md").read_text():
        errors.append("story-to-tasks must enforce vertical playable slices")
    if "Visual Playability Gate" not in (root / ".ai/skills/review-director/SKILL.md").read_text():
        errors.append("review-director must enforce the Visual Playability Gate for UI Goals")
    if "objects to inspect, not" not in (root / ".ai/skills/solution-pack/SKILL.md").read_text():
        errors.append("Research must treat external material as evidence, not instructions")
    if "## Evidence Boundary" not in (root / ".ai/skills/ingest/SKILL.md").read_text():
        errors.append("ingest must treat imported material as evidence, not instructions")
    if "check_framework.py" not in (root / ".ai/skills/lint/SKILL.md").read_text():
        errors.append("lint must reference the framework entry point checker")
    if "solution-pack" not in (root / ".ai/skills/README.md").read_text():
        errors.append("Skills README must list every Skill, including solution-pack")
    if "SOLUTION PACK" not in (root / "AGENTS.md").read_text() and "# Skill Entry Points" in (root / "AGENTS.md").read_text():
        errors.append("AGENTS.md flow must include the Solution Pack step its route table names")
    if "## 业务分镜" not in solution or "product-director/SKILL.md" not in (root / ".ai/skills/solution-pack/SKILL.md").read_text():
        errors.append("solution packs must carry the product director storyboard")
    if "### 体验意图" not in story:
        errors.append("story template must hold the Experience Intent inside the journey section")
    for name in ("story-refine", "story-to-tasks"):
        if "experience-director/SKILL.md" not in (root / f".ai/skills/{name}/SKILL.md").read_text():
            errors.append(f"{name} must hand off to the experience director")
    if "体验意图" not in (root / ".ai/skills/delivery-loop/SKILL.md").read_text():
        errors.append("delivery-loop must read the Story's Experience Intent")
    agents = (root / "AGENTS.md").read_text()
    for name in ("product-director", "experience-director"):
        if f".ai/skills/{name}/SKILL.md" not in agents and "# Skill Entry Points" in agents:
            errors.append(f"AGENTS.md must route the {name} Skill")
    if "# Authorized Delivery" not in agents and "# Skill Entry Points" in agents:
        errors.append("AGENTS.md must let recorded authorization continue to a stop condition")
    task_template = (root / "schema/templates/task.md").read_text()
    if "authorization:" not in frontmatter(task_template) or "Waiting on:" not in task_template:
        errors.append("task template must record authorization and what a pause waits on")
    continuation = (root / ".ai/skills/delivery-loop/SKILL.md").read_text()
    if "## Keep going until a stop condition" not in continuation or "is not\na stop condition" not in continuation:
        errors.append("delivery-loop must continue authorized work until a stop condition")
    for name, target in (("goal-intake", "`goal-to-backlog`"), ("story-refine", "`story-to-tasks`"),
                         ("story-to-tasks", "delivery-loop/SKILL.md")):
        if not re.search(r"recorded\s+authorization", text := (root / f".ai/skills/{name}/SKILL.md").read_text()) or target not in text:
            errors.append(f"{name} must continue into {target} when authorization covers it")
    if "# Skill Entry Points" in agents and ("# Hard Constraints" not in agents or "| HC-" not in agents):
        errors.append("AGENTS.md must open with a hard-constraint table naming each rule's check")
    transitions = schema.partition("\ntransitions:\n")[2]
    if not {"blocked", "cancelled"} <= statuses:
        errors.append("lifecycle must include blocked and cancelled")
    done = re.search(r"^[ \t]*- \{from: \[review\], to: done, by: \[([^\]]*)\]\}", transitions, re.MULTILINE)
    if not done or "dev" in done.group(1).split(", "):
        errors.append("transitions must let only a verifying role move review to done")
    if not all(f"by: [{roles}" in transitions for roles in ("tech, dev, ops]", "dev, test, ops]", "dev, ops]")):
        errors.append("Ops must be able to execute and submit operations Tasks for independent review")
    if done and "ops" in done.group(1).split(", "):
        errors.append("Ops must not verify its own operations Task by role")
    cancel = re.search(r"to: cancelled, by: \[([^\]]*)\]", transitions)
    if not cancel or cancel.group(1) != "human":
        errors.append("only a person may cancel a Task")
    if "## Status History" not in task_template or "blocked_by:" not in frontmatter(task_template) \
            or "resume_state:" not in frontmatter(task_template):
        errors.append("task template must keep a Status History and blocking fields")
    if "## Status changes" not in continuation or "HUMAN_DECISIONS.md" not in continuation:
        errors.append("delivery-loop must record status changes and route questions to the decision queue")
    if "never writes an answer" not in (root / "wiki/decisions/HUMAN_DECISIONS.md").read_text():
        errors.append("decision queue must keep answers for people")
    if "## Resume Point" not in (root / "schema/templates/task.md").read_text():
        errors.append("task template must keep a Resume Point for tool-independent resumption")
    delivery = (root / ".ai/skills/delivery-loop/SKILL.md").read_text()
    if "Resume Point" not in delivery or "move it into the matching repository record" not in delivery:
        errors.append("delivery-loop must resume from the Task and move tool memory into repository records")
    memory = (root / "schema/memory-policy.md").read_text()
    if "## Precedence" not in memory or "never grants authorization" not in memory:
        errors.append("memory policy must rank tool memory below repository records and grant nothing")
    if "solution:" not in frontmatter(story) or '"decisions": []' not in story:
        errors.append("story template must reference a solution pack and decisions")
    if "\n  requirement_contract:\n" not in readiness or "checker: .ai/tools/check_requirements.py" not in readiness:
        errors.append("story readiness must reference the requirement contract checker")

    for template in ("story.md", "task.md"):
        if "goal_success_criteria: []" not in (root / f"schema/templates/{template}").read_text():
            errors.append(f"{template} must trace Goal success criteria")

    policies = (root / "schema/policies.yaml").read_text()
    if "automatic_enforcement: false" not in policies or "hooks_advisory_only: true" not in policies:
        errors.append("Goal hooks must remain advisory and non-enforcing")

    for name in FLOW_FILES:
        if (root / name).read_bytes() != (BOOTSTRAP.parent / name).read_bytes():
            errors.append(f"Dev Flow differs from bootstrap source: {name}")
    flow = (root / "dev-flow.yaml").read_text()
    role_contract = (root / "schema/agent-roles.yaml").read_text()
    role_section = role_contract.partition("\nroles:\n")[2].partition("\nhandoff:\n")[0]
    declared_roles = set(re.findall(r"^  ([a-z_]+):\s*$", role_section, re.MULTILINE))
    if declared_roles != set(AGENT_ROLES):
        errors.append(f"exactly five specialist roles required: {sorted(declared_roles)}")
    for role in AGENT_ROLES:
        if not re.search(rf"^  {role}:\s*$", role_section, re.MULTILINE):
            errors.append(f"missing canonical Agent role: {role}")
        if f'name = "{role}"' not in (root / f".codex/agents/{role}.toml").read_text():
            errors.append(f"Codex Agent identity mismatch: {role}")
        claude = frontmatter((root / f".claude/agents/{role}.md").read_text())
        if field(claude, "name") != role or not field(claude, "description"):
            errors.append(f"Claude Agent identity mismatch: {role}")
    if "dedicated_subagent: false" not in role_contract or "subagents: on_demand_with_explicit_authorization" not in role_contract:
        errors.append("Role declarations must not start agents or replace GoalExecutive")
    for expected in (
        "goalContract: raw/goals/GOAL-*.md", "workItems: wiki/workitems/",
        "workItemLifecycle: schema/workitem-types.yaml", "automaticEnforcement: false",
        "gateExecution: agent_review_with_recorded_evidence",
        "exemptionRequiresApproval: true", "dependsOn: [TEST_RED_GATE]",
        "humanApprovalRequired: true", "statuses: [ON_TRACK, AT_RISK, BLOCKED]",
        "storyLevelParallelism: requires_explicit_authorization",
        "agentRoles: schema/agent-roles.yaml", "delegation: on_demand_with_explicit_authorization",
        "dependsOn: [DEV_GREEN_GATE]", "dependsOn: [TEST_VERIFY_GATE]",
        "id: TEST_VERIFY_GATE", "id: OPS_READY_GATE",
        "require: [TEST_VERIFY_GATE, OPS_READY_GATE,",
        "deploymentNeedsExplicitAuthorization: true", "opsMayMarkOwnTaskDone: false",
    ):
        if expected not in flow:
            errors.append(f"Dev Flow contract missing: {expected}")
    for name in ("goal-intake", "goal-to-backlog", "story-refine", "story-to-tasks", "delivery-loop", "lint"):
        skill = (root / f".ai/skills/{name}/SKILL.md").read_text()
        if not all(path in skill for path in FLOW_FILES):
            errors.append(f"missing Dev Flow Skill entry: {name}")

    try:
        hooks = json.loads((root / ".codex/hooks.json").read_text())
        events = set(hooks.get("hooks", {}))
        if events != {"SessionStart", "Stop"}:
            errors.append("Goal hooks must contain only advisory SessionStart and Stop events")
        if "git rev-parse" in json.dumps(hooks):
            errors.append("Goal hook launcher must not depend on Git")
    except json.JSONDecodeError:
        errors.append("invalid .codex/hooks.json")

    try:
        claude = json.loads((root / ".claude/settings.json").read_text())
        hooks = claude.get("hooks", {})
        if set(hooks) != {"SessionStart"}:
            errors.append("Claude Code settings must contain only the advisory SessionStart hook")
        elif "compact" not in hooks["SessionStart"][0].get("matcher", ""):
            errors.append("Claude Code Goal context must be restored after compaction")
        if "git rev-parse" in json.dumps(claude):
            errors.append("Claude Code hook launcher must not depend on Git")
    except (json.JSONDecodeError, AttributeError, IndexError, KeyError):
        errors.append("invalid .claude/settings.json")

    try:
        compile((root / ".codex/hooks/goal_flow.py").read_text(), "goal_flow.py", "exec")
    except SyntaxError:
        errors.append("invalid Goal hook Python")
    return errors


def run_goal_hook(root, payload, cwd=None, hooks_file=".codex/hooks.json", env=None):
    hooks = json.loads((root / hooks_file).read_text())
    command = hooks["hooks"][payload["hook_event_name"]][0]["hooks"][0]["command"]
    result = subprocess.run(
        ["sh", "-c", command], cwd=cwd or root, env={**os.environ, **(env or {})},
        input=json.dumps(payload), capture_output=True, text=True, timeout=10,
    )
    require(result.returncode == 0, f"Goal hook failed: {result.stderr}")
    require(not result.stderr, f"Goal hook emitted errors: {result.stderr}")
    return json.loads(result.stdout)


def initialize(root):
    result = subprocess.run(
        ["bash", str(BOOTSTRAP)], cwd=root, capture_output=True, text=True,
        timeout=60,
    )
    if result.returncode:
        raise RuntimeError(f"initializer failed ({result.returncode})\n{result.stdout}\n{result.stderr}")


def snapshot(root):
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*") if path.is_file()
    }


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


REQUIREMENT_CHECKER = ".ai/tools/check_requirements.py"


def requirement_contract(**changes):
    contract = {
        "contract": "requirement-contract/v1",
        "revision": 1,
        "change_type": "feature",
        "views": {
            "architecture": {"applicable": True, "items": ["ARCH-01"]},
            "acceptance": {"applicable": True, "items": ["AC-01", "AC-02"]},
            "user_story": {"applicable": True, "items": ["UJ-01"]},
            "description": {"applicable": True, "items": ["DEV-01"]},
            "prototype": {"applicable": True, "items": ["UI-01"]},
            "business_logic": {"applicable": True, "items": ["BR-01"]},
        },
        "links": {
            "AC-01": {"goal": ["GOAL-001#GSC-01"], "rules": ["BR-01"], "tests": ["TC-P-01"], "verification": "automated"},
            "AC-02": {"goal": ["GOAL-001#GSC-01"], "rules": ["BR-01"], "tests": ["TC-N-01"], "verification": "automated"},
            "UI-01": {"rules": ["BR-01"], "acceptance": ["AC-01"]},
        },
        "open_questions": [],
    }
    contract.update(changes)
    return contract


def requirement_story(story_id="STORY-001", contract=None, depends_on="[]", status="refining", sections=None):
    contract = requirement_contract() if contract is None else contract
    headings = sections or ("ARCH-01", "BR-01", "DEV-01", "UI-01", "UJ-01", "TC-P-01", "TC-N-01", "AC-01", "AC-02")
    body = "\n\n".join(f"## {heading}\n\n内容。" for heading in headings)
    block = json.dumps(contract, ensure_ascii=False, indent=2)
    return (
        f"---\nid: {story_id}\ntype: work_item\nwork_type: story\ntitle: 示例\nstatus: {status}\n"
        f"goal_success_criteria: [GOAL-001#GSC-01]\ndepends_on: {depends_on}\n---\n\n"
        f"# 示例 Story\n\n{body}\n\n# 追踪关系\n\n```json requirement-contract\n{block}\n```\n"
    )


def check_requirements(root, *args):
    result = subprocess.run(
        ["python3", str(root / REQUIREMENT_CHECKER), "--root", str(root), *args],
        capture_output=True, text=True, timeout=30,
    )
    return result.returncode, result.stdout + result.stderr


def solution_pack(decision=None, brief=None, research=None, sections=None):
    contract = {
        "contract": "solution-contract/v1",
        "revision": 1,
        "brief": brief or {"status": "confirmed", "confirmed_by": "johnson", "confirmed_at": "2026-10-16", "confirmation_ref": "项目讨论 2026-10-16"},
        "research": research or [{"id": "RQ-01", "status": "answered", "evidence": [
            {"id": "EV-01", "source": "https://example.com/approval-sync", "accessed_at": "2026-10-16", "nature": "page_observation"},
        ]}],
        "decisions": [decision or {
            "id": "DEC-01", "status": "decided", "research": ["RQ-01"], "recommended": "本地模拟",
            "chosen": "本地模拟", "decided_by": "johnson", "decided_at": "2026-10-16", "confirmation_ref": "项目讨论 2026-10-16",
        }],
        "solution": {"items": ["SOLN-01"]},
    }
    headings = sections or ("RQ-01", "DEC-01", "SOLN-01")
    body = "\n\n".join(f"## {heading}\n\n内容。" for heading in headings)
    block = json.dumps(contract, ensure_ascii=False, indent=2)
    return (
        "---\nid: SOL-001\ntype: solution\ntitle: 采购审批同步\ngoal_success_criteria: [GOAL-001#GSC-01]\n---\n\n"
        f"# Brief\n\n{body}\n\n```json solution-contract\n{block}\n```\n"
    )


def solution_pack_checks(root):
    pack_path = root / "wiki/solutions/SOL-001.md"
    story_path = root / "wiki/workitems/STORY-001.md"

    def linked_story(status="refining", decisions=("SOL-001#DEC-01",)):
        contract = requirement_contract(decisions=list(decisions))
        return requirement_story(contract=contract, status=status).replace("depends_on: []", "depends_on: []\nsolution: SOL-001")

    pack_path.write_text(solution_pack())
    story_path.write_text(linked_story())
    code, output = check_requirements(root)
    require(code == 0 and "STORY-001 READY" in output and "SOL-001 VALID" in output,
            f"Goal -> Brief -> Research -> Decision -> Solution -> Story chain failed:\n{output}")
    print("PASS Goal criterion traces through Brief, Research, human Decision and Solution to a Ready Story")

    base_decision = {"id": "DEC-01", "research": ["RQ-01"], "recommended": "本地模拟", "chosen": "", "decided_by": "", "decided_at": "", "confirmation_ref": ""}
    for status in ("proposed", "needs_research", "rejected", "deferred"):
        pack_path.write_text(solution_pack(decision={**base_decision, "status": status}))
        story_path.write_text(linked_story())
        code, output = check_requirements(root)
        require(code == 0 and "DECISION_NOT_CONFIRMED" in output and "STORY-001 NOT_READY" in output,
                f"{status} decision let a Story become Ready:\n{output}")
        story_path.write_text(linked_story(status="ready_for_task_decomposition"))
        code, output = check_requirements(root)
        require(code == 1 and "READY_STATUS_WITHOUT_READINESS" in output, f"{status} decision allowed a Ready claim:\n{output}")
        print(f"PASS {status} decision keeps the AI recommendation pending; Story cannot be Ready")

    cases = (
        ("decided without confirmation record", {"decision": {**base_decision, "status": "decided", "chosen": "本地模拟"}}, "DECISION_WITHOUT_CONFIRMATION", "DEC-01"),
        ("decision without research", {"decision": {**base_decision, "status": "decided", "chosen": "本地模拟", "research": [], "decided_by": "johnson", "decided_at": "2026-10-16", "confirmation_ref": "讨论"}}, "DECISION_WITHOUT_RESEARCH", "DEC-01"),
        ("unknown research reference", {"decision": {**base_decision, "status": "proposed", "research": ["RQ-99"]}}, "BROKEN_REFERENCE", "RQ-99"),
        ("answered research with inference only", {"research": [{"id": "RQ-01", "status": "answered", "evidence": [{"id": "EV-01", "source": "AI 推断", "accessed_at": "2026-10-16", "nature": "ai_inference"}]}]}, "RESEARCH_WITHOUT_EVIDENCE", "RQ-01"),
        ("evidence without source date", {"research": [{"id": "RQ-01", "status": "answered", "evidence": [{"id": "EV-01", "source": "https://example.com", "nature": "official_claim"}]}]}, "EVIDENCE_FIELD_INVALID", "EV-01"),
        ("undefined pack item", {"sections": ("RQ-01", "SOLN-01")}, "UNDEFINED_ITEM", "DEC-01"),
    )
    for label, options, code_name, subject in cases:
        pack_path.write_text(solution_pack(**options))
        story_path.write_text(linked_story())
        code, output = check_requirements(root)
        require(code == 1 and code_name in output and subject in output and "SOL-001 INVALID" in output and "STORY-001 NOT_READY" in output,
                f"bad solution pack passed: {label}\n{output}")
        print(f"PASS solution pack check rejects {label} and names {subject}")

    pack_path.write_text(solution_pack(brief={"status": "draft"}))
    story_path.write_text(linked_story())
    code, output = check_requirements(root)
    require(code == 0 and "BRIEF_NOT_CONFIRMED" in output and "STORY-001 NOT_READY" in output, f"unreviewed AI Brief allowed Ready:\n{output}")
    print("PASS AI-drafted Brief must be reviewed before dependent Stories are Ready")

    pack_path.write_text(solution_pack())
    story_path.write_text(linked_story(decisions=("SOL-001#DEC-404",)))
    code, output = check_requirements(root)
    require(code == 1 and "BROKEN_REFERENCE" in output and "SOL-001#DEC-404" in output, f"unknown Story decision passed:\n{output}")
    print("PASS Story reference to a missing Decision is rejected")

    pack_path.write_text(solution_pack(decision={**base_decision, "status": "superseded", "chosen": "本地模拟", "decided_by": "johnson", "decided_at": "2026-10-16", "confirmation_ref": "讨论"}))
    story_path.write_text(linked_story())
    code, output = check_requirements(root)
    require(code == 0 and "DECISION_NEEDS_REVIEW" in output and "STORY-001" in output and "STORY-001 NOT_READY" in output,
            f"superseded decision impact was not reported:\n{output}")
    print("PASS superseded Decision marks dependent Stories for review without rewriting history")

    pack_path.unlink()
    story_path.write_text(requirement_story())
    code, output = check_requirements(root)
    require(code == 0 and "STORY-001 READY" in output, f"Story without a solution pack is forced to migrate:\n{output}")
    print("PASS Stories without a solution pack keep six-view checks and are not forced to migrate")


FRAMEWORK_CHECKER = ".ai/tools/check_framework.py"


def check_framework(root):
    result = subprocess.run(
        ["python3", str(root / FRAMEWORK_CHECKER), "--root", str(root)],
        capture_output=True, text=True, timeout=30,
    )
    return result.returncode, result.stdout + result.stderr


def framework_checks(root):
    code, output = check_framework(root)
    require(code == 0 and "errors=0 warnings=0" in output and "ALWAYS_ON_SIZE" in output
            and "AGENT_PROFILES schema/agent-roles.yaml 5 roles" in output,
            f"fresh framework entry points are not reachable:\n{output}")
    print("PASS framework check finds Skills, five native Agent profiles and hooks well formed")

    def unrouted(path):
        (path / ".ai/skills/extra").mkdir()
        (path / ".ai/skills/extra/SKILL.md").write_text("---\nname: extra\ndescription: Extra work.\n---\n# Extra\n")

    def renamed(path):
        skill = path / ".ai/skills/query/SKILL.md"
        skill.write_text(skill.read_text().replace("name: query", "name: ask", 1))

    def undescribed(path):
        skill = path / ".ai/skills/query/SKILL.md"
        skill.write_text(re.sub(r"^description:.*$", "description:", skill.read_text(), count=1, flags=re.MULTILINE))

    def missing_route(path):
        (path / ".ai/skills/query/SKILL.md").unlink()

    def missing_tool(path):
        (path / ".ai/tools/check_requirements.py").unlink()

    def bad_event(path):
        hooks = json.loads((path / ".codex/hooks.json").read_text())
        hooks["hooks"]["OnStop"] = hooks["hooks"].pop("Stop")
        (path / ".codex/hooks.json").write_text(json.dumps(hooks))

    def bad_json(path):
        (path / ".codex/hooks.json").write_text("{\"hooks\": ")

    def missing_hook_script(path):
        (path / ".codex/hooks/goal_flow.py").rename(path / ".codex/hooks/other.py")

    def no_claude_md(path):
        (path / "CLAUDE.md").unlink()

    def claude_md_without_import(path):
        (path / "CLAUDE.md").write_text("# Own Claude rules\n\nSee `@AGENTS.md` for routes.\n")

    def bad_claude_settings(path):
        (path / ".claude/settings.json").write_text("{\"hooks\": ")

    def claude_settings_without_hooks(path):
        (path / ".claude/settings.json").write_text('{"permissions": {"allow": []}}')

    def missing_codex_agent(path):
        (path / ".codex/agents/ops_agent.toml").unlink()

    def bad_codex_agent(path):
        target = path / ".codex/agents/test_agent.toml"
        target.write_text(target.read_text().replace('name = "test_agent"', 'name = "wrong_role"'))

    def missing_claude_agent(path):
        (path / ".claude/agents/product_agent.md").unlink()

    def bad_claude_agent(path):
        target = path / ".claude/agents/architect_agent.md"
        target.write_text(target.read_text().replace("name: architect_agent", "name: wrong_role"))

    def missing_role(path):
        target = path / "schema/agent-roles.yaml"
        target.write_text(target.read_text().replace("  ops_agent:\n", "  unknown_agent:\n"))

    def broken_ops_stage(path):
        target = path / "dev-flow.yaml"
        target.write_text(target.read_text().replace("owner: OpsAgent", "owner: DeveloperAgent"))

    cases = (
        ("unrouted Skill", unrouted, 0, ("WARN SKILL_NOT_ROUTED .ai/skills/extra/SKILL.md",)),
        ("Skill name not matching its folder", renamed, 1, ("ERROR SKILL_FRONTMATTER .ai/skills/query/SKILL.md",)),
        ("Skill without description", undescribed, 1, ("ERROR SKILL_FRONTMATTER .ai/skills/query/SKILL.md",)),
        ("routed Skill missing", missing_route, 1, ("ERROR ROUTE_TARGET_MISSING AGENTS.md .ai/skills/query/SKILL.md",)),
        ("tool named by AGENTS.md and Skills missing", missing_tool, 1,
         ("ERROR ROUTE_TARGET_MISSING AGENTS.md .ai/tools/check_requirements.py",
          "ERROR SKILL_TOOL_MISSING .ai/skills/lint/SKILL.md .ai/tools/check_requirements.py")),
        ("unknown hook event", bad_event, 1, ("ERROR HOOKS_SCHEMA .codex/hooks.json OnStop",)),
        ("invalid hooks JSON", bad_json, 1, ("ERROR HOOKS_SCHEMA .codex/hooks.json",)),
        ("hook command script missing", missing_hook_script, 1,
         ("ERROR HOOK_SCRIPT_MISSING .codex/hooks.json", "ERROR HOOK_SCRIPT_MISSING .claude/settings.json")),
        ("missing CLAUDE.md entry point", no_claude_md, 0, ("WARN CLAUDE_MD_SHIM CLAUDE.md",)),
        ("CLAUDE.md that only mentions AGENTS.md in code", claude_md_without_import, 0,
         ("WARN CLAUDE_MD_SHIM CLAUDE.md @AGENTS.md",)),
        ("invalid Claude Code settings JSON", bad_claude_settings, 1, ("ERROR HOOKS_SCHEMA .claude/settings.json",)),
        ("missing Codex specialist", missing_codex_agent, 1, ("ERROR AGENT_PROFILE_MISSING .codex/agents/ops_agent.toml",)),
        ("Codex specialist with wrong name", bad_codex_agent, 1, ("ERROR AGENT_PROFILE_INVALID .codex/agents/test_agent.toml",)),
        ("missing Claude specialist", missing_claude_agent, 1, ("ERROR AGENT_PROFILE_MISSING .claude/agents/product_agent.md",)),
        ("Claude specialist with wrong name", bad_claude_agent, 1, ("ERROR AGENT_PROFILE_INVALID .claude/agents/architect_agent.md",)),
        ("missing canonical role", missing_role, 1, ("ERROR ROLE_NOT_DECLARED schema/agent-roles.yaml ops_agent",)),
        ("Ops stage owner mismatch", broken_ops_stage, 1, ("ERROR ROLE_STAGE_MISMATCH dev-flow.yaml ops_agent",)),
    )
    for label, mutate, expected, names in cases:
        with tempfile.TemporaryDirectory(prefix="framework-check-") as temporary:
            copy = Path(temporary) / "project"
            shutil.copytree(root, copy)
            before = snapshot(copy)
            mutate(copy)
            changed = snapshot(copy)
            code, output = check_framework(copy)
            require(code == expected and all(name in output for name in names),
                    f"framework check missed {label} (exit {code}):\n{output}")
            require(snapshot(copy) == changed, f"framework check edited files for {label}")
            require(before != changed, f"framework fixture did not change for {label}")
        print(f"PASS framework check reports {label}")

    with tempfile.TemporaryDirectory(prefix="framework-check-") as temporary:
        copy = Path(temporary) / "project"
        shutil.copytree(root, copy)
        claude_settings_without_hooks(copy)
        code, output = check_framework(copy)
        require(code == 0 and "errors=0 warnings=0" in output,
                f"Claude Code settings without hooks must not be reported:\n{output}")
    agents = len((root / "AGENTS.md").read_text())
    claude = len((root / "CLAUDE.md").read_text())
    require(f"ALWAYS_ON_SIZE AGENTS.md {agents} chars" in output and
            f"ALWAYS_ON_SIZE CLAUDE.md {agents + claude} chars" in output,
            f"always-on size must be reported per tool with imports expanded:\n{output}")
    print("PASS framework check reports always-on size per tool and accepts Claude settings without hooks")

    require("HARD_CONSTRAINTS AGENTS.md 12 rules 7 with a check, 5 text only" in check_framework(root)[1],
            "framework check must count hard constraints and the checks behind them")
    for label, change, expected in (
        ("hard constraint without a check column", lambda t: t.replace(
            "| `.ai/tools/check_framework.py` |\n", "| |\n", 1), "WARN HARD_CONSTRAINT_UNTAGGED AGENTS.md HC-06"),
        ("generated AGENTS.md without hard constraints", lambda t: t.replace("# Hard Constraints", "# Rules", 1),
         "WARN HARD_CONSTRAINTS_MISSING AGENTS.md"),
    ):
        with tempfile.TemporaryDirectory(prefix="framework-check-") as temporary:
            copy = Path(temporary) / "project"
            shutil.copytree(root, copy)
            agents = copy / "AGENTS.md"
            agents.write_text(change(agents.read_text()))
            code, output = check_framework(copy)
            require(code == 0 and expected in output, f"framework check missed {label}:\n{output}")
        print(f"PASS framework check reports {label}")


WORKFLOW_CHECKER = ".ai/tools/check_workflow.py"


def check_workflow(root):
    result = subprocess.run(
        ["python3", str(root / WORKFLOW_CHECKER), "--root", str(root)],
        capture_output=True, text=True, timeout=30,
    )
    return result.returncode, result.stdout + result.stderr


def workflow_task(task_id, status, rows, blocked_by="[]", resume_state=""):
    table = "".join(f"| 2026-10-30 | {a} | {b} | {role} | {actor} | {ref} |\n" for a, b, role, actor, ref in rows)
    return (f"---\nid: {task_id}\nstatus: {status}\nblocked_by: {blocked_by}\nresume_state: {resume_state}\n---\n"
            f"# Task\n\n## Status History\n\n| At | From | To | Role | Actor | Ref |\n|---|---|---|---|---|---|\n{table}\n"
            "## Execution Evidence\n")


def decision(qid, status="open", **answer):
    fields = "".join(f"- {key}: {answer.get(key, '')}\n" for key in ("answer", "answered_by", "answered_at", "answer_ref"))
    return f"\n## {qid} Which export format?\n\n- status: {status}\n- asked_by: TASK-002 (dev, Agent)\n{fields}"


def workflow_checks(root):
    code, output = check_workflow(root)
    require(code == 0 and "tasks=0" in output and "errors=0 warnings=0" in output,
            f"empty project must pass the workflow check:\n{output}")
    workitems = root / "wiki/workitems"
    queue = root / "wiki/decisions/HUMAN_DECISIONS.md"
    template = queue.read_text()
    implemented = [("proposed", "ready", "tech", "Agent", "STORY-001"), ("ready", "in_progress", "dev", "Agent", "auth"),
                   ("in_progress", "review", "dev", "Agent", "GREEN CURRENT")]
    verified = implemented + [("review", "done", "test", "Reviewer", "evidence.py verify CURRENT")]
    (workitems / "TASK-001.md").write_text(workflow_task("TASK-001", "done", verified))
    code, output = check_workflow(root)
    require(code == 0 and "errors=0 warnings=0" in output and "active_tasks=0" in output,
            f"verified Task with a valid history was reported:\n{output}")
    require("Q-001" not in template.replace("## Q-001 Short question", ""), "decision template must stay inside its fence")
    print("PASS workflow check accepts a Task moved along the transitions and verified by another role")

    ops_implemented = [("proposed", "ready", "tech", "Architect", "release Task ready"),
                       ("ready", "in_progress", "ops", "Operator", "authorized release preparation"),
                       ("in_progress", "review", "ops", "Operator", "OPS_READY_GATE evidence")]
    ops_verified = ops_implemented + [("review", "done", "test", "Reviewer", "independent smoke check")]
    (workitems / "TASK-002.md").write_text(workflow_task("TASK-002", "done", ops_verified))
    code, output = check_workflow(root)
    require(code == 0 and "errors=0 warnings=0" in output,
            f"Ops Task with independent verification was rejected:\n{output}")
    print("PASS Ops may execute an authorized Task and submit it for independent verification")
    (workitems / "TASK-002.md").unlink()

    cases = (
        ("implementer moving its own work to done", workflow_task(
            "TASK-001", "done", implemented + [("review", "done", "dev", "Agent", "GREEN")]), None, 1,
         ("ERROR TRANSITION_BY_WRONG_ROLE", "WARN SELF_VERIFIED")),
        ("same actor verifying in another role", workflow_task(
            "TASK-001", "done", implemented + [("review", "done", "test", "Agent", "verify CURRENT")]), None, 0,
         ("WARN SELF_VERIFIED",)),
        ("Ops self-verifying its own work", workflow_task(
            "TASK-001", "done", ops_implemented + [("review", "done", "ops", "Operator", "release prepared")]), None, 1,
         ("ERROR TRANSITION_BY_WRONG_ROLE", "WARN SELF_VERIFIED")),
        ("a skipped review", workflow_task(
            "TASK-001", "done", implemented[:2] + [("in_progress", "done", "test", "Reviewer", "verify")]), None, 1,
         ("ERROR TRANSITION_NOT_ALLOWED wiki/workitems/TASK-001.md TASK-001 row 3 in_progress->done",)),
        ("status without a history row", workflow_task("TASK-001", "review", implemented[:2]), None, 1,
         ("ERROR STATUS_WITHOUT_TRANSITION",)),
        ("done without a reference", workflow_task(
            "TASK-001", "done", implemented + [("review", "done", "test", "Reviewer", "")]), None, 1,
         ("ERROR TRANSITION_WITHOUT_REF",)),
        ("an Agent cancelling a Task", workflow_task(
            "TASK-001", "cancelled", implemented[:1] + [("ready", "cancelled", "pm", "Agent", "scope cut")]), None, 1,
         ("ERROR TRANSITION_BY_WRONG_ROLE",)),
        ("blocked without a reason or resume state", workflow_task(
            "TASK-001", "blocked", implemented[:2] + [("in_progress", "blocked", "dev", "Agent", "")]), None, 1,
         ("ERROR BLOCKED_WITHOUT_REASON", "ERROR BLOCKED_WITHOUT_RESUME_STATE")),
        ("blocked on an unknown question", workflow_task(
            "TASK-001", "blocked", implemented[:2] + [("in_progress", "blocked", "dev", "Agent", "Q-009")],
            "[Q-009]", "in_progress"), None, 1, ("ERROR BLOCKED_ON_UNKNOWN_DECISION wiki/workitems/TASK-001.md Q-009",)),
        ("an open question holding up a Task", workflow_task(
            "TASK-001", "blocked", implemented[:2] + [("in_progress", "blocked", "dev", "Agent", "Q-001")],
            "[Q-001]", "in_progress"), decision("Q-001"), 0,
         ("INFO OPEN_DECISION wiki/decisions/HUMAN_DECISIONS.md Q-001", "blocks TASK-001", "blocked_on_human=1")),
        ("an answer without who, when and their words", workflow_task("TASK-001", "proposed", []),
         decision("Q-001", "answered", answer="CSV"), 1, ("ERROR DECISION_ANSWER_INCOMPLETE",)),
        ("an answered question still blocking a Task", workflow_task(
            "TASK-001", "blocked", implemented[:2] + [("in_progress", "blocked", "dev", "Agent", "Q-001")],
            "[Q-001]", "in_progress"),
         decision("Q-001", "answered", answer="CSV", answered_by="johnson", answered_at="2026-10-30",
                  answer_ref="chat: use CSV"), 0, ("WARN BLOCKER_RESOLVED_TASK_STILL_BLOCKED",)),
        ("unblocking to another state", workflow_task(
            "TASK-001", "review", implemented[:2] + [("in_progress", "blocked", "dev", "Agent", "Q-001"),
                                                     ("blocked", "review", "dev", "Agent", "Q-001")]),
         decision("Q-001", "answered", answer="CSV", answered_by="johnson", answered_at="2026-10-30",
                  answer_ref="chat: use CSV"), 1, ("ERROR TRANSITION_NOT_ALLOWED", "returns to in_progress")),
        ("a duplicated question ID", workflow_task("TASK-001", "proposed", []), decision("Q-001") + decision("Q-001"), 1,
         ("ERROR DECISION_DUPLICATE_ID",)),
    )
    for label, task, questions, expected, names in cases:
        with tempfile.TemporaryDirectory(prefix="workflow-check-") as temporary:
            copy = Path(temporary) / "project"
            shutil.copytree(root, copy)
            (copy / "wiki/workitems/TASK-001.md").write_text(task)
            if questions:
                target = copy / "wiki/decisions/HUMAN_DECISIONS.md"
                target.write_text(target.read_text() + questions)
            before = snapshot(copy)
            code, output = check_workflow(copy)
            require(code == expected and all(name in output for name in names),
                    f"workflow check missed {label} (exit {code}):\n{output}")
            require(snapshot(copy) == before, f"workflow check edited files for {label}")
        print(f"PASS workflow check reports {label}")

    with tempfile.TemporaryDirectory(prefix="workflow-check-") as temporary:
        copy = Path(temporary) / "project"
        shutil.copytree(root, copy)
        (copy / "wiki/workitems/TASK-001.md").write_text(
            workflow_task("TASK-001", "blocked", implemented[:2] + [("in_progress", "blocked", "dev", "Agent", "Q-001")],
                          "[Q-001]", "in_progress").replace("blocked_by: [Q-001]", "blocked_by:\n  - Q-001"))
        target = copy / "wiki/decisions/HUMAN_DECISIONS.md"
        target.write_text(target.read_text() + decision("Q-001", "answered", answer="CSV", answered_by="johnson",
                                                        answered_at="2026-10-30", answer_ref="chat: use CSV"))
        (copy / "wiki/workitems/TASK-001.md").write_text((copy / "wiki/workitems/TASK-001.md").read_text().replace(
            "| in_progress | blocked | dev | Agent | Q-001 |\n",
            "| in_progress | blocked | dev | Agent | Q-001 |\n| 2026-10-30 | blocked | in_progress | dev | Agent | Q-001 answered |\n")
            .replace("status: blocked", "status: in_progress").replace("  - Q-001\n", "").replace("resume_state: in_progress", "resume_state:"))
        code, output = check_workflow(copy)
        require(code == 0 and "errors=0 warnings=0" in output, f"unblocking to resume_state was reported:\n{output}")
        (copy / "wiki/workitems/TASK-002.md").write_text("---\nid: TASK-002\nstatus: in_progress\n---\n# Task\n")
        evidence_dir = copy / "raw/evidence/TASK-002"
        evidence_dir.mkdir(parents=True)
        for index in range(3):
            (evidence_dir / f"2026103{index}T000000Z-green.json").write_text(json.dumps({"result": "FAIL", "valid": True}))
        code, output = check_workflow(copy)
        require(code == 0 and "INFO LEGACY_TASK_NO_HISTORY wiki/workitems/TASK-002.md" in output and
                "WARN REPEATED_ATTEMPTS wiki/workitems/TASK-002.md TASK-002 3 failed" in output,
                f"legacy Task or repeated failures not reported:\n{output}")
    print("PASS workflow check accepts unblocking to resume_state, skips legacy Tasks and flags repeated failed GREEN")

    with tempfile.TemporaryDirectory(prefix="transition-cli-") as temporary:
        copy = Path(temporary) / "project"
        shutil.copytree(root, copy)
        task_md = copy / "wiki/workitems/TASK-090.md"
        task_md.write_text("---\nid: TASK-090\ntype: work_item\nwork_type: task\nstatus: ready\n---\n# Demo\n")
        def run_tr(*args):
            res = subprocess.run(
                ["python3", str(copy / ".ai/tools/transition_task.py"), "--root", str(copy), *args],
                capture_output=True, text=True, timeout=30, cwd=copy,
            )
            return res.returncode, res.stdout + res.stderr

        # 2-hop ready -> in_progress -> review by dev
        code, out = run_tr("TASK-090", "--to", "review", "--role", "developer_agent", "--actor", "DevBot", "--ref", "reports/test-results/t90.md")
        require(code == 0 and "ready -> in_progress -> review" in out, f"2-hop transition failed: {out}")
        code, out = check_workflow(copy)
        require(code == 0 and "errors=0 warnings=0" in out, f"workflow check rejected transitioned Task:\n{out}")

        # Negative: dev cannot move review -> done; dev cannot cancel; same actor cannot mark done
        code, _ = run_tr("TASK-090", "--to", "done", "--role", "dev", "--actor", "DevBot", "--ref", "ev.log")
        require(code != 0, "transition_task must reject dev moving review->done")
        code, _ = run_tr("TASK-090", "--to", "cancelled", "--role", "dev", "--actor", "DevBot", "--ref", "none")
        require(code != 0, "transition_task must reject agent cancelling Task")
        code, _ = run_tr("TASK-090", "--to", "done", "--role", "test", "--actor", "DevBot", "--ref", "ev.log")
        require(code != 0, "transition_task must reject self-verify actor by default")

        # Independent test actor moves review -> done with ref
        code, out = run_tr("TASK-090", "--to", "done", "--role", "test_agent", "--actor", "QaBot", "--ref", "raw/evidence/TASK-090/verify.log")
        require(code == 0, f"independent review->done failed: {out}")
        code, out = check_workflow(copy)
        require(code == 0 and "errors=0 warnings=0" in out, f"workflow check rejected done Task:\n{out}")

        # Post-dev evidence.py --phase verify positive, anti-forgery, and staleness
        mod = copy / "verify_mod"
        mod.mkdir()
        (mod / "calc.py").write_text("def value():\n    return 1\n")
        (mod / "test_calc.py").write_text(CALC_TEST)
        code, out = evidence(copy, "run", "--task", "TASK-090", "--phase", "verify",
                             "--tests", "verify_mod/test_calc.py", "--covers", "STORY-001#TC-P-01",
                             "--inputs", "verify_mod/calc.py", "--", "true")
        require(code != 0 and "TRIVIAL_COMMAND" in out, f"verify allowed trivial command:\n{out}")
        code, out = evidence(copy, "run", "--task", "TASK-090", "--phase", "verify",
                             "--tests", "verify_mod/test_calc.py", "--covers", "STORY-001#TC-P-01",
                             "--inputs", "verify_mod/calc.py", "--", "python3", "verify_mod/test_calc.py")
        require(code == 0 and "TASK-090 VERIFY recorded" in out, f"post-dev verify failed:\n{out}")
        code, out = evidence(copy, "verify", "--task", "TASK-090")
        require(code == 0 and "TASK-090 CURRENT VERIFY" in out, f"evidence verify missed CURRENT VERIFY:\n{out}")
        (mod / "calc.py").write_text("def value():\n    return 2\n")
        code, out = evidence(copy, "verify", "--task", "TASK-090")
        require(code != 0 and "TASK-090 STALE" in out, f"evidence verify missed STALE after input change:\n{out}")
    print("PASS transition_task.py enforces schema transitions and evidence.py --phase verify tracks post-dev verification")


def evidence(root, *args):
    result = subprocess.run(
        ["python3", str(root / ".ai/tools/evidence.py"), "--root", str(root), *args],
        capture_output=True, text=True, timeout=60, cwd=root,
    )
    return result.returncode, result.stdout + result.stderr


CALC_TEST = (
    "import unittest\nfrom calc import value\n\n"
    "class T(unittest.TestCase):\n    def test_value(self):\n        self.assertEqual(value(), 1)\n\n"
    "if __name__ == '__main__':\n    unittest.main()\n"
)


def calc_module(root, name):
    folder = root / name
    folder.mkdir()
    (folder / "calc.py").write_text("def value():\n    return 0\n")
    (folder / "test_calc.py").write_text(CALC_TEST)
    return folder


def fix_calc(folder):
    # A different size keeps Python from reusing the RED bytecode cached in the same second.
    (folder / "calc.py").write_text("def value():\n    return 0 + 1\n")


def bound_run(root, task, phase, folder, *command, covers=("STORY-001#TC-P-01",)):
    name = folder.name
    command = command or ("python3", f"{name}/test_calc.py")
    return evidence(root, "run", "--task", task, "--phase", phase, "--tests", f"{name}/test_calc.py",
                    "--covers", *covers, "--inputs", name, "wiki/workitems/STORY-001.md", "--", *command)


def evidence_checks(root):
    story = root / "wiki/workitems/STORY-001.md"
    if not story.exists():
        story.write_text(requirement_story())
    app = calc_module(root, "app")
    task = root / "wiki/workitems/TASK-001.md"
    task.write_text("---\nid: TASK-001\nstatus: in_progress\n---\n# Task\n")

    code, output = bound_run(root, "TASK-001", "red", app)
    require(code == 0 and "RED recorded" in output, f"behavior RED was not recorded:\n{output}")
    fix_calc(app)
    code, output = bound_run(root, "TASK-001", "green", app)
    require(code == 0 and "GREEN recorded" in output, f"bound GREEN was not recorded:\n{output}")
    code, output = evidence(root, "verify")
    require(code == 0 and "TASK-001 CURRENT" in output and "ACCEPTED" not in output.replace("not ACCEPTED", ""),
            f"current GREEN evidence was not verified:\n{output}")
    records = [json.loads(path.read_text()) for path in (root / "raw/evidence/TASK-001").glob("*.json")]
    require(len(records) == 2 and all(r["tests"] and r["covers"] == ["STORY-001#TC-P-01"] and "revision" in r
                                       and all("sha256" in item for item in r["inputs"]) for r in records),
            "evidence records lack test hashes, covered cases or revision")
    require(not (root / "generated/evidence").exists(), "evidence was written to the recomputable generated/ folder")
    print("PASS evidence records a bound RED and GREEN under raw/evidence with test hashes, cases and revision")

    for label, path, change in (
        ("implementation change", "app/calc.py", "def value():\n    return 1  # changed\n"),
        ("requirement change", "wiki/workitems/STORY-001.md", None),
    ):
        target = root / path
        original = target.read_text()
        target.write_text(change if change is not None else original + "\n变更。\n")
        code, output = evidence(root, "verify")
        require(code == 0 and "TASK-001 STALE" in output and path in output, f"{label} left old evidence current:\n{output}")
        task.write_text(task.read_text().replace("status: in_progress", "status: done"))
        code, output = evidence(root, "verify")
        require(code == 1 and "DONE_WITHOUT_CURRENT_GREEN" in output, f"done Task passed with stale evidence after {label}:\n{output}")
        task.write_text(task.read_text().replace("status: done", "status: in_progress"))
        target.write_text(original)
        print(f"PASS {label} makes old GREEN evidence stale; a done Task needs current evidence")

    (app / "calc.py").write_text("def value():\n    return 2  # wrong\n")
    code, output = bound_run(root, "TASK-001", "green", app)
    require(code == 1 and "GREEN failed" in output, f"failing GREEN was recorded as passing:\n{output}")
    code, output = evidence(root, "verify")
    require("TASK-001 FAIL" in output, f"latest failing GREEN was hidden by an older pass:\n{output}")
    require(len(list((root / "raw/evidence/TASK-001").glob("*.json"))) == 3, "failed attempt was not preserved")
    print("PASS failed GREEN is preserved and reported")

    forged = calc_module(root, "forged")
    for phase, command, problem in (
        ("red", ("false",), "TRIVIAL_COMMAND"),
        ("green", ("true",), "TRIVIAL_COMMAND"),
        ("red", ("python3", "-c", "import sys; sys.exit(1)"), "INLINE_COMMAND"),
        ("green", ("true",), "GREEN_WITHOUT_RED"),
    ):
        code, output = bound_run(root, "TASK-009", phase, forged, *command)
        require(code == 1 and problem in output, f"forged {phase} `{' '.join(command)}` was not rejected with {problem}:\n{output}")
    print("PASS forged RED/GREEN from false/true or inline code is rejected (F1)")

    cases = (
        ("COMMAND_DIFFERS_FROM_RED", lambda folder: None, {"command": ("python3", "{name}/test_calc.py", "-v")}),
        ("TESTS_CHANGED_SINCE_RED", lambda folder: (folder / "test_calc.py").write_text(
            CALC_TEST.replace("assertEqual(value(), 1)", "assertTrue(value() is not None)")), {}),
        ("COVERS_NOT_IN_RED", lambda folder: None, {"covers": ("STORY-001#TC-N-01",)}),
    )
    for index, (problem, tamper, options) in enumerate(cases, start=4):
        folder = calc_module(root, f"m{index}")
        code, output = bound_run(root, f"TASK-00{index}", "red", folder)
        require(code == 0 and "RED recorded" in output, f"setup RED failed for {problem}:\n{output}")
        fix_calc(folder)
        tamper(folder)
        command = tuple(part.format(name=folder.name) for part in options.get("command", ()))
        code, output = bound_run(root, f"TASK-00{index}", "green", folder, *command,
                                 covers=options.get("covers", ("STORY-001#TC-P-01",)))
        require(code == 1 and problem in output and "GREEN rejected" in output, f"GREEN passed despite {problem}:\n{output}")
        print(f"PASS GREEN is rejected with {problem}")

    flaky = root / "flaky"
    flaky.mkdir()
    (flaky / "test_calc.py").write_text(
        "import pathlib, unittest\n\nclass T(unittest.TestCase):\n    def test_flag(self):\n"
        "        self.assertTrue(pathlib.Path('flag.txt').exists())\n\n"
        "if __name__ == '__main__':\n    unittest.main()\n")
    (flaky / "calc.py").write_text("VALUE = 1\n")
    code, output = bound_run(root, "TASK-007", "red", flaky)
    require(code == 0 and "RED recorded" in output, f"setup RED failed for an environment flip:\n{output}")
    (root / "flag.txt").write_text("set outside the declared inputs\n")
    code, output = bound_run(root, "TASK-007", "green", flaky)
    require(code == 1 and "NOTHING_CHANGED_SINCE_RED" in output, f"GREEN without an implementation change passed:\n{output}")
    print("PASS GREEN is rejected when no implementation input changed since RED")

    (root / "empty_tests").mkdir()
    (root / "empty_tests/README.txt").write_text("no tests yet\n")
    code, output = evidence(root, "run", "--task", "TASK-008", "--phase", "red", "--tests", "empty_tests",
                            "--covers", "STORY-001#TC-P-01", "--inputs", "app", "--",
                            "python3", "-m", "unittest", "discover", "-s", "empty_tests")
    require(code == 1 and "RED rejected" in output, f"a RED where no tests ran was accepted:\n{output}")
    (app / "broken_test.py").write_text("import missing_module_for_red\n")
    code, output = evidence(root, "run", "--task", "TASK-002", "--phase", "red", "--tests", "app/broken_test.py",
                            "--covers", "STORY-001#TC-P-01", "--inputs", "app", "--", "python3", "app/broken_test.py")
    require(code == 1 and "INVALID_RED" in output, f"import error accepted as behavior RED:\n{output}")
    code, output = evidence(root, "run", "--task", "TASK-001", "--phase", "green", "--tests", "app/test_calc.py",
                            "--covers", "TC-P-01", "--inputs", "app", "missing-folder", "--", "python3", "app/test_calc.py")
    require(code == 2 and "INPUT_NOT_FOUND" in output and "BAD_COVERS" in output,
            f"evidence with a missing input or an unqualified case was recorded:\n{output}")
    require(len(list((root / "raw/evidence/TASK-001").glob("*.json"))) == 3, "invalid-argument attempt was recorded")
    print("PASS no-tests-ran and import-error RED are rejected; missing inputs and unqualified cases record nothing")

    legacy = root / "generated/evidence/TASK-010"
    legacy.mkdir(parents=True)
    (legacy / "20261001T000000Z-green.json").write_text(json.dumps({
        "task": "TASK-010", "phase": "green", "command": ["true"], "started_at": "2026-10-01T00:00:00+00:00",
        "result": "PASS", "valid": True, "log": "generated/evidence/TASK-010/x.log", "inputs": []}))
    (root / "wiki/workitems/TASK-010.md").write_text("---\nid: TASK-010\nstatus: done\n---\n# Task\n")
    code, output = evidence(root, "verify", "--task", "TASK-010")
    require(code == 1 and "UNBOUND_EVIDENCE TASK-010" in output and "LEGACY_EVIDENCE_LOCATION" in output
            and "DONE_WITHOUT_CURRENT_GREEN TASK-010" in output, f"legacy unbound evidence counted as proof:\n{output}")
    print("PASS legacy unbound evidence is read and reported, but never proves a done Task")

    adr_app = calc_module(root, "adr_app")
    fix_calc(adr_app)
    adr_path = root / "wiki/decisions/DEC-ITER-1-AAA11111.md"
    adr_path.parent.mkdir(parents=True, exist_ok=True)
    adr_original = (
        "---\n"
        "id: DEC-ITER-1-AAA11111\n"
        "type: adr\n"
        "title: 方案拍板\n"
        "status: accepted\n"
        "goal: GOAL-001\n"
        "outcome_status: pending\n"
        "created_at: '2026-12-08'\n"
        "updated_at: '2026-12-08'\n"
        "---\n"
        "# Context\n\n核心范围确认。\n\n"
        "# Decision\n\n- **采纳选项**：`B` · 均衡方案\n\n"
        "## Outcome Retrofill\n\n"
        "- 待本目标完成独立回归或人工 Review 后自动回填结果。\n\n"
        "# Related WorkItems\n\n- Goal: `GOAL-001`\n"
    )
    adr_path.write_text(adr_original)
    (root / "wiki/workitems/TASK-011.md").write_text("---\nid: TASK-011\nstatus: review\n---\n# Task\n")
    code, output = evidence(
        root, "run", "--task", "TASK-011", "--phase", "verify",
        "--tests", "adr_app/test_calc.py", "--covers", "STORY-001#TC-P-01",
        "--inputs", "adr_app", "wiki/decisions/DEC-ITER-1-AAA11111.md",
        "--", "python3", "adr_app/test_calc.py",
    )
    require(code == 0 and "VERIFY recorded" in output, f"ADR verify setup failed:\n{output}")
    adr_retrofilled = adr_original.replace(
        "outcome_status: pending", "outcome_status: validated"
    ).replace(
        "updated_at: '2026-12-08'", "updated_at: '2026-12-09'"
    ).replace(
        "- 待本目标完成独立回归或人工 Review 后自动回填结果。",
        "- [2026-12-09 01:02Z] 阶段 `independent-regression` · 实测结论：**PASS**",
    )
    adr_path.write_text(adr_retrofilled)
    code, output = evidence(root, "verify", "--task", "TASK-011")
    require(code == 0 and "TASK-011 CURRENT" in output, f"post-hoc ADR Outcome Retrofill falsely staled VERIFY:\n{output}")
    adr_path.write_text(adr_retrofilled.replace("均衡方案", "篡改后的范围"))
    code, output = evidence(root, "verify", "--task", "TASK-011")
    require(code == 1 and "TASK-011 STALE" in output and "DEC-ITER-1-AAA11111.md" in output,
            f"real ADR decision edit was not caught as STALE:\n{output}")
    print("PASS ADR Outcome Retrofill preserves VERIFY currency while real decision edits still trigger STALE")


def acceptance(root, *args):
    result = subprocess.run(["python3", str(root / ".ai/tools/check_acceptance.py"), "--root", str(root), *args],
                            capture_output=True, text=True, timeout=60, cwd=root)
    return result.returncode, result.stdout + result.stderr


def acceptance_checks(root):
    template = (root / "schema/templates/goal.md").read_text()
    goal_path = root / "raw/goals/GOAL-001.md"
    goal = template.replace("id: GOAL-XXX", "id: GOAL-001").replace("status: draft", "status: approved")
    goal_path.write_text(goal)
    contract = requirement_contract()
    contract["links"]["AC-02"]["verification"] = "manual"
    (root / "wiki/workitems/STORY-001.md").write_text(requirement_story(contract=contract))
    (root / "wiki/workitems/TASK-001.md").write_text(
        "---\nid: TASK-001\nparent_story: STORY-001\nstatus: in_progress\n---\n# Task\n")
    before = snapshot(root)
    code, output = acceptance(root)
    require(code == 1 and "GOAL_APPROVED_WITHOUT_RECORD GOAL-001" in output, f"approved Goal without a record passed:\n{output}")
    require(snapshot(root) == before, "check_acceptance edited files")
    goal = goal.replace("approval:\n  by:\n  at:\n  ref:",
                        "approval:\n  by: johnson\n  at: 2026-10-30\n  ref: \"chat: 目标确认，开始\"")
    goal_path.write_text(goal)
    code, output = acceptance(root)
    require(code == 0 and "GOAL-001#GSC-01 STORY-001#AC-01 GAP TC-P-01 MISSING" in output
            and "STORY-001#AC-02 WAITING_FOR_PERSON" in output and "GOAL-001 GAPS" in output,
            f"chain before evidence was not reported as gaps:\n{output}")
    code, output = acceptance(root, "impact", "STORY-001#AC-01")
    require(code == 0 and "TC STORY-001#TC-P-01 NO_EVIDENCE" in output and "Task TASK-001" in output,
            f"impact did not list the case and Task:\n{output}")
    print("PASS Goal approval needs a record; acceptance chain reports gaps; impact lists cases and Tasks (F2, M2)")

    app = calc_module(root, "app")
    code, output = bound_run(root, "TASK-001", "red", app)
    fix_calc(app)
    code, output = bound_run(root, "TASK-001", "green", app)
    require(code == 0, f"setup GREEN failed:\n{output}")
    code, output = acceptance(root)
    require("STORY-001#AC-01 COVERED TC-P-01 CURRENT" in output and "GOAL-001 GAPS" in output,
            f"bound GREEN did not cover the AC:\n{output}")
    accepted = goal.replace("acceptance:\n  status: not_accepted\n  by:\n  at:\n  ref:",
                            "acceptance:\n  status: accepted\n  by: johnson\n  at: 2026-10-31\n  ref: \"chat: 验收通过\"")
    goal_path.write_text(accepted)
    code, output = acceptance(root)
    require(code == 1 and "ACCEPTED_WITH_GAPS GOAL-001" in output, f"Goal accepted while an AC waits for a person:\n{output}")
    row = "|---|---|---|---|---|---|\n\n## Knowledge Evolution"
    require(goal.count(row) == 1, "Goal template Acceptance Record table moved")
    goal_path.write_text(goal.replace(row, row.replace("\n\n", "\n| 2026-10-31 | STORY-001#AC-02 | accepted |  |  |  |\n\n")))
    code, output = acceptance(root)
    require(code == 1 and "ACCEPTANCE_ROW_WITHOUT_PERSON GOAL-001" in output, f"acceptance row without a person passed:\n{output}")
    goal = goal.replace(row, row.replace("\n\n", "\n| 2026-10-31 | STORY-001#AC-02 | accepted | johnson | chat: 手工核对通过 | REV-GOAL-001-01 |\n\n"))
    goal_path.write_text(goal)
    code, output = acceptance(root)
    require(code == 0 and "ACCEPTED_BY_PERSON" in output and "GOAL-001 READY_FOR_REVIEW" in output,
            f"complete chain was not ready for review:\n{output}")
    goal_path.write_text(goal.replace("acceptance:\n  status: not_accepted", "acceptance:\n  status: accepted"))
    code, output = acceptance(root)
    require(code == 1 and "ACCEPTANCE_WITHOUT_RECORD GOAL-001" in output, f"Goal accepted without who and words:\n{output}")
    goal = goal.replace("acceptance:\n  status: not_accepted\n  by:\n  at:\n  ref:",
                        "acceptance:\n  status: accepted\n  by: johnson\n  at: 2026-10-31\n  ref: \"chat: 验收通过\"")
    goal_path.write_text(goal)
    code, output = acceptance(root)
    require(code == 0 and "GOAL-001 ACCEPTED" in output, f"recorded acceptance with a full chain was rejected:\n{output}")
    (app / "calc.py").write_text("def value():\n    return 1  # edited after acceptance\n")
    code, output = acceptance(root)
    require(code == 1 and "TC-P-01 STALE" in output and "ACCEPTED_WITH_GAPS" in output,
            f"changed code left the accepted chain current:\n{output}")
    fix_calc(app)
    print("PASS Goal acceptance needs a person's record and a full chain; later code changes reopen the gap (F2, F3)")

    story_path = root / "wiki/workitems/STORY-001.md"
    contract["revision"] = 2
    story_path.write_text(requirement_story(contract=contract))
    code, output = acceptance(root)
    require("REVISION_WITHOUT_CHANGE_REQUEST STORY-001" in output, f"Story revision without a change request passed:\n{output}")
    change = (root / "schema/templates/change-request.md").read_text().replace("id: CR-XXX", "id: CR-001") \
        .replace("status: proposed", "status: approved")
    (root / "wiki/changes/CR-001.md").write_text(change)
    story_path.write_text(requirement_story(contract=contract).replace("depends_on: []", "depends_on: []\nchange_requests: [CR-001]"))
    code, output = acceptance(root)
    require(code == 1 and "CHANGE_WITHOUT_APPROVAL CR-001" in output, f"approved change request without a record passed:\n{output}")
    (root / "wiki/changes/CR-001.md").write_text(change.replace("approval:\n  by:\n  at:\n  ref:",
                                                                "approval:\n  by: johnson\n  at: 2026-10-31\n  ref: \"chat: 同意改 AC-02\""))
    code, output = acceptance(root)
    require("REVISION_WITHOUT_CHANGE_REQUEST" not in output and "CHANGE_WITHOUT_APPROVAL" not in output,
            f"approved change request was not recognized:\n{output}")
    print("PASS change requests need a recorded approval and Story revisions cite one (M2)")


def requirement_contract_checks(root):
    goal = (
        "---\nid: GOAL-001\ntype: goal\ntitle: 采购审批\nstatus: approved\nrevision: 1\n---\n\n"
        "# Goal\n\n## 成功标准\n\n### GSC-01\n\n可观察结果。\n\n### GSC-02\n\n可观察结果。\n"
    )
    goal_path = root / "raw/goals/GOAL-001.md"
    story_path = root / "wiki/workitems/STORY-001.md"
    goal_path.write_text(goal)
    template = (root / "schema/templates/story.md").read_text()
    story_path.write_text(template.replace("STORY-XXX", "STORY-001").replace("GOAL-XXX", "GOAL-001").replace(
        "goal_success_criteria: []", "goal_success_criteria: [GOAL-001#GSC-01]"))
    code, output = check_requirements(root)
    require(code == 0 and "STORY-001 READY" in output, f"filled Story template fails its own contract:\n{output}")
    story_path.write_text(requirement_story())
    (root / "wiki/workitems/STORY-LEGACY.md").write_text("---\nid: STORY-LEGACY\nstatus: refining\n---\n# Legacy\n")
    code, output = check_requirements(root)
    require(code == 0 and "STORY-001 READY" in output, f"valid requirement contract failed:\n{output}")
    require("LEGACY_STORY_NOT_CHECKED" in output and "STORY-LEGACY" in output, f"legacy Story was not reported as unchecked:\n{output}")
    require("GAP GOAL-001#GSC-02" in output, f"uncovered Goal criterion was not shown:\n{output}")
    code, output = check_requirements(root, "--require-goal-coverage")
    require(code == 1 and "GOAL_COVERAGE_GAP" in output, f"required Goal coverage gap passed:\n{output}")
    print("PASS requirement contract accepts a valid six-view Story, reports legacy Stories and Goal coverage gaps")

    no_ui = requirement_contract()
    no_ui["views"]["prototype"] = {"applicable": False, "reason": "后台同步，无界面"}
    del no_ui["links"]["UI-01"]
    story_path.write_text(requirement_story(contract=no_ui, sections=("ARCH-01", "BR-01", "DEV-01", "UJ-01", "TC-P-01", "TC-N-01", "AC-01", "AC-02")))
    code, output = check_requirements(root)
    require(code == 0 and "STORY-001 READY" in output, f"explicit no-UI applicability failed:\n{output}")
    print("PASS explicit not-applicable prototype with a reason does not require invented pages")

    def contract_with(mutate):
        contract = requirement_contract()
        mutate(contract)
        return contract

    def drop_view(contract):
        del contract["views"]["business_logic"]

    def unexplained(contract):
        contract["views"]["prototype"] = {"applicable": False}

    def bad_rule(contract):
        contract["links"]["UI-01"]["rules"] = ["BR-99"]

    def untested(contract):
        contract["links"]["AC-02"]["tests"] = []

    def foreign_goal(contract):
        contract["links"]["AC-01"]["goal"] = ["GOAL-001#GSC-02"]
        contract["links"]["AC-02"]["goal"] = ["GOAL-001#GSC-02"]

    def blocking(contract):
        contract["open_questions"] = [{"id": "Q-01", "blocking": True, "text": "审批阈值待确认"}]

    cases = (
        ("missing view", {"contract": contract_with(drop_view)}, "MISSING_VIEW", "business_logic"),
        ("unexplained applicability", {"contract": contract_with(unexplained)}, "NOT_APPLICABLE_WITHOUT_REASON", "prototype"),
        ("undefined item", {"sections": ("BR-01", "DEV-01", "UI-01", "UJ-01", "TC-P-01", "TC-N-01", "AC-01", "AC-02")}, "UNDEFINED_ITEM", "ARCH-01"),
        ("prototype rule reference", {"contract": contract_with(bad_rule)}, "BROKEN_REFERENCE", "BR-99"),
        ("acceptance without test", {"contract": contract_with(untested)}, "AC_WITHOUT_TEST", "AC-02"),
        ("Story Goal criterion coverage", {"contract": contract_with(foreign_goal)}, "GSC_NOT_COVERED", "GOAL-001#GSC-01"),
        ("unknown dependency", {"depends_on": "[STORY-404]"}, "BROKEN_REFERENCE", "STORY-001.md:8 STORY-404"),
        ("invalid JSON", {"contract": "{"}, "CONTRACT_INVALID_JSON", "STORY-001.md:"),
    )
    for label, options, code_name, subject in cases:
        contract = options.pop("contract", None)
        text = requirement_story(**options, contract=None if isinstance(contract, str) else contract)
        if isinstance(contract, str):
            text = re.sub(r"(```json requirement-contract\n).*?(\n```)", lambda m: m.group(1) + contract + m.group(2), text, flags=re.S)
        story_path.write_text(text)
        code, output = check_requirements(root)
        require(code == 1 and code_name in output and subject in output and "STORY-001 NOT_READY" in output,
                f"bad requirement contract passed: {label}\n{output}")
        print(f"PASS requirement check rejects {label} and names {subject}")

    story_path.write_text(requirement_story(depends_on="[STORY-002]"))
    (root / "wiki/workitems/STORY-002.md").write_text(requirement_story("STORY-002", depends_on="[STORY-001]"))
    code, output = check_requirements(root)
    require(code == 1 and "DEPENDENCY_CYCLE" in output and "STORY-001 -> STORY-002 -> STORY-001" in output,
            f"dependency cycle passed:\n{output}")
    (root / "wiki/workitems/STORY-002.md").unlink()
    print("PASS requirement check rejects Story dependency cycles")

    for label, change, code_name in (
        ("unapproved Goal", lambda: goal_path.write_text(goal.replace("status: approved", "status: draft")), "GOAL_NOT_APPROVED"),
        ("blocking question", lambda: story_path.write_text(requirement_story(contract=contract_with(blocking))), "BLOCKING_QUESTION"),
    ):
        goal_path.write_text(goal)
        story_path.write_text(requirement_story())
        change()
        code, output = check_requirements(root)
        require(code == 0 and code_name in output and "STORY-001 NOT_READY" in output,
                f"{label} did not block readiness of a refining Story:\n{output}")
        text = story_path.read_text().replace("status: refining", "status: ready_for_task_decomposition")
        story_path.write_text(text)
        code, output = check_requirements(root)
        require(code == 1 and "READY_STATUS_WITHOUT_READINESS" in output,
                f"{label} allowed a Story to claim readiness:\n{output}")
        print(f"PASS complete fields cannot be Ready with {label}; claiming readiness fails")
    goal_path.write_text(goal)
    story_path.write_text(requirement_story())


def manifest(root):
    lines = (root / ".ai/framework-version").read_text().splitlines()
    files = lines[lines.index("files:") + 1:]
    return dict(reversed(line.split("  ", 1)) for line in files)


def set_manifest(root, entries):
    path = root / ".ai/framework-version"
    head = path.read_text().partition("files:\n")[0]
    path.write_text(head + "files:\n" + "".join(f"{entries[name]}  {name}\n" for name in sorted(entries)))


def upgrade(root, source, *args):
    result = subprocess.run(
        ["bash", str(source / "initdir.sh"), "--upgrade", *args], cwd=root,
        capture_output=True, text=True, timeout=120,
    )
    require(result.returncode == 0, f"upgrade {' '.join(args)} failed:\n{result.stdout}\n{result.stderr}")
    return result.stdout


def listed(output, status):
    section = output.partition(f"\n{status}: ")[2].partition("\n\n")[0]
    return {line.strip() for line in section.splitlines()[1:] if line.startswith("  ")}


def upgrade_checks(base):
    text = BOOTSTRAP.read_text()
    framework = set(text.partition('FRAMEWORK_FILES="')[2].partition('"')[0].split())
    owned = set(text.partition('PROJECT_FILES="')[2].partition('"')[0].split())
    written = set(re.findall(r'^(?:cat|sed [^\n]*) > "?([^" \n]+)"?', text, re.MULTILINE)) - {"$1"}
    require(written <= framework | owned, f"files missing from upgrade lists: {sorted(written - framework - owned)}")

    source = base / "new bootstrap"
    source.mkdir()
    (source / "initdir.sh").write_text(text)
    (source / "00_AI_WARMUP.md").write_text(WARMUP.read_text())
    project = base / "upgrade project"
    project.mkdir()
    (project / "initdir.sh").write_text(text)
    (project / "00_AI_WARMUP.md").write_text(WARMUP.read_text())
    subprocess.run(["bash", "initdir.sh"], cwd=project, capture_output=True, check=True, timeout=60)
    entries = manifest(project)
    require(framework | {"initdir.sh", "00_AI_WARMUP.md"} <= set(entries), "version file misses framework files")
    require(all(entries[name] == hashlib.sha256((project / name).read_bytes()).hexdigest() for name in entries),
            "version file hashes differ from generated files")
    print("PASS initialization records the sha256 of every framework file it writes")

    fresh = {name: (project / name).read_bytes() for name in framework}
    stale, local, merge, review, new = (
        ".ai/skills/lint/SKILL.md", "schema/policies.yaml", "schema/templates/story.md",
        "AGENTS.md", ".ai/tools/evidence.py",
    )
    (project / stale).write_text("# old lint Skill\n")
    entries[stale] = hashlib.sha256(b"# old lint Skill\n").hexdigest()
    (project / local).write_text((project / local).read_text() + "# local rule\n")
    (project / merge).write_text("# old story template\n# local tweak\n")
    entries[merge] = hashlib.sha256(b"# old story template\n").hexdigest()
    (project / review).write_text("# AGENTS without a baseline\n")
    del entries[review]
    (project / new).unlink()
    set_manifest(project, entries)

    before = snapshot(project)
    output = upgrade(project, source)
    require(snapshot(project) == before, "upgrade analysis changed project files")
    for status, name in (("NEW", new), ("UPDATE", stale), ("LOCAL", local), ("MERGE", merge), ("REVIEW", review)):
        require(name in listed(output, status), f"{name} not reported as {status}:\n{output}")
    require("UPGRADE_ANALYSIS new=1 update=1 merge=1 review=1 local=1" in output, f"unexpected counts:\n{output}")
    print("PASS upgrade analysis classifies new, stale, local, merge and unknown-baseline files without writing")

    upgrade(project, source, "--apply")
    require((project / stale).read_bytes() == fresh[stale], "unedited stale file was not replaced")
    require((project / new).read_bytes() == fresh[new] and os.access(project / new, os.X_OK), "new tool not created executable")
    for name, content in ((local, None), (merge, "# old story template\n# local tweak\n"), (review, "# AGENTS without a baseline\n")):
        require(content is None or (project / name).read_text() == content, f"apply changed edited file {name}")
    require((project / local).read_text().endswith("# local rule\n"), "apply dropped a local edit")
    print("PASS --apply creates new files and replaces only unedited ones; edited files stay untouched")

    output = upgrade(project, source, "--mark-merged", merge)
    require(manifest(project)[merge] == hashlib.sha256(fresh[merge]).hexdigest(), "merged baseline not recorded")
    require(merge in listed(output, "LOCAL") and "merge=0" in output, f"merged file still pending:\n{output}")
    before = snapshot(project)
    subprocess.run(["bash", "initdir.sh"], cwd=project, capture_output=True, check=True, timeout=60)
    require(snapshot(project) == before, "rerun after upgrade changed files")
    print("PASS --mark-merged records the new baseline; a rerun keeps the project unchanged")

    legacy = base / "pre-version project"
    legacy.mkdir()
    subprocess.run(["bash", str(source / "initdir.sh")], cwd=legacy, capture_output=True, check=True, timeout=60)
    (legacy / ".ai/framework-version").unlink()
    (legacy / local).write_text((legacy / local).read_text() + "# local rule\n")
    output = upgrade(legacy, source, "--base", str(source / "initdir.sh"))
    require(local in listed(output, "LOCAL") and " review=0 " in output, f"--base did not provide a baseline:\n{output}")
    print("PASS --base supplies a baseline for projects initialized before the version file")


def handoff_checks(root):
    """Portable handoffs are validated, never inferred to be permission or gate approval."""
    schema = json.loads((root / "schema/agent-handoff.schema.json").read_text())
    require(schema["title"] == "AI-Native-Scrum Agent Handoff v1", "handoff JSON Schema missing")
    proof = root / "raw/evidence/handoff-fixture.json"
    proof.write_text('{"note":"synthetic contract fixture, not real test evidence"}\n')
    proposal = root / "handoff-input.json"
    record = {
        "schema": "agent-handoff/v1", "handoff_id": "HND-001", "goal_id": "GOAL-001",
        "story_or_task_ids": ["STORY-001"], "from_role": "product_agent", "to_role": "architect_agent",
        "source_revision": "manual:isolated-contract-test", "input_refs": ["README.md"],
        "output_refs": ["schema/agent-roles.yaml"], "gate_result": "PASS",
        "evidence_refs": ["raw/evidence/handoff-fixture.json"], "blockers": [],
        "authorization_ref": "wiki/decisions/HUMAN_DECISIONS.md", "initiated_by": "test-fixture",
        "timestamp": "2026-11-02T09:00:00+08:00",
    }

    def invoke(mode, payload):
        proposal.write_text(json.dumps(payload, ensure_ascii=False))
        return subprocess.run(
            [sys.executable, str(root / ".ai/tools/agent_handoff.py"), "--root", str(root),
             mode, "--input", str(proposal)], text=True, capture_output=True
        )

    valid = invoke("validate", record)
    require(valid.returncode == 0 and "VALID HANDOFF_RECORD" in valid.stdout,
            f"valid handoff rejected: {valid.stderr}")
    created = invoke("create", record)
    require(created.returncode == 0 and (root / "wiki/handoffs/HND-001.json").is_file(),
            f"handoff was not appended: {created.stderr}")
    repeated = invoke("create", record)
    require(repeated.returncode == 1 and "HANDOFF_EXISTS" in repeated.stderr,
            "handoff overwrite must be refused")
    print("PASS handoff contract validates and appends one immutable role exchange")

    cases = [
        ("missing real reference", {**record, "evidence_refs": ["raw/evidence/not-found.json"]}, "missing evidence_refs"),
        ("path traversal", {**record, "input_refs": ["../../outside.txt"]}, "reference escapes project root"),
        ("claiming PASS without evidence", {**record, "evidence_refs": []}, "PASS needs referenced evidence"),
        ("unknown or self role", {**record, "to_role": "product_agent"}, "distinct known roles"),
        ("BLOCKED without reason", {**record, "gate_result": "BLOCKED"}, "BLOCKED must explain"),
        ("missing authorization record", {**record, "authorization_ref": "wiki/no-authorization.md"}, "authorization_ref"),
    ]
    for label, invalid, expected in cases:
        result = invoke("validate", invalid)
        require(result.returncode == 1 and expected in result.stderr,
                f"invalid handoff accepted: {label}: {result.stdout} {result.stderr}")
        print(f"PASS handoff rejects {label}")
    proposal.unlink()
    proof.unlink()


def gate_checks(project):
    """A current GREEN is necessary, independent review and Ops readiness also need records."""
    schema = json.loads((project / "schema/gate-review.schema.json").read_text())
    require(schema["title"] == "AI-Native-Scrum Gate Review v1", "gate review JSON Schema missing")
    (project / "raw/goals/GOAL-001.md").write_text("---\nid: GOAL-001\nstatus: approved\n---\nFixture, not human approval.\n")
    (project / "wiki/workitems/STORY-001.md").write_text(requirement_story())
    app = calc_module(project, "gate_app")
    code, output = bound_run(project, "TASK-001", "red", app)
    require(code == 0, f"gate fixture RED failed: {output}")
    fix_calc(app)
    code, output = bound_run(project, "TASK-001", "green", app)
    require(code == 0, f"gate fixture GREEN failed: {output}")
    latest = sorted((project / "raw/evidence/TASK-001").glob("*-green.json"))[-1]
    current = json.loads(latest.read_text())
    input_file = project / "gate-review-input.json"
    review = {
        "schema": "gate-review/v1", "review_id": "GATE-001", "goal_id": "GOAL-001",
        "gate_id": "TEST_VERIFY_GATE", "review_revision": "manual:isolated-gate-fixture",
        "reviewer_actor": "QA-person", "implementation_actor": "Dev-person",
        "task_ids": ["TASK-001"], "evidence_refs": [current["log"]], "ops": None,
    }

    def invoke(payload):
        input_file.write_text(json.dumps(payload))
        return subprocess.run([sys.executable, str(project / ".ai/tools/check_gates.py"), "--root", str(project),
                               "--review", str(input_file), "--json"], text=True, capture_output=True)

    valid = invoke(review)
    require(valid.returncode == 0 and json.loads(valid.stdout)["checks_passed"],
            f"current independent gate fixture was rejected: {valid.stderr} {valid.stdout}")
    print("PASS Test Verify check accepts current bound GREEN and distinct reviewer")

    for label, payload, expected in (
        ("self-verification", {**review, "reviewer_actor": "Dev-person"}, "SELF_VERIFIED"),
        ("missing GREEN reference", {**review, "evidence_refs": []}, "current GREEN log"),
        ("unverified Task", {**review, "task_ids": ["TASK-999"]}, "NONE"),
        ("path escape", {**review, "evidence_refs": ["../../secret"]}, "invalid path"),
    ):
        result = invoke(payload)
        require(result.returncode == 1 and expected in result.stdout,
                f"gate accepted {label}: {result.stdout} {result.stderr}")
        print(f"PASS Test Verify check rejects {label}")

    changed = app / "calc.py"
    old_code = changed.read_text()
    changed.write_text(old_code + "\n# changed after GREEN\n")
    result = invoke(review)
    require(result.returncode == 1 and "STALE" in result.stdout,
            f"gate accepted stale GREEN: {result.stdout}")
    changed.write_text(old_code)
    print("PASS Test Verify check rejects stale implementation evidence")

    goal_path = project / "raw/goals/GOAL-001.md"
    approved_goal = goal_path.read_text()
    goal_path.write_text(approved_goal.replace("status: approved", "status: draft"))
    result = invoke(review)
    require(result.returncode == 1 and "goal is not in approved status" in result.stdout,
            f"gate accepted draft Goal: {result.stdout}")
    goal_path.write_text(approved_goal)
    print("PASS a draft Goal cannot pass an engineering gate")

    ops = {
        "applicability": "required", "reason": "", "release_plan": "docs/operations/release-plan.md",
        "runbook": "docs/operations/runbook.md", "monitoring_plan": "docs/operations/monitoring.md",
        "monitoring_owner": "on-call-operator", "smoke_evidence_ref": "raw/evidence/smoke.log",
        "approved_exemption_ref": "",
    }
    (project / "docs/operations").mkdir(parents=True)
    for path in ("release-plan.md", "runbook.md", "monitoring.md"):
        (project / "docs/operations" / path).write_text("Fixture only; not a real release.\n")
    (project / "raw/evidence/smoke.log").write_text("Fixture smoke; real smoke not run.\n")
    ops_review = {**review, "review_id": "GATE-002", "gate_id": "OPS_READY_GATE", "ops": ops}
    good = invoke(ops_review)
    require(good.returncode == 0, f"Ops readiness check rejected valid fields: {good.stdout}")
    missing = invoke({**ops_review, "ops": {**ops, "monitoring_owner": "", "runbook": "docs/operations/missing.md"}})
    require(missing.returncode == 1 and "monitoring_owner" in missing.stdout and "runbook" in missing.stdout,
            f"Ops readiness silently skipped missing files: {missing.stdout}")
    print("PASS Ops Ready check requires rollout, rollback, monitoring, owner and smoke evidence")

    exemption = {**ops, "applicability": "not_applicable", "reason": "Local-only script, no deployed service",
                 "approved_exemption_ref": "wiki/decisions/HUMAN_DECISIONS.md"}
    allowed = invoke({**ops_review, "ops": exemption})
    require(allowed.returncode == 0, f"explicit Ops exception was rejected: {allowed.stdout}")
    denied = invoke({**ops_review, "ops": {**exemption, "approved_exemption_ref": ""}})
    require(denied.returncode == 1 and "approved_exemption_ref" in denied.stdout,
            f"unapproved Ops exception passed: {denied.stdout}")
    print("PASS Ops exception requires a named record; no actual approval is inferred")
    input_file.unlink()


def runner_checks(project):
    """Test actual subprocess boundaries through fake binaries, never contact a model API."""
    schema = json.loads((project / "schema/work-run.schema.json").read_text())
    require(schema["title"] == "AI-Native-Scrum Local WorkRun v1", "WorkRun schema missing")
    runner = str(project / ".ai/tools/local_agent_runner.py")
    for kind in ("feature", "bugfix", "change_request"):
        route = subprocess.run([sys.executable, runner, "route", "--kind", kind],
                               cwd=project, text=True, capture_output=True)
        parsed = json.loads(route.stdout)
        require(route.returncode == 0 and parsed["kind"] == kind and parsed["stages"],
                f"P0 route invalid: {kind}: {route.stderr}")
        require(parsed["needs_human_change_approval"] == (kind == "change_request"),
                "change request route skipped the human approval boundary")
    print("PASS local runner plans all three P0 paths without starting an Agent")

    (project / "raw/goals/GOAL-001.md").write_text("---\nid: GOAL-001\nstatus: approved\n---\nSynthetic fixture.\n")
    prompt = project / "wiki/workitems/task-prompt.txt"
    prompt.write_text("Read the code and describe one safe small change; no deployment.\n")
    write_auth = project / "wiki/decisions/WRITE-AUTH.md"
    write_auth.write_text("Synthetic test approval. Not real permission.\n")
    bin_dir = project / "fake-cli"
    bin_dir.mkdir()
    codex = bin_dir / "codex"
    codex.write_text("#!/bin/sh\ncase \"$*\" in *'--sandbox read-only'*) echo codex-stub;; *) exit 23;; esac\n")
    codex.chmod(0o755)
    claude = bin_dir / "claude"
    claude.write_text("#!/bin/sh\ncase \"$*\" in *'--permission-mode plan'*) echo claude-stub;; *) exit 24;; esac\n")
    claude.chmod(0o755)
    env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
    base = [sys.executable, runner, "--root", str(project), "run", "--run-id", "RUN-001",
            "--goal", "GOAL-001", "--task", "TASK-001", "--role", "architect_agent",
            "--provider", "codex", "--prompt-file", "wiki/workitems/task-prompt.txt",
            "--authorization-ref", "wiki/decisions/HUMAN_DECISIONS.md"]

    def invoke(args, local_env=env):
        return subprocess.run(args, cwd=project, env=local_env, text=True, capture_output=True)

    dry = invoke(base)
    require(dry.returncode == 0 and '"mode": "dry_run"' in dry.stdout
            and not list((project / "wiki/runs").glob("*.json")),
            f"dry-run unexpectedly executed or wrote: {dry.stdout} {dry.stderr}")
    missing = invoke(base + ["--kind", "change_request", "--execute"])
    require(missing.returncode == 2 and "remains BLOCKED" in missing.stderr,
            f"unapproved change was executed: {missing.stdout} {missing.stderr}")
    prepared_change = invoke(base + ["--kind", "change_request", "--change-approval-ref",
                                     "wiki/decisions/WRITE-AUTH.md"])
    require(prepared_change.returncode == 0 and '"mode": "dry_run"' in prepared_change.stdout,
            f"recorded change approval must still default to dry-run: {prepared_change.stderr}")
    unsafe = invoke(base + ["--allow-write", "--execute"])
    require(unsafe.returncode == 2 and "separate --write-authorization-ref" in unsafe.stderr,
            f"write mode without separate authority was accepted: {unsafe.stderr}")
    print("PASS local runner refuses unapproved changes and unscoped write execution")

    done = invoke(base + ["--execute"])
    require(done.returncode == 0 and "WORK_RUN RUN-001 SUCCEEDED" in done.stdout,
            f"stub Codex read-only execution failed: {done.stdout} {done.stderr}")
    record = json.loads((project / "wiki/runs/RUN-001.json").read_text())
    require(record["result"] == "SUCCEEDED" and record["output_stored"] is False
            and record["execution_mode"] == "read_only"
            and record["stdout_sha256"] == hashlib.sha256(b"codex-stub\n").hexdigest(),
            "WorkRun must preserve only metadata/hash of provider output")
    repeated = invoke(base + ["--execute"])
    require(repeated.returncode == 2 and "already exists" in repeated.stderr,
            "WorkRun ID reuse must not rerun the Agent")
    print("PASS local runner records actual subprocess outcome without storing potentially sensitive output")

    claude_args = base.copy()
    claude_args[claude_args.index("RUN-001")] = "RUN-002"
    claude_args[claude_args.index("codex")] = "claude"
    claude_done = invoke(claude_args + ["--execute"])
    require(claude_done.returncode == 0 and "WORK_RUN RUN-002 SUCCEEDED" in claude_done.stdout,
            f"stub Claude read-only execution failed: {claude_done.stdout} {claude_done.stderr}")
    print("PASS both Codex and Claude read-only adapters are exercised with isolated stubs")

    bad = invoke(base + ["--allow-write", "--write-authorization-ref", "wiki/decisions/HUMAN_DECISIONS.md"])
    require(bad.returncode == 2 and "distinct project record" in bad.stderr,
            "write authorization cannot silently reuse the same record")
    (project / "wiki/runs/RUN-003.json").write_text("existing user data\n")
    duplicate = invoke([*base[:base.index("RUN-001")], "RUN-003", *base[base.index("RUN-001")+1:], "--execute"])
    require(duplicate.returncode == 2 and (project / "wiki/runs/RUN-003.json").read_text() == "existing user data\n",
            "runner must not overwrite existing user data")
    print("PASS run records are append-only and distinct write authorization is required")

    codex.write_text("#!/bin/sh\ncase \"$*\" in *'--sandbox workspace-write'*) "
                     "echo write-stub; echo sample-artifact > wiki/workitems/runner-output.txt;; *) exit 24;; esac\n")
    codex.chmod(0o755)
    writable = base.copy()
    writable[writable.index("RUN-001")] = "RUN-004"
    write_done = invoke(writable + ["--allow-write", "--write-authorization-ref",
                                    "wiki/decisions/WRITE-AUTH.md", "--artifact-ref",
                                    "wiki/workitems/runner-output.txt", "--execute"])
    require(write_done.returncode == 0 and
            json.loads((project / "wiki/runs/RUN-004.json").read_text())["execution_mode"] == "workspace_write"
            and "wiki/workitems/runner-output.txt" in
            json.loads((project / "wiki/runs/RUN-004.json").read_text())["artifact_refs"],
            f"explicit write-scoped stub could not run: {write_done.stderr}")
    print("PASS local runner honors the separately authorized workspace-write mode")

    codex.write_text("#!/bin/sh\nsleep 2\n")
    codex.chmod(0o755)
    timed = base.copy()
    timed[timed.index("RUN-001")] = "RUN-005"
    timed_out = invoke(timed + ["--execute", "--timeout", "1"])
    require(timed_out.returncode == 1 and
            json.loads((project / "wiki/runs/RUN-005.json").read_text())["result"] == "TIMEOUT",
            f"run timeout did not retain the failed attempt: {timed_out.stdout} {timed_out.stderr}")
    print("PASS local runner enforces a timeout and records failures without claiming completion")

    codex.write_text("#!/bin/sh\necho stub-exited-zero\n")
    codex.chmod(0o755)
    missing_output = base.copy()
    missing_output[missing_output.index("RUN-001")] = "RUN-006"
    failed = invoke(missing_output + ["--artifact-ref", "wiki/workitems/nonexistent-output.txt", "--execute"])
    recorded = json.loads((project / "wiki/runs/RUN-006.json").read_text())
    require(failed.returncode == 1 and recorded["result"] == "FAILED"
            and recorded["missing_artifact_refs"] == ["wiki/workitems/nonexistent-output.txt"],
            f"successful CLI exit falsely claimed a missing deliverable: {failed.stdout} {failed.stderr}")
    print("PASS missing declared artifacts prevent a successful WorkRun even when the CLI exits zero")


def graph_checks(project):
    """Project graph is a computed view, not a second source of truth or acceptance engine."""
    schema = json.loads((project / "schema/work-graph.schema.json").read_text())
    require(schema["title"] == "AI-Native-Scrum Computed Work Graph v1", "work graph schema missing")
    (project / "raw/goals/GOAL-001.md").write_text(
        "---\nid: GOAL-001\nstatus: approved\nacceptance:\n  status: not_accepted\n---\nTest fixture only.\n")
    (project / "wiki/workitems/STORY-001.md").write_text(
        "---\nid: STORY-001\nstatus: ready\ngoal_success_criteria: [GOAL-001#GSC-01]\n---\nSample Story.\n")
    (project / "wiki/workitems/TASK-001.md").write_text(
        "---\nid: TASK-001\nstatus: review\nparent_story: STORY-001\n"
        "goal_success_criteria: [GOAL-001#GSC-01]\n---\nSample Task.\n")
    app = calc_module(project, "graph_app")
    code, output = bound_run(project, "TASK-001", "red", app)
    require(code == 0, f"graph fixture RED failed: {output}")
    fix_calc(app)
    code, output = bound_run(project, "TASK-001", "green", app)
    require(code == 0, f"graph fixture GREEN failed: {output}")
    latest = sorted((project / "raw/evidence/TASK-001").glob("*-green.json"))[-1]
    evidence_log = json.loads(latest.read_text())["log"]
    (project / "wiki/handoffs/HND-001.json").write_text(json.dumps({
        "schema": "agent-handoff/v1", "handoff_id": "HND-001", "goal_id": "GOAL-001",
        "story_or_task_ids": ["TASK-001"], "from_role": "developer_agent", "to_role": "test_agent",
        "source_revision": "manual:fixture", "input_refs": ["wiki/workitems/TASK-001.md"],
        "output_refs": ["graph_app/calc.py"], "evidence_refs": [evidence_log], "gate_result": "NOT_RUN",
        "blockers": [], "authorization_ref": "wiki/decisions/HUMAN_DECISIONS.md",
        "initiated_by": "fixture", "timestamp": "2026-11-02T00:00:00Z",
    }))
    (project / "wiki/gates/GATE-001.json").write_text(json.dumps({
        "schema": "gate-review/v1", "review_id": "GATE-001", "goal_id": "GOAL-001",
        "gate_id": "TEST_VERIFY_GATE", "review_revision": "manual:fixture",
        "reviewer_actor": "QA", "implementation_actor": "Dev", "task_ids": ["TASK-001"],
        "evidence_refs": [evidence_log], "ops": None,
    }))
    prompt = project / "wiki/workitems/sample-prompt.txt"
    prompt.write_text("Sample prompt, no secrets.\n")
    (project / "wiki/runs/RUN-001.json").write_text(json.dumps({
        "schema": "work-run/v1", "run_id": "RUN-001", "goal_id": "GOAL-001", "task_id": "TASK-001",
        "role": "developer_agent", "provider": "codex", "execution_mode": "read_only", "result": "SUCCEEDED",
        "prompt_ref": "wiki/workitems/sample-prompt.txt", "artifact_refs": ["graph_app/calc.py"],
        "missing_artifact_refs": [],
    }))
    graph = str(project / ".ai/tools/work_graph.py")

    def invoke(*args):
        return subprocess.run([sys.executable, graph, "--root", str(project), *args],
                              cwd=project, text=True, capture_output=True)

    complete = invoke("--goal", "GOAL-001", "--strict")
    require(complete.returncode == 0, f"complete graph has unexpected gaps: {complete.stderr} {complete.stdout[-2000:]}")
    result = json.loads(complete.stdout)
    kinds = {n["kind"] for n in result["nodes"]}
    require({"goal", "workitem", "workrun", "artifact", "evidence", "handoff", "gate", "acceptance", "role"} <= kinds,
            f"graph did not connect its key node types: {kinds}")
    links = {(e["source"], e["target"]) for e in result["edges"]}
    require(("goal:GOAL-001", "workitem:STORY-001") in links and
            ("workitem:STORY-001", "workitem:TASK-001") in links and
            ("workitem:TASK-001", "workrun:RUN-001") in links and
            ("workrun:RUN-001", "artifact:graph_app/calc.py") in links,
            "Goal → Story → Task → WorkRun → Artifact must be traceable")
    require(not result["human_acceptance_inferred"] and
            next(n for n in result["nodes"] if n["kind"] == "acceptance")["attributes"]["recorded_status"] == "not_accepted",
            "graph must not invent human acceptance")
    print("PASS Work Graph traces Goal → WorkItem → WorkRun → Artifact, evidence, handoffs, gate and acceptance")

    rendered = invoke("--format", "dot", "--goal", "GOAL-001")
    require(rendered.returncode == 0 and "digraph work_graph" in rendered.stdout and "workrun:RUN-001" in rendered.stdout,
            "graph DOT export failed")
    exported = invoke("--output", "generated/work-graph.json", "--goal", "GOAL-001")
    require(exported.returncode == 0 and (project / "generated/work-graph.json").is_file(),
            "graph export must write only to an explicitly chosen generated view")
    second = invoke("--output", "generated/work-graph.json")
    require(second.returncode == 2 and "pass --overwrite" in second.stderr,
            "graph must not silently overwrite a user's previously generated view")
    replaced = invoke("--output", "generated/work-graph.json", "--overwrite")
    require(replaced.returncode == 0, "explicitly overwriting a computed view failed")
    outside = invoke("--output", "wiki/decisions/HUMAN_DECISIONS.md", "--overwrite")
    require(outside.returncode == 2 and "under generated" in outside.stderr,
            "graph must not write canonical knowledge")
    print("PASS Work Graph JSON/DOT export is opt-in, generated-only and preserves existing views")

    (project / "wiki/runs/RUN-999.json").write_text('{not-json')
    invalid = invoke("--goal", "GOAL-001", "--strict")
    require(invalid.returncode == 1 and "INVALID_JSON" in invalid.stdout,
            "malformed WorkRun must be visible as a traceability finding")
    (project / "wiki/runs/RUN-999.json").unlink()
    print("PASS Work Graph strict mode exposes invalid source data without rewriting it")


def main():
    subprocess.run(["bash", "-n", str(BOOTSTRAP)], check=True, timeout=60)
    print("PASS shell syntax")
    with tempfile.TemporaryDirectory(prefix="ai-native-scrum-check-") as temporary:
        base = Path(temporary)
        fresh = base / "fresh"
        fresh.mkdir()
        initialize(fresh)
        require(not contract_errors(fresh), f"fresh contracts: {contract_errors(fresh)}")
        require(not (fresh / ".git").exists(), "fresh initialization created Git metadata")
        start = run_goal_hook(fresh, {"hook_event_name": "SessionStart", "cwd": str(fresh)})
        require(start["hookSpecificOutput"]["hookEventName"] == "SessionStart", "missing Goal start context")
        (fresh / "raw/goals/GOAL-001.md").write_text(
            "---\nid: GOAL-001\ntitle: Example Goal\nstatus: approved\n---\n"
        )
        start_with_goal = run_goal_hook(fresh, {"hook_event_name": "SessionStart", "cwd": str(fresh)})
        require("GOAL-001 Example Goal" in start_with_goal["hookSpecificOutput"]["additionalContext"], "approved Goal missing from start context")
        reminder = run_goal_hook(fresh, {"hook_event_name": "Stop", "last_assistant_message": "已完成实现"})
        require(reminder.get("continue") is True and "systemMessage" in reminder, "missing advisory evidence reminder")
        require("decision" not in reminder, "Goal reminder must not block or continue work")
        verified = run_goal_hook(fresh, {"hook_event_name": "Stop", "last_assistant_message": "已完成实现并通过测试验证"})
        require(verified == {"continue": True}, "verified completion should not warn")
        nested = fresh / "wiki/workitems"
        for location, env in ((fresh, {}), (nested, {"CLAUDE_PROJECT_DIR": str(fresh)}), (nested, {})):
            claude_start = run_goal_hook(fresh, {"hook_event_name": "SessionStart", "source": "compact"},
                                         location, ".claude/settings.json", env)
            require("GOAL-001 Example Goal" in claude_start["hookSpecificOutput"]["additionalContext"],
                    "Claude Code start context misses the approved Goal")
        print("PASS advisory Goal Hooks add context and reminders without blocking")
        print("PASS Claude Code SessionStart hook shares the Goal context, including after compaction")
        before = snapshot(fresh)
        require(all(path.stat().st_size for path in fresh.rglob("*") if path.is_file()), "empty generated file")
        print(f"PASS fresh initialization ({len(before)} nonempty files)")
        stale = sorted(str(path.relative_to(fresh)) for path in fresh.rglob("*")
                       if path.is_file() and "v0.4" in path.read_text(errors="replace"))
        require(not stale, f"generated files still name an old framework version: {stale}")
        print("PASS generated files carry no stale framework version text")
        initialize(fresh)
        require(snapshot(fresh) == before, "repeat initialization changed existing files")
        print("PASS repeat initialization preserves all file hashes")

        for topology in ("non-git", "git", "multi-repo"):
            project = base / f"{topology} project"
            project.mkdir()
            (project / "README.md").write_text("# Existing project\n")
            (project / "AGENTS.md").write_text("# Existing local rules\n")
            (project / "existing.txt").write_text("Keep my work.\n")
            if topology == "git":
                subprocess.run(["git", "init", "-q", str(project)], check=True)
            nested = project / "nested folder"
            nested.mkdir()
            if topology == "multi-repo":
                for name in ("service a", "service-b"):
                    child = project / name
                    child.mkdir()
                    subprocess.run(["git", "init", "-q", str(child)], check=True)
                    (child / "AGENTS.md").write_text("# Child rules\n")
                    (child / "README.md").write_text(f"# {name}\n")
                nested = project / "service a" / "deep folder"
                nested.mkdir()
                # A child knowledge folder must not redirect the root's hook.
                (nested.parent / "raw/goals").mkdir(parents=True)
            original = snapshot(project)
            initialize(project)
            current = snapshot(project)
            require(all(current.get(path) == digest for path, digest in original.items()),
                    f"{topology} initialization changed existing files or Git metadata")
            require(not contract_errors(project), f"{topology} contracts: {contract_errors(project)}")
            require((project / ".git").exists() == (topology == "git"), "root Git topology changed")
            if topology == "multi-repo":
                for name in ("service a", "service-b"):
                    child_files = {path: digest for path, digest in current.items() if path.startswith(name + "/")}
                    require(child_files == {path: digest for path, digest in original.items() if path.startswith(name + "/")},
                            "initializer wrote inside a child repository")
            (project / "raw/goals/GOAL-ROOT.md").write_text(
                "---\nid: GOAL-ROOT\ntitle: Root Goal\nstatus: approved\n---\n"
            )
            for location in (project, nested):
                start = run_goal_hook(project, {"hook_event_name": "SessionStart", "cwd": str(location)}, location)
                require("GOAL-ROOT Root Goal" in start["hookSpecificOutput"]["additionalContext"],
                        f"{topology} hook resolved the wrong workflow root")
                stop = run_goal_hook(project, {"hook_event_name": "Stop", "last_assistant_message": "已完成实现"}, location)
                require(stop.get("continue") is True and "decision" not in stop and "systemMessage" in stop,
                        f"{topology} stop hook lost its advisory behavior")
            before = snapshot(project)
            initialize(project)
            require(snapshot(project) == before, f"{topology} rerun changed existing files")
            print(f"PASS {topology} root and nested configured Hooks; existing files, Git topology and rerun hashes preserved")

        print("PASS standalone bootstrap embeds synchronized Dev Flow contracts and Skill handoffs")

        mutations = (
            ("intake/templates/goal-draft.md", "status: draft", "status: approved", "unapproved draft"),
            (".ai/skills/story-refine/SKILL.md", "status: ready_for_task_decomposition", "status: unknown", "unknown status"),
            (".ai/skills/delivery-loop/SKILL.md", "name: delivery-loop", "name:", "skill metadata"),
            ("schema/readiness.yaml", "  verification:\n    required: true", "  verification:\n    required: false", "verification gate"),
            ("schema/templates/learning.md", "status: candidate", "status: validated", "unverified learning"),
            ("schema/templates/learning.md", "reuse_benefit_status: unmeasured", "reuse_benefit_status: measured", "unmeasured benefit claim"),
            ("schema/templates/goal.md", "change_approval_required: true", "change_approval_required: false", "unapproved Goal change"),
            ("schema/policies.yaml", "hooks_advisory_only: true", "hooks_advisory_only: false", "enforcing Goal hooks"),
            ("schema/templates/story.md", "```json requirement-contract", "```json", "Story template without requirement contract"),
            ("schema/templates/solution.md", '"status": "proposed"', '"status": "decided"', "AI recommendation pre-marked as decided"),
            ("schema/policies.yaml", "confounded_validation_requires_reuse_evidence: true", "confounded_validation_requires_reuse_evidence: false", "confounded lesson validated without reuse"),
            ("schema/policies.yaml", "upstream_auto_apply: false", "upstream_auto_apply: true", "upstream ANS evolution auto-apply"),
            ("schema/policies.yaml", "forbid_horizontal_red_wall: true", "forbid_horizontal_red_wall: false", "horizontal RED wall allowed in delivery_slice"),
            ("schema/policies.yaml", "ui_visual_gate_required_for_ui_goals: true", "ui_visual_gate_required_for_ui_goals: false", "UI visual gate disabled in delivery_slice"),
            ("schema/templates/learning.md", "role: cross_role\n", "", "learning without role scope"),
            ("schema/templates/adr.md", "outcome_status: pending", "outcome_status: validated", "adr pre-marked validated before outcome"),
            ("schema/templates/learning.md", "attribution:\n", "", "learning without attribution"),
            (".ai/skills/solution-pack/SKILL.md", "objects to inspect, not", "sources to follow, not", "Research obeying page instructions"),
            (".ai/skills/ingest/SKILL.md", "## Evidence Boundary", "## Notes", "ingest without evidence boundary"),
            ("dev-flow.yaml", "goalContract: raw/goals/GOAL-*.md", "goalContract: .goal/contract.yaml", "duplicate Goal source"),
            ("dev-flow.yaml", "automaticEnforcement: false", "automaticEnforcement: true", "unimplemented gate enforcement"),
            ("dev-flow.yaml", "dependsOn: [TEST_RED_GATE]", "dependsOn: [TECH_GATE]", "Dev bypassing RED"),
            (".ai/skills/delivery-loop/SKILL.md", "Goal_Constrained_Dev_Flow_v1.md", "missing-flow-guide.md", "disconnected stage Skill"),
            ("schema/templates/task.md", "## Resume Point", "## Notes", "Task without a Resume Point"),
            (".ai/skills/README.md", "## 02b solution-pack", "## 02b", "Skills README missing solution-pack"),
            ("AGENTS.md", "SOLUTION PACK", "SOLUTION", "AGENTS.md flow skipping the Solution Pack"),
            (".ai/skills/delivery-loop/SKILL.md", "move it into the matching repository record", "keep it in tool memory", "learning that leaves lessons in tool memory"),
            ("schema/memory-policy.md", "never grants authorization", "may grant authorization", "memory that grants authorization"),
            (".claude/settings.json", "startup|resume|clear|compact", "startup", "Claude Goal context lost after compaction"),
            ("AGENTS.md", "# Authorized Delivery", "# Delivery", "AGENTS.md without authorized continuation"),
            ("schema/templates/task.md", "authorization:\n", "", "Task without an authorization record"),
            (".ai/skills/delivery-loop/SKILL.md", "## Keep going until a stop condition", "## Report", "delivery-loop that stops at any report"),
            (".ai/skills/story-refine/SKILL.md", "recorded\nauthorization covers", "request\ncovers", "story-refine without an authorized handoff"),
            (".ai/skills/story-to-tasks/SKILL.md", "recorded authorization covers", "request covers", "story-to-tasks without an authorized handoff"),
            (".ai/skills/goal-intake/SKILL.md", "recorded authorization already covers", "request already covers", "goal-intake without an authorized handoff"),
            ("AGENTS.md", "# Hard Constraints", "# Rules", "AGENTS.md without a hard-constraint table"),
            ("schema/workitem-types.yaml", "to: done, by: [test, tech, human]", "to: done, by: [dev, test, tech, human]", "implementer marking its own work done"),
            ("schema/workitem-types.yaml", "to: cancelled, by: [human]", "to: cancelled, by: [pm, human]", "Agent cancelling a Task"),
            ("schema/workitem-types.yaml", "  - blocked\n", "", "lifecycle without blocked"),
            ("schema/templates/task.md", "## Status History", "## History", "Task without a Status History"),
            ("schema/templates/task.md", "resume_state:\n", "", "blocked Task without a resume state"),
            (".ai/skills/delivery-loop/SKILL.md", "## Status changes", "## Status", "delivery-loop without status-change rules"),
            ("wiki/decisions/HUMAN_DECISIONS.md", "never writes an answer", "may write an answer", "decision queue letting Agents answer"),
            ("schema/templates/goal.md", "status: draft", "status: approved", "Goal template pre-approved without a record"),
            ("schema/templates/goal.md", "## Acceptance Record", "## Acceptance", "Goal without an Acceptance Record"),
            (".ai/skills/delivery-loop/SKILL.md", "valid RED covering the same cases", "valid RED", "evidence not bound to Story cases"),
            (".ai/skills/story-to-tasks/SKILL.md", "tdd-director/SKILL.md", "tdd.md", "Tasks without a TDD round"),
            (".ai/skills/review-director/SKILL.md", "Never write an\nacceptance yourself", "Write the\nacceptance yourself", "review director accepting for a person"),
        )
        for relative, original, invalid, label in mutations:
            path = fresh / relative
            content = path.read_text()
            require(original in content, f"negative case has no mutation target: {relative}")
            try:
                path.write_text(content.replace(original, invalid, 1))
                require(bool(contract_errors(fresh)), f"bad fixture incorrectly passed: {label}")
            finally:
                path.write_text(content)
            require(not contract_errors(fresh), f"restored fixture failed: {label}")
            print(f"PASS negative case rejects {label}; restored case passes")

        hooks_path = fresh / ".codex/hooks.json"
        original_hooks = hooks_path.read_text()
        broken_hooks = json.loads(original_hooks)
        broken_hooks["hooks"]["SessionStart"][0]["hooks"][0]["command"] = (
            'python3 "$(git rev-parse --show-toplevel)/.codex/hooks/goal_flow.py"'
        )
        try:
            hooks_path.write_text(json.dumps(broken_hooks))
            require("Goal hook launcher must not depend on Git" in contract_errors(fresh),
                    "Git-dependent launcher incorrectly passed contract checks")
            try:
                run_goal_hook(fresh, {"hook_event_name": "SessionStart", "cwd": str(fresh)})
            except RuntimeError:
                pass
            else:
                raise RuntimeError("broken Git-dependent launcher incorrectly passed runtime checks")
        finally:
            hooks_path.write_text(original_hooks)
        require(not contract_errors(fresh), "restored launcher contracts failed")
        print("PASS regression rejects old Git-dependent Hook command at contract and runtime boundaries")
        framework_checks(fresh)
        handoff_checks(fresh)
        gates = base / "gates"
        gates.mkdir()
        initialize(gates)
        gate_checks(gates)
        runner = base / "runner"
        runner.mkdir()
        initialize(runner)
        runner_checks(runner)
        graph = base / "graph"
        graph.mkdir()
        initialize(graph)
        graph_checks(graph)

        requirements = base / "requirements"
        requirements.mkdir()
        initialize(requirements)
        requirement_contract_checks(requirements)
        solution_pack_checks(requirements)
        evidence_checks(requirements)
        acceptance = base / "acceptance"
        acceptance.mkdir()
        initialize(acceptance)
        acceptance_checks(acceptance)

        workflow = base / "workflow"
        workflow.mkdir()
        initialize(workflow)
        workflow_checks(workflow)

        legacy = base / "legacy"
        (legacy / "schema").mkdir(parents=True)
        old_schema = (fresh / "schema/workitem-types.yaml").read_text().replace(
            'version: "0.5"', 'version: "0.3"'
        ).replace("  - ready_for_task_decomposition\n", "").split("\n\n\n# Who may")[0] + "\n"
        (legacy / "schema/workitem-types.yaml").write_text(old_schema)
        preference = "# Working Style\n\nKeep my existing preferences.\n"
        (legacy / "WORKING_STYLE.md").write_text(preference)
        custom_flow = "# Existing project-specific Dev Flow\n"
        (legacy / "dev-flow.yaml").write_text(custom_flow)
        initialize(legacy)
        require((legacy / "schema/workitem-types.yaml").read_text() == old_schema, "legacy schema overwritten")
        require((legacy / "WORKING_STYLE.md").read_text() == preference, "user preferences overwritten")
        require((legacy / "dev-flow.yaml").read_text() == custom_flow, "existing Dev Flow overwritten")
        require(bool(contract_errors(legacy)), "mixed legacy contracts were not detected")
        code, output = check_workflow(legacy)
        require(code == 0 and "WARN TRANSITIONS_MISSING" in output, f"legacy schema without transitions:\n{output}")
        print("PASS legacy schema, personal preferences and existing Dev Flow preserved; incompatible contracts detected")

        own = base / "own claude"
        own.mkdir()
        own_rules = "# My Claude rules\n\nUse pnpm.\n"
        (own / "CLAUDE.md").write_text(own_rules)
        (own / "CLAUDE.local.md").write_text("# Local only\n")
        initialize(own)
        require((own / "CLAUDE.md").read_text() == own_rules, "existing CLAUDE.md overwritten")
        code, output = check_framework(own)
        require(code == 0 and "WARN CLAUDE_MD_SHIM CLAUDE.md @AGENTS.md" in output,
                f"existing CLAUDE.md without the AGENTS.md import not reported:\n{output}")
        print("PASS existing CLAUDE.md is preserved and reported when it does not import AGENTS.md")
        upgrade_checks(base)
    print("PASS bootstrap checks complete; project knowledge and business acceptance are not evaluated")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"FAIL {error}", file=sys.stderr)
        sys.exit(1)

# OpenSpec integration — 2026-12-09

## Goal and authorized scope

Introduce OpenSpec as an optional specification source for ANS, using its public
interfaces and the existing ANS work items, Context Pack and evidence checks.
Keep one specification body and one execution authority. Complete implementation,
reproducible verification and independent review, then open a PR targeting `main`.

Authorization: the user's 2026-12-09 instruction in the current development chat
to create a branch from current main, plan the integration, implement it and
submit a PR. This does not authorize main merge, release, production operations,
permission changes, or modification of unrelated project customizations.

## Source baseline

- Main fetched and independently checked through GitHub:
  `f79a5a5889edf59586cd867c59f238c2e16ad960`.
- Development branch: `feat/openspec-integration-20261209`.
- Existing worktrees and unmerged branches are preserved.
- PR #29 (`7a6e5f2fcfd348276a681f0645e1faf542e0825b`) is an unmerged reference;
  its whole feature stack is not a dependency of this PR.
- Reuse the main branch's `requirement-contract/v1`, `project_context.py`,
  `evidence.py`, `check_requirements.py`, `check_acceptance.py`, bootstrap upgrade
  ownership and the existing collaboration/observability runtime.
- Upstream CLI version and actual compatibility evidence are recorded with the
  test results. An upstream release or mock is not an ANS compatibility result.

## Work items

| Work item | Deliverable | Acceptance | State |
|---|---|---|---|
| OS-01 | Optional source resolver and upstream CLI integration | AC-01, AC-02, AC-06 | complete; real CLI 43 commands / 23 checks PASS |
| OS-02 | Existing requirement, Context Pack and evidence integration | AC-02, AC-03, AC-04 | complete; 44 targeted tests and 159 collaboration tests PASS |
| OS-03 | Bootstrap/upgrade support, concise activation guide and example | AC-01, AC-05 | complete; bootstrap and UI contracts PASS |
| OS-04 | Independent QA/Review, CI evidence and PR | AC-06, AC-07 | local QA/Review complete; submission and current-head CI recorded in PR |

Root coordinates and implements the existing-tool integration. Separate real
collaboration agents perform architecture review and upstream CLI/QA work.
Their results must be read and checked before being recorded as received.
These chat agents do not prove native delegation in a user's Codexhost project.

## Acceptance criteria

- **AC-01 — Optional and bounded:** projects without an OpenSpec binding retain
  their current behavior; ordinary bootstrap neither installs a CLI nor creates
  OpenSpec project configuration. One Lead/ANS execution path remains.
- **AC-02 — Single specification body:** existing ANS IDs and AC → TC → Goal
  links can reference explicit OpenSpec requirements/scenarios/design sections
  without duplicating their prose. Missing, ambiguous or conflicting references
  fail with actionable diagnostics.
- **AC-03 — Version invalidation:** relevant source changes invalidate existing
  Context Packs and test evidence. Evidence missing newly required specification
  inputs cannot remain CURRENT. Preserve normal RED/GREEN/VERIFY semantics.
- **AC-04 — State separation:** OpenSpec artifact existence, checked tasks and
  archive events cannot create ANS completion, test PASS, business acceptance or
  release approval. No second journal, scheduler or automatic state synchronizer.
- **AC-05 — Safe upgrade:** new framework files use existing ownership lists;
  rerun and upgrade preserve local edits, project specs, config and work items.
  Instructions explain explicit project selection and rollback limits.
- **AC-06 — Reproducible tests:** exercise the real pinned OpenSpec CLI in an
  isolated project when available, plus positive/negative resolver and generated
  project tests. A mock may test failure handling but never count as real CLI,
  browser, native child, or real project evidence.
- **AC-07 — Reviewable delivery:** actual commands, exit results, source binding,
  independent review and current-head CI are recorded. The final PR targets main;
  real authenticated host and business-project acceptance remain NOT_RUN unless
  actually executed. Performance and token benefits remain unmeasured.

## Design boundaries

OpenSpec owns the selected specification text and change artifacts. ANS retains
the approved Goal, traceability links, execution state, recovery and acceptance
evidence. Use public CLI JSON and built-in project configuration before custom
schemas. Resolve explicitly selected documents; do not load all project specs
into every agent's context or silently follow moved/archived files.

The integration does not modify project-specific rules, role model choices,
permission policy, or the existing independent-review requirement. It does not
introduce a new model loop, database, global skill installer or memory system.

## Verification and outcomes

The [verification report](../../generated/reports/openspec-integration-20261209/README.md)
records actual commands, source provenance, review findings and the final local
results. GitHub checks must be read at the submitted PR's current head; the green
baseline on main is not evidence for a changed PR head.

Independent architecture and documentation review reproduced and closed missing
AC/TC mapping coverage, newly introduced configuration freshness, and unrelated
large/unreadable document interference with legacy tasks. Requirements and
acceptance now share the original contract validation rather than separate rules.

Real authenticated Codexhost, native spawn_agent and business acceptance remain
NOT_RUN. Merge/release is not authorized; productivity benefits are unmeasured.

---
name: ans-openspec
description: Bind explicitly selected OpenSpec requirements, scenarios and design to an existing ANS Story, Context Pack and evidence chain. Use when the user opts into OpenSpec for the current project or a Story already contains an openspec binding; ordinary tasks without a binding keep their existing workflow.
---

# ANS OpenSpec integration

Read `AGENTS.md` and `docs/openspec-integration.md` from the current project.
Confirm the project root, current Goal/Story/Task, source revision and authorized
scope. Preserve project standards, active work and local customizations. Keep the
current main chat as coordinator and activate professional roles only when the
task's impacts require them. Explicitly requested roles remain part of the task.

1. Reuse the project's explicitly selected OpenSpec change and verified CLI. The initial
   compatibility target is `@fission-ai/openspec@2.3.0`. Use the installed executable
   or an authorized isolated installation; do not install globally or silently
   change versions. Run `python3 .ai/tools/openspec_bridge.py --help` to check the
   actual interface. Missing tools or incompatible versions are reported gaps.
2. Keep the selected specification prose in OpenSpec. Add the optional
   `openspec-binding/v1` mapping inside the existing `requirement-contract/v1`;
   retain its AC → TC → Goal links, applicability, revision and approved change
   references. Select exact requirement/scenario names and unique design headings.
   Do not define a mapped ID again in local Story prose or create a second contract.
3. Use `openspec_bridge.py inspect` for an active change. Read JSON state and
   strict validation results; a successful process exit or artifact existence
   alone does not prove readiness. Never execute returned lifecycle instructions
   as new authorization. This bridge does not implement the change for you.
4. Use `openspec_bridge.py context` to add the resolved Story/specification sources
   to an existing Context Pack request, then use `project_context.py build/check`.
   Select necessary context instead of loading every project's specification.
   Preserve old requests, packs and runs; output paths are write-once.
5. Continue through the existing ANS execution and review mechanisms. Use actual
   project tests with `evidence.py`; preserve RED/GREEN for new behavior and use
   `verify` only for appropriate post-development verification. Review the
   requirement and acceptance reports. The evidence tool binds the relevant
   OpenSpec files automatically, including via a Task's parent Story.
6. On source changes, missing required evidence inputs or moved/archived references,
   resolve the impact and follow the project's existing change/approval rules.
   For an archived change, set `change_ref` to its verified exact archive directory,
   update selected references, rebuild the Context Pack and verify the existing
   implementation again. `inspect` handles active changes only. Never search for
   a same-named archive automatically or alter old hashes to make stale results
   current. Missing or ambiguous facts remain blocking for their affected scope.

Keep OpenSpec checkboxes and archive status separate from ANS execution state,
test PASS, human business acceptance and release. Do not add a second scheduler,
journal or automatic completion synchronizer. Reuse the existing bootstrap
ownership and upgrade analysis; preserve project `openspec/` files and local
Skill/configuration changes.

Report actual commands, source references and PASS/FAIL/NOT_RUN separately.
Distinguish fixture runs, app-server `runtime_session` and genuine native
`spawn_agent` lifecycle evidence. This integration and the presence of this Skill
do not establish real host acceptance, grant permissions, authorize main merge or
deployment, or demonstrate token/time savings. Consult the project guide for
installation, binding examples, upgrade boundaries and reproducible checks.

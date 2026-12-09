"""Selected OpenSpec source resolution and evidence binding; no native host claim."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from openspec_binding import (
    OpenSpecBindingError, evidence_inputs, load_story_contract, resolve_binding,
)
from project_context import MAX_BYTES


CHANGE = "openspec/changes/add-report-form"
SPEC = CHANGE + "/specs/reports/spec.md"
STORY = "wiki/workitems/STORY-001.md"
SPEC_TEXT = """## ADDED Requirements

### Requirement: Create a report
The system SHALL create a report after a valid form submission.

#### Scenario: Valid submission
- WHEN the name is unique
- THEN the new report appears in the list

#### Scenario: Rejected submission
- WHEN a duplicate name is submitted
- THEN input is preserved and an error is shown

### Requirement: Retain filters
The system SHALL keep the active filter after form submission.

#### Scenario: Valid submission
- WHEN the report is created
- THEN the filter remains selected
"""


class OpenSpecBindingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.put(SPEC, SPEC_TEXT)
        self.put(CHANGE + "/design.md", "# Design\n\n## Decisions\nReuse the existing modal form.\n")
        self.put(CHANGE + "/proposal.md", "## Why\nAdd the form to the existing report list.\n")
        self.put(CHANGE + "/tasks.md", "## Implementation\n- [ ] 1.1 Add report form\n")
        self.put("openspec/config.yaml", "schema: spec-driven\n")
        self.put(CHANGE + "/.openspec.yaml", "schema: spec-driven\ncreated: 2026-12-09\n")
        self.contract = {
            "contract": "requirement-contract/v1", "revision": 1,
            "openspec": {
                "schema": "openspec-binding/v1", "change": "add-report-form",
                "context_refs": [CHANGE + "/proposal.md"],
                "items": {
                    "AC-01": {"ref": SPEC, "requirement": "Create a report"},
                    "TC-P-01": {"ref": SPEC, "requirement": "Create a report", "scenario": "Valid submission"},
                    "TC-N-01": {"ref": SPEC, "requirement": "Create a report", "scenario": "Rejected submission"},
                    "ARCH-01": {"ref": CHANGE + "/design.md", "heading": "Decisions"},
                },
            },
        }
        self.story(self.contract)
        self.put("wiki/workitems/TASK-001.md", "---\nid: TASK-001\nparent_story: STORY-001\nstatus: ready\n---\n")

    def put(self, ref, text):
        path = self.root / ref
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def story(self, contract, ref=STORY):
        return self.put(ref, "---\nid: STORY-001\nstatus: refining\n---\n\n"
                        "```json requirement-contract\n" + json.dumps(contract) + "\n```\n")

    def resolve(self, contract=None):
        return resolve_binding(self.root, self.contract if contract is None else contract)

    def fails(self, code, contract=None):
        with self.assertRaises(OpenSpecBindingError) as caught:
            self.resolve(contract)
        self.assertEqual(caught.exception.code, code)
        return str(caught.exception)

    def test_legacy_is_disabled_without_filesystem_requirements(self):
        result = resolve_binding(self.root / "absent-project", {"contract": "requirement-contract/v1"})
        self.assertEqual(result, {"enabled": False, "change": None, "change_ref": None,
                                  "item_ids": [], "case_ids": [], "source_refs": []})

    def test_selected_sources_are_unique_sorted_and_read_only(self):
        before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob("*") if p.is_file()}
        result = self.resolve()
        self.assertTrue(result["enabled"])
        self.assertEqual(result["case_ids"], ["TC-N-01", "TC-P-01"])
        self.assertEqual(result["source_refs"], sorted([
            SPEC, CHANGE + "/design.md", CHANGE + "/proposal.md", CHANGE + "/.openspec.yaml", "openspec/config.yaml",
        ]))
        self.assertNotIn("text", result)
        after = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_same_scenario_title_is_scoped_to_its_requirement(self):
        # The fixture has the same Scenario title under two Requirements.
        self.assertIn("TC-P-01", self.resolve()["case_ids"])
        self.contract["openspec"]["items"]["TC-P-01"]["requirement"] = "Retain filters"
        self.assertIn("TC-P-01", self.resolve()["case_ids"])
        self.contract["openspec"]["items"]["TC-P-01"]["scenario"] = "Rejected submission"
        self.fails("OPENSPEC_MISSING_SCENARIO")

    def test_duplicate_requirement_or_scenario_is_rejected(self):
        self.put(SPEC, SPEC_TEXT + "\n### Requirement: Create a report\nAnother definition.\n")
        self.fails("OPENSPEC_AMBIGUOUS_REQUIREMENT")
        self.put(SPEC, SPEC_TEXT.replace("#### Scenario: Valid submission", "#### Scenario: Valid submission\nFirst.\n\n#### Scenario: Valid submission", 1))
        self.fails("OPENSPEC_AMBIGUOUS_SCENARIO")

    def test_fenced_and_commented_headings_cannot_satisfy_a_binding(self):
        self.put(SPEC, "```md\n" + SPEC_TEXT + "```\n<!--\n" + SPEC_TEXT + "-->\n")
        self.fails("OPENSPEC_MISSING_REQUIREMENT")

    def test_empty_scenario_and_ambiguous_design_are_rejected(self):
        self.put(SPEC, SPEC_TEXT.replace("- WHEN a duplicate name is submitted\n- THEN input is preserved and an error is shown", ""))
        self.fails("OPENSPEC_EMPTY_SECTION")
        self.put(SPEC, SPEC_TEXT)
        self.put(CHANGE + "/design.md", "## Decisions\nFirst.\n## Decisions\nSecond.\n")
        self.fails("OPENSPEC_AMBIGUOUS_HEADING")

    def test_binding_requires_explicit_valid_schema_and_nonempty_selection(self):
        for value, code in [
            (None, "OPENSPEC_BINDING_FIELDS"),
            ({}, "OPENSPEC_BINDING_FIELDS"),
            ({**self.contract["openspec"], "schema": "openspec-binding/v99"}, "OPENSPEC_BINDING_SCHEMA"),
            ({**self.contract["openspec"], "items": {}}, "OPENSPEC_ITEMS_REQUIRED"),
            ({**self.contract["openspec"], "approved": True}, "OPENSPEC_BINDING_FIELDS"),
        ]:
            with self.subTest(value=value):
                self.fails(code, {"contract": "requirement-contract/v1", "openspec": value})

    def test_case_and_acceptance_selectors_cannot_use_generic_headings(self):
        for item_id in ("AC-01", "TC-P-01"):
            contract = copy.deepcopy(self.contract)
            contract["openspec"]["items"][item_id] = {"ref": SPEC, "heading": "Requirement: Create a report"}
            self.fails("OPENSPEC_ITEM_FIELDS", contract)
        contract = copy.deepcopy(self.contract)
        contract["openspec"]["items"]["AC-01"]["approved"] = True
        self.fails("OPENSPEC_ITEM_FIELDS", contract)

    def test_baseline_spec_is_allowed_but_other_changes_are_not(self):
        baseline = "openspec/specs/reports/spec.md"
        self.put(baseline, SPEC_TEXT)
        self.contract["openspec"]["items"]["AC-01"]["ref"] = baseline
        self.assertIn(baseline, self.resolve()["source_refs"])
        self.contract["openspec"]["items"]["AC-01"]["ref"] = "openspec/changes/another-change/specs/reports/spec.md"
        self.fails("OPENSPEC_ITEM_SCOPE")

    def test_archived_change_is_not_automatically_relocated(self):
        archived = self.root / "openspec/changes/archive/2026-12-09-add-report-form"
        archived.parent.mkdir(parents=True)
        (self.root / CHANGE).rename(archived)
        self.fails("OPENSPEC_CHANGE_NOT_ACTIVE")

    def test_archive_needs_explicit_rebinding_and_changes_required_inputs(self):
        previous = evidence_inputs(self.root, "TASK-001", ["STORY-001#TC-P-01"])
        archive_ref = "openspec/changes/archive/2026-12-09-add-report-form"
        archived = self.root / archive_ref
        archived.parent.mkdir(parents=True)
        (self.root / CHANGE).rename(archived)
        with self.assertRaisesRegex(OpenSpecBindingError, "OPENSPEC_CHANGE_NOT_ACTIVE"):
            evidence_inputs(self.root, "TASK-001", ["STORY-001#TC-P-01"])
        # Rebinding is explicit: both the selected directory and each reference
        # change in the Story contract. The resolver never edits either one.
        self.contract = json.loads(json.dumps(self.contract).replace(CHANGE, archive_ref))
        self.contract["openspec"]["change_ref"] = archive_ref
        self.story(self.contract)
        current = evidence_inputs(self.root, "TASK-001", ["STORY-001#TC-P-01"])
        self.assertEqual(self.resolve()["change_ref"], archive_ref)
        self.assertIn(archive_ref + "/.openspec.yaml", current)
        self.assertIn(archive_ref + "/specs/reports/spec.md", set(current) - set(previous))
        self.assertNotIn(SPEC, current)

    def test_explicit_active_binding_is_valid(self):
        self.contract["openspec"]["change_ref"] = CHANGE
        self.assertEqual(self.resolve()["change_ref"], CHANGE)

    def test_archive_date_and_change_identity_are_exact(self):
        for ref, code in [
            (None, "OPENSPEC_CHANGE_REF"),
            ("openspec/changes/other-change", "OPENSPEC_CHANGE_REF"),
            ("openspec/changes/archive/2026-12-09-other-change", "OPENSPEC_CHANGE_REF"),
            ("openspec/changes/archive/2026-12-09-add-report-form-extra", "OPENSPEC_CHANGE_REF"),
            ("openspec/changes/archive/2026-2-09-add-report-form", "OPENSPEC_CHANGE_REF"),
            ("openspec/changes/archive/2026-02-30-add-report-form", "OPENSPEC_ARCHIVE_DATE"),
            ("openspec/changes/archive/2026-13-01-add-report-form", "OPENSPEC_ARCHIVE_DATE"),
            ("openspec/changes/archive/0000-01-01-add-report-form", "OPENSPEC_ARCHIVE_DATE"),
        ]:
            with self.subTest(ref=ref):
                contract = copy.deepcopy(self.contract)
                contract["openspec"]["change_ref"] = ref
                self.fails(code, contract)

    def test_explicit_project_context_is_allowed_but_other_changes_are_rejected(self):
        self.put("docs/api-standard.md", "Project API standard.\n")
        self.contract["openspec"]["context_refs"] = ["docs/api-standard.md"]
        self.assertIn("docs/api-standard.md", self.resolve()["source_refs"])
        other = "openspec/changes/other-change/design.md"
        self.put(other, "## Decisions\nOther change.\n")
        self.contract["openspec"]["context_refs"] = [other]
        self.fails("OPENSPEC_CONTEXT_SCOPE")

    def test_archive_container_cannot_be_claimed_as_an_active_change(self):
        archived = "openspec/changes/archive/2026-12-09-old/specs/reports/spec.md"
        self.put(archived, SPEC_TEXT)
        contract = {"openspec": {"schema": "openspec-binding/v1", "change": "archive", "items": {
            "AC-01": {"ref": archived, "requirement": "Create a report"},
        }}}
        self.fails("OPENSPEC_CHANGE_NOT_ACTIVE", contract)

    def test_checkbox_file_cannot_be_a_behavior_source(self):
        contract = copy.deepcopy(self.contract)
        contract["openspec"]["items"]["ARCH-01"] = {"ref": CHANGE + "/tasks.md", "heading": "Implementation"}
        self.fails("OPENSPEC_TASKS_NOT_BEHAVIOR", contract)
        self.contract["openspec"]["context_refs"].append(CHANGE + "/tasks.md")
        self.fails("OPENSPEC_TASKS_NOT_BEHAVIOR")

    def test_context_refs_use_context_pack_path_boundaries(self):
        for ref in ("../outside.md", ".env", "openspec/config.yaml/../config.yaml", "./openspec/config.yaml"):
            with self.subTest(ref=ref):
                contract = copy.deepcopy(self.contract)
                contract["openspec"]["context_refs"] = [ref]
                self.fails("OPENSPEC_SOURCE_PATH", contract)
        link = self.root / (CHANGE + "/linked.md")
        link.symlink_to(self.root / "openspec/config.yaml")
        self.contract["openspec"]["context_refs"] = [CHANGE + "/linked.md"]
        self.fails("OPENSPEC_SOURCE_PATH")

    def test_binding_does_not_echo_spec_content_in_errors(self):
        self.put(SPEC, "### Requirement: Unexpected\nprivate-fact-do-not-echo\n")
        message = self.fails("OPENSPEC_MISSING_REQUIREMENT")
        self.assertIn(SPEC, message)
        self.assertNotIn("private-fact", message)

    def test_evidence_adds_story_sources_from_cases_or_task_parent(self):
        expected = sorted([STORY, *self.resolve()["source_refs"]])
        self.assertEqual(evidence_inputs(self.root, "TASK-001", ["TASK-001#implementation"]), expected)
        self.assertEqual(evidence_inputs(self.root, "TASK-unlisted", ["STORY-001#TC-P-01"]), expected)
        self.assertEqual(evidence_inputs(self.root, "TASK-001", ["STORY-001#TC-P-01", "STORY-001#TC-N-01"]), expected)
        self.story({"contract": "requirement-contract/v1", "revision": 1})
        self.assertEqual(evidence_inputs(self.root, "TASK-001", ["STORY-001#TC-P-01"]), [])

    def test_new_config_is_an_additional_required_evidence_input(self):
        (self.root / "openspec/config.yaml").unlink()
        before = evidence_inputs(self.root, "TASK-001", ["STORY-001#TC-P-01"])
        self.put("openspec/config.yaml", "schema: spec-driven\nrules: {}\n")
        after = evidence_inputs(self.root, "TASK-001", ["STORY-001#TC-P-01"])
        self.assertEqual(set(after) - set(before), {"openspec/config.yaml"})

    def test_invalid_opt_in_contract_never_silently_disables_binding(self):
        self.put(STORY, '---\nid: STORY-001\n---\n```json requirement-contract\n{"openspec":\n```\n')
        with self.assertRaisesRegex(OpenSpecBindingError, "OPENSPEC_STORY_CONTRACT_JSON"):
            evidence_inputs(self.root, "TASK-001", ["STORY-001#TC-P-01"])

    def test_json_escaped_binding_key_cannot_skip_required_sources(self):
        text = (self.root / STORY).read_text().replace('"openspec"', '"\\u006fpenspec"')
        self.put(STORY, text)
        self.assertIn(SPEC, evidence_inputs(self.root, "TASK-001", ["STORY-001#TC-P-01"]))

    def test_load_story_contract_rejects_duplicates_and_wrong_version(self):
        self.assertEqual(load_story_contract(self.root, STORY), self.contract)
        original = (self.root / STORY).read_text()
        self.put(STORY, original + original)
        with self.assertRaisesRegex(OpenSpecBindingError, "OPENSPEC_STORY_CONTRACT_COUNT"):
            load_story_contract(self.root, STORY)
        self.story({"contract": "requirement-contract/v99"})
        with self.assertRaisesRegex(OpenSpecBindingError, "OPENSPEC_STORY_CONTRACT_VERSION"):
            load_story_contract(self.root, STORY)

    def test_ambiguous_story_id_is_rejected(self):
        self.story(self.contract, "wiki/workitems/second-copy.md")
        with self.assertRaisesRegex(OpenSpecBindingError, "OPENSPEC_WORKITEM_AMBIGUOUS"):
            evidence_inputs(self.root, "TASK-001", ["STORY-001#TC-P-01"])

    def test_unrelated_large_binary_and_symlink_notes_do_not_break_legacy_evidence(self):
        self.put("wiki/workitems/TASK-001.md", "---\nid: TASK-001\nstatus: ready\n---\n")
        self.assertEqual(evidence_inputs(self.root, "TASK-001", ["TASK-001#check"]), [])
        note = self.root / "wiki/workitems/ARCHIVE-NOTES.md"
        for kind in ("large", "binary", "symlink"):
            with self.subTest(kind=kind):
                if kind == "large":
                    note.write_bytes(b"a" * (MAX_BYTES + 1))
                elif kind == "binary":
                    note.write_bytes(b"\xff\xfeunrelated notes")
                else:
                    note.symlink_to(self.root / "openspec/config.yaml")
                try:
                    self.assertEqual(evidence_inputs(self.root, "TASK-001", ["TASK-001#check"]), [])
                finally:
                    note.unlink()

    def test_lookup_uses_frontmatter_when_filename_differs(self):
        (self.root / "wiki/workitems/TASK-001.md").rename(self.root / "wiki/workitems/current-task.md")
        (self.root / STORY).rename(self.root / "wiki/workitems/current-story.md")
        sources = evidence_inputs(self.root, "TASK-001", ["TASK-001#check"])
        self.assertIn("wiki/workitems/current-story.md", sources)
        self.assertIn(SPEC, sources)

    def test_matching_target_still_receives_strict_size_and_symlink_checks(self):
        target = self.root / "wiki/workitems/TASK-001.md"
        target.write_bytes(b"---\nid: TASK-001\n---\n" + b"a" * MAX_BYTES)
        with self.assertRaisesRegex(OpenSpecBindingError, "FILE_TOO_LARGE"):
            evidence_inputs(self.root, "TASK-001", ["TASK-001#check"])
        target.unlink()
        target.symlink_to(self.root / "openspec/config.yaml")
        with self.assertRaisesRegex(OpenSpecBindingError, "SYMLINK_REF"):
            evidence_inputs(self.root, "TASK-001", ["TASK-001#check"])


if __name__ == "__main__":
    unittest.main()

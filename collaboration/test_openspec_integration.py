"""Behavior tests against actual bootstrapped ANS tools, with isolated file fixtures.

These tests do not claim real OpenSpec CLI or authenticated Agent-host execution.
scripts/check_openspec_cli.py covers the real pinned CLI separately.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from openspec_fixture import setup_project, fixture_contract, write_story
from check_bootstrap import snapshot


class OpenSpecIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.TemporaryDirectory(prefix="ans-openspec-base-")
        cls.project = Path(cls.base.name)
        cls.refs = setup_project(cls.project)

    @classmethod
    def tearDownClass(cls):
        cls.base.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ans-openspec-case-")
        self.root = Path(self.temp.name) / "project with spaces"
        shutil.copytree(self.project, self.root)

    def tearDown(self):
        self.temp.cleanup()

    def tool(self, name, *args):
        result = subprocess.run([sys.executable, str(self.root / ".ai/tools" / name),
                                 "--root", str(self.root), *args], cwd=self.root,
                                capture_output=True, text=True, timeout=60)
        return result.returncode, result.stdout + result.stderr

    def record_verify(self, covers=None):
        code, text = self.tool("evidence.py", "run", "--task", "TASK-001", "--phase", "verify",
                              "--tests", self.refs["test_ref"], "--covers", *(covers or self.refs["covers"]),
                              "--inputs", *self.refs["inputs"], "--", *self.refs["test_command"])
        self.assertEqual(code, 0, text)
        paths = sorted((self.root / "raw/evidence/TASK-001").glob("*-verify.json"))
        return paths[-1], json.loads(paths[-1].read_text())

    def context(self, output="intake/bound-request.json"):
        return self.tool("openspec_bridge.py", "context", "--story", self.refs["story_ref"],
                         "--spec", self.refs["request_ref"], "--output", output)

    def test_external_body_passes_existing_requirements_without_copy(self):
        before = snapshot(self.root)
        code, text = self.tool("check_requirements.py", "--json")
        self.assertEqual(code, 0, text)
        self.assertEqual(json.loads(text)["stories"]["STORY-001"], "READY")
        self.assertEqual(snapshot(self.root), before, "report-only check wrote files")
        self.assertNotIn("## AC-01", (self.root / self.refs["story_ref"]).read_text())
        _, acceptance = self.tool("check_acceptance.py", "check")
        self.assertIn("GAP TC-P-01 MISSING", acceptance)
        self.assertNotIn("UNKNOWN_CASE", acceptance)

    def test_verify_binds_sources_and_acceptance_uses_external_cases(self):
        _, record = self.record_verify()
        inputs = {entry["path"] for entry in record["inputs"]}
        self.assertTrue({self.refs["story_ref"], self.refs["spec_ref"], "openspec/config.yaml",
                         self.refs["change_ref"] + "/.openspec.yaml"} <= inputs)
        self.assertNotIn(self.refs["change_ref"] + "/tasks.md", inputs)
        _, text = self.tool("evidence.py", "verify", "--task", "TASK-001")
        self.assertIn("TASK-001 CURRENT", text)
        code, text = self.tool("check_acceptance.py", "check")
        self.assertEqual(code, 0, text)
        self.assertIn("STORY-001#AC-01 COVERED", text)
        self.assertNotIn("UNKNOWN_CASE", text)
        self.assertIn("not acceptance", text)

    def test_each_bound_source_change_invalidates_evidence(self):
        self.record_verify()
        for ref in (self.refs["spec_ref"], self.refs["change_ref"] + "/design.md",
                    "openspec/config.yaml", self.refs["change_ref"] + "/.openspec.yaml"):
            with self.subTest(ref=ref):
                path = self.root / ref
                original = path.read_bytes()
                path.write_bytes(original + b"\nChanged source.\n")
                _, text = self.tool("evidence.py", "verify", "--task", "TASK-001")
                self.assertIn("TASK-001 STALE", text)
                _, acceptance = self.tool("check_acceptance.py", "check")
                self.assertIn("TC-P-01 STALE", acceptance)
                path.write_bytes(original)

    def test_preexisting_evidence_missing_external_input_is_not_current(self):
        path, record = self.record_verify()
        # Deliberately simulate an older incomplete record, never a live receipt.
        record["inputs"] = [item for item in record["inputs"] if item["path"] != self.refs["spec_ref"]]
        record.pop("openspec_inputs", None)
        path.write_text(json.dumps(record))
        _, text = self.tool("evidence.py", "verify", "--task", "TASK-001")
        self.assertIn("TASK-001 STALE", text)

    def test_new_config_file_invalidates_existing_evidence(self):
        config = self.root / "openspec/config.yaml"
        config.unlink()
        self.record_verify()
        config.write_text("schema: spec-driven\ncontext: New project requirement\n")
        _, text = self.tool("evidence.py", "verify", "--task", "TASK-001")
        self.assertIn("TASK-001 STALE", text)

    def test_task_covers_still_bind_parent_story(self):
        _, record = self.record_verify(covers=["TASK-001#existing-behavior"])
        self.assertIn(self.refs["spec_ref"], {entry["path"] for entry in record["inputs"]})
        task = self.root / self.refs["task_ref"]
        task.write_text(task.read_text().replace("parent_story: STORY-001", "parent_story:"))
        _, text = self.tool("evidence.py", "verify", "--task", "TASK-001")
        self.assertIn("TASK-001 STALE", text, "removing the source relationship cannot preserve CURRENT")

    def test_checked_tasks_do_not_manufacture_completion(self):
        path = self.root / (self.refs["change_ref"] + "/tasks.md")
        path.write_text(path.read_text().replace("[ ]", "[x]"))
        _, text = self.tool("check_acceptance.py", "check")
        self.assertIn("GAP TC-P-01 MISSING", text)
        self.assertFalse((self.root / "raw/evidence/TASK-001").exists())
        self.assertIn("status: in_progress", (self.root / self.refs["task_ref"]).read_text())
        self.record_verify()
        path.write_text(path.read_text().replace("[x]", "[ ]"))
        _, text = self.tool("evidence.py", "verify", "--task", "TASK-001")
        self.assertIn("TASK-001 CURRENT", text, "progress-only edits are not behavior changes")

    def test_archive_requires_explicit_rebinding_and_new_verification(self):
        self.record_verify()
        old_ref = self.refs["change_ref"]
        archived = "openspec/changes/archive/2026-12-09-" + self.refs["change"]
        (self.root / archived).parent.mkdir()
        shutil.move(str(self.root / old_ref), self.root / archived)
        code, text = self.tool("check_requirements.py")
        self.assertNotEqual(code, 0, text)
        self.assertIn("OPENSPEC_CHANGE_NOT_ACTIVE", text)
        _, text = self.tool("evidence.py", "verify", "--task", "TASK-001")
        self.assertIn("TASK-001 STALE", text)
        contract = fixture_contract()
        binding = contract["openspec"]
        binding["change_ref"] = archived
        binding["context_refs"] = [ref.replace(old_ref, archived) for ref in binding["context_refs"]]
        for selector in binding["items"].values():
            selector["ref"] = selector["ref"].replace(old_ref, archived)
        write_story(self.root, contract)
        code, text = self.tool("check_requirements.py")
        self.assertEqual(code, 0, text)
        _, text = self.tool("evidence.py", "verify", "--task", "TASK-001")
        self.assertIn("TASK-001 STALE", text)
        self.record_verify()
        _, text = self.tool("evidence.py", "verify", "--task", "TASK-001")
        self.assertIn("TASK-001 CURRENT", text)

    def test_duplicate_body_is_rejected_by_requirements_and_acceptance(self):
        self.record_verify()
        story = self.root / self.refs["story_ref"]
        story.write_text(story.read_text() + "\n## AC-01\nA conflicting second specification.\n")
        for name in ("check_requirements.py", "check_acceptance.py"):
            with self.subTest(tool=name):
                code, text = self.tool(name)
                self.assertNotEqual(code, 0, text)
                self.assertIn("OPENSPEC_DUPLICATE_ITEM", text)

    def test_invalid_binding_rejects_before_test_execution(self):
        contract = fixture_contract()
        contract["openspec"]["items"]["TC-P-01"]["scenario"] = "Unknown scenario"
        write_story(self.root, contract)
        code, text = self.tool("evidence.py", "run", "--task", "TASK-001", "--phase", "verify",
                              "--tests", self.refs["test_ref"], "--covers", *self.refs["covers"],
                              "--inputs", *self.refs["inputs"], "--", *self.refs["test_command"])
        self.assertEqual(code, 2, text)
        self.assertIn("OPENSPEC_MISSING_SCENARIO", text)
        self.assertFalse((self.root / "raw/evidence/TASK-001").exists())
        code, text = self.tool("check_acceptance.py")
        self.assertNotEqual(code, 0, text)
        self.assertNotIn("STORY-001#AC-01 COVERED", text)

    def test_incomplete_mapping_cannot_report_covered_acceptance(self):
        for missing in ("TC-N-01", "AC-01", "acceptance-declaration", "AC-link"):
            with self.subTest(missing=missing):
                contract = fixture_contract()
                if missing == "acceptance-declaration":
                    contract["views"]["acceptance"]["items"] = ["AC-02"]
                elif missing == "AC-link":
                    contract["views"]["acceptance"]["items"].append("AC-02")
                    contract["openspec"]["items"]["AC-02"] = dict(contract["openspec"]["items"]["AC-01"])
                else:
                    del contract["openspec"]["items"][missing]
                write_story(self.root, contract)
                self.record_verify()
                code, text = self.tool("check_acceptance.py", "check")
                self.assertNotEqual(code, 0, text)
                self.assertIn("OPENSPEC_BINDING_INVALID", text)
                self.assertIn("GOAL-001 GAPS", text)
                self.assertNotIn("STORY-001#AC-01 COVERED", text)

    def test_local_and_external_cases_can_share_one_acceptance_link(self):
        contract = fixture_contract()
        del contract["openspec"]["items"]["TC-N-01"]
        write_story(self.root, contract)
        story = self.root / self.refs["story_ref"]
        story.write_text(story.read_text() + "\n## TC-N-01\nRejected requests retain the existing input.\n")
        self.record_verify()
        for name in ("check_requirements.py", "check_acceptance.py"):
            code, text = self.tool(name)
            self.assertEqual(code, 0, text)
        self.assertIn("STORY-001#AC-01 COVERED", text)
        story.write_text(story.read_text() + "\n## TC-N-01\nA conflicting second definition.\n")
        # Record after the edit so ordinary stale hashes cannot hide this check.
        self.record_verify()
        code, text = self.tool("check_acceptance.py")
        self.assertNotEqual(code, 0, text)
        self.assertIn("DUPLICATE_ID", text)
        self.assertNotIn("STORY-001#AC-01 COVERED", text)

    def test_context_request_reuses_pack_and_leaves_unrelated_specs_unloaded(self):
        original = (self.root / self.refs["request_ref"]).read_bytes()
        unrelated = self.root / "openspec/specs/unrelated/spec.md"
        unrelated.parent.mkdir(parents=True)
        unrelated.write_text("Unrelated project capability.\n")
        code, text = self.context()
        self.assertEqual(code, 0, text)
        request = json.loads((self.root / "intake/bound-request.json").read_text())
        self.assertEqual(request["schema"], "project-context-request/v1")
        self.assertEqual((self.root / self.refs["request_ref"]).read_bytes(), original)
        all_refs = {ref for refs in request["sources"].values() for ref in refs}
        self.assertIn(self.refs["spec_ref"], all_refs)
        self.assertNotIn("openspec/specs/unrelated/spec.md", all_refs)
        self.assertNotIn(self.refs["change_ref"] + "/tasks.md", all_refs)
        code, text = self.tool("project_context.py", "build", "--spec", "intake/bound-request.json",
                              "--output", "intake/pack.json")
        self.assertEqual(code, 0, text)
        source = self.root / self.refs["spec_ref"]
        source.write_text(source.read_text() + "\nA changed contract.\n")
        code, text = self.tool("project_context.py", "check", "--pack", "intake/pack.json")
        self.assertEqual(code, 1, text)
        self.assertIn(self.refs["spec_ref"], json.loads(text)["changed_refs"])

    def test_context_refuses_overwrite_and_wrong_task(self):
        self.assertEqual(self.context()[0], 0)
        original = (self.root / "intake/bound-request.json").read_bytes()
        code, text = self.context()
        self.assertEqual(code, 2, text)
        self.assertIn("OUTPUT_EXISTS", text)
        self.assertEqual((self.root / "intake/bound-request.json").read_bytes(), original)
        task = self.root / self.refs["task_ref"]
        task.write_text(task.read_text().replace("STORY-001", "STORY-other"))
        code, text = self.context("intake/another-request.json")
        self.assertEqual(code, 2, text)
        self.assertIn("OPENSPEC_WORKITEM_BINDING_MISMATCH", text)
        self.assertFalse((self.root / "intake/another-request.json").exists())

    def test_new_config_invalidates_existing_context_pack(self):
        config = self.root / "openspec/config.yaml"
        config.unlink()
        self.assertEqual(self.context()[0], 0)
        code, text = self.tool("project_context.py", "build", "--spec", "intake/bound-request.json",
                              "--output", "intake/pack.json")
        self.assertEqual(code, 0, text)
        config.write_text("schema: spec-driven\ncontext: New applicable project rules\n")
        code, text = self.tool("project_context.py", "check", "--pack", "intake/pack.json")
        self.assertEqual(code, 1, text)
        self.assertIn("openspec/config.yaml", json.loads(text)["changed_refs"])

    def test_direct_context_build_cannot_omit_selected_specification(self):
        code, text = self.tool("project_context.py", "build", "--spec", self.refs["request_ref"],
                              "--output", "intake/incomplete-pack.json")
        self.assertEqual(code, 2, text)
        self.assertIn("OPENSPEC_CONTEXT_INPUTS_MISSING", text)
        self.assertFalse((self.root / "intake/incomplete-pack.json").exists())

    def test_existing_engine_refuses_missing_or_new_specification_inputs(self):
        from test_collaboration import setup, Engine, Fault
        from openspec_binding import resolve_binding
        saved = {name: (self.root / name).read_bytes()
                 for name in (self.refs["story_ref"], self.refs["task_ref"], self.refs["goal_ref"])}
        context, _ = setup(self.root)
        for name, content in saved.items():
            (self.root / name).write_bytes(content)
        engine = Engine(self.root, "RUN-001")
        with self.assertRaisesRegex(Fault, "OPENSPEC_CONTEXT_INPUTS_MISSING"):
            engine.create("intake/context.json")
        config = self.root / "openspec/config.yaml"
        config.unlink()
        context["inputs"] += resolve_binding(self.root, fixture_contract())["source_refs"]
        (self.root / "intake/context.json").write_text(json.dumps(context))
        engine.create("intake/context.json")
        self.assertTrue(engine.ready())
        config.write_text("schema: spec-driven\ncontext: Newly applicable policy\n")
        with self.assertRaisesRegex(Fault, "OPENSPEC_SOURCE_DRIFT"):
            engine.ready()
        self.assertFalse(any(row["event"]["event_type"] == "AGENT_STARTED" for row in engine.history()))


if __name__ == "__main__":
    unittest.main()

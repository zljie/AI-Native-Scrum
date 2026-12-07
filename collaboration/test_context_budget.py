"""Known packet limits fail before planning; later artifacts stay runtime-checked."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'collaboration'), str(ROOT / 'observability')]
from agent_collaboration import Engine, Fault, make_plan
from project_context import CATEGORIES, snapshot, validate
from test_collaboration import FixtureAdapter, setup
from v15_controller import start_plan


class ContextBudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.context, _ = setup(self.root, ['copy_only'])
        self.engine = Engine(self.root, 'RUN-001')

    def save_context(self):
        (self.root / 'intake/context.json').write_text(json.dumps(self.context))

    def pack_request(self, size):
        (self.root / 'src/app.py').write_text('#' + 'x' * (size - 2) + '\n')
        sources = {category: [] for category in CATEGORIES}
        sources['implementation'] = ['src/app.py']
        spec = {'schema': 'project-context-request/v1', 'goal_ref': self.context['goal_ref'],
                'task_ref': self.context['task_ref'], 'sources': sources}
        (self.root / 'intake/pack-request.json').write_text(json.dumps(spec))
        pack = snapshot(self.root, 'intake/pack-request.json')
        self.assertTrue(validate(self.root, pack)['current'])
        (self.root / 'intake/project-pack.json').write_text(json.dumps(pack))
        request = {key: self.context[key] for key in (
            'run_id', 'goal_ref', 'story_ref', 'task_ref', 'authorization_ref',
            'sample_kind', 'signals', 'signal_evidence', 'scopes')}
        request.update(schema='activation-request/v1', context_pack_ref='intake/project-pack.json')
        (self.root / 'intake/request.json').write_text(json.dumps(request))

    def test_pack_at_byte_limit_plans_and_packets_without_starting_agent(self):
        self.pack_request(128000)
        result = start_plan(self.root, 'intake/request.json', 'intake/planned.json')
        self.assertEqual(result['execution'], 'not_started')
        packet = self.engine.packet(self.engine.load(), 'implementation')
        document = next(d for d in packet['documents'] if d['ref'] == 'src/app.py')
        self.assertEqual(len(document['text'].encode()), 128000)
        self.assertFalse(any(r['event']['event_type'] == 'AGENT_STARTED' for r in self.engine.history()))

    def test_valid_pack_above_byte_limit_rejected_before_context_or_journal_write(self):
        self.pack_request(128001)
        with patch('codex_adapter.CodexAdapter.run') as run:
            with self.assertRaisesRegex(Fault, 'CONTEXT_TOO_LARGE'):
                start_plan(self.root, 'intake/request.json', 'intake/planned.json')
            run.assert_not_called()
        self.assertFalse((self.root / 'intake/planned.json').exists())
        self.assertEqual(self.engine.history(), [])

    def configure_total(self, total):
        state = make_plan(self.root, 'intake/context.json',
                          'schema/collaboration/registry.json', 'schema/collaboration/policy.json')
        documents = self.engine.packet(state, 'implementation')['documents']
        overhead = sum(len(d['text']) for d in documents if d['ref'] != 'src/app.py')
        refs = ['src/app.py'] + ['src/part-%d.py' % i for i in range(4)]
        sizes = [100000] * 4 + [total - overhead - 400000]
        self.assertTrue(all(0 < size <= 128000 for size in sizes))
        for name, size in zip(refs, sizes):
            (self.root / name).write_text('#' + 'x' * (size - 2) + '\n')
        # The same source is also signal evidence; duplicates cannot use budget twice.
        self.context['inputs'] = refs + [refs[0]]
        self.save_context()

    def test_total_character_limit_includes_each_unique_document_once(self):
        self.configure_total(500000)
        state = self.engine.create('intake/context.json')
        documents = self.engine.packet(state, 'implementation')['documents']
        self.assertEqual(sum(len(d['text']) for d in documents), 500000)
        self.assertEqual(len(documents), len({d['ref'] for d in documents}))

    def test_total_character_limit_rejected_before_journal(self):
        self.configure_total(500001)
        with self.assertRaisesRegex(Fault, 'CONTEXT_TOO_LARGE'):
            self.engine.create('intake/context.json')
        self.assertEqual(self.engine.history(), [])

    def test_selected_not_ready_role_is_checked_before_journal(self):
        self.context['signals'] = ['api_contract']
        self.context['signal_evidence'] = {'api_contract': ['src/app.py']}
        self.save_context()
        registry = json.loads((self.root / 'schema/collaboration/registry.json').read_text())
        contract = registry['roles']['test_agent']['profile_ref']
        (self.root / contract).write_text('x' * 128001)
        with self.assertRaisesRegex(Fault, 'CONTEXT_TOO_LARGE'):
            self.engine.create('intake/context.json')
        self.assertEqual(self.engine.history(), [])

    def test_unselected_role_large_profile_does_not_block_actual_packet(self):
        registry = json.loads((self.root / 'schema/collaboration/registry.json').read_text())
        (self.root / registry['roles']['test_agent']['profile_ref']).write_text('x' * 128001)
        state = self.engine.create('intake/context.json')
        self.assertEqual(list(state['assignments']), ['implementation'])
        self.engine.packet(state, 'implementation')

    def test_future_handoff_artifact_rechecked_before_review_adapter(self):
        self.context['signals'] = ['api_contract']
        self.context['signal_evidence'] = {'api_contract': ['src/app.py']}
        self.save_context()
        self.engine.create('intake/context.json')

        class LargeArtifact(FixtureAdapter):
            def run(self, packet, started):
                result = super().run(packet, started)
                # Allowed output characters, but >128000 UTF-8 bytes in a later packet.
                result['changes'][0]['content'] = '界' * 43000
                return result

        self.engine.dispatch('architecture_pre', LargeArtifact())
        handoff = self.engine.submit('architecture_pre', 'analysis')
        before = len(self.engine.history())
        with patch.object(FixtureAdapter, 'review') as review:
            with self.assertRaisesRegex(Fault, 'CONTEXT_TOO_LARGE'):
                self.engine.review(handoff['handoff_id'], FixtureAdapter())
            review.assert_not_called()
        self.assertEqual(len(self.engine.history()), before)


if __name__ == '__main__':
    unittest.main()

#!/usr/bin/env python3
"""Exercise generated Codex entry, evidence freshness and fail-closed behavior."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

REPO = Path(__file__).resolve().parents[1]
def check_page_preflight(root):
    """Protocol-only adversarial cases; the Playwright job supplies real observations."""
    def write(path, value):
        (root/path).write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')

    def command(*args, expected=0):
        result = subprocess.run(['python3', *map(str, args)], cwd=root, capture_output=True, text=True)
        assert result.returncode == expected, (result.stdout, result.stderr, result.returncode)
        return result.stdout

    names = ('theme', 'components', 'formContainer', 'portal', 'themeInheritance', 'scrollClip', 'stacking')
    fact = {'value': 'fixture observation', 'refs': [{'path': 'page.html', 'quote': 'demo source'}]}
    acceptance = {'path': 'design.md', 'quote': 'Fixture-only accepted reference: /archive'}
    facts = {'referenceAcceptance': acceptance, 'pageId': 'demo', 'route': '/demo', 'referencePageId': 'archive',
             'facts': {name: [fact] if name == 'components' else fact for name in names}}
    checks = ['focus', 'layout']
    base = {'layout': 'page.html', 'sources': ['page.html'], 'tests': ['test.js'],
            'contract': 'page', 'acceptanceChecks': checks}
    pages = [dict(base, id='demo', route='/demo'), dict(base, id='archive', route='/archive')]
    registry = 'schema/ui/pages.json'
    write(registry, {'pages': pages})
    (root/'page.html').write_text('demo source')
    (root/'test.js').write_text('fixture test')
    (root/'design.md').write_text(acceptance['quote'])
    (root/'goal.md').write_text('fixture goal')
    (root/'task.md').write_text('fixture task')
    spec = {'schema': 'project-context-request/v1', 'goal_ref': 'goal.md', 'task_ref': 'task.md',
            'sources': {'architecture': [], 'database': [], 'interfaces': [], 'implementation': ['page.html'],
                        'tests': ['test.js'], 'requirements': [registry, 'facts.json', 'design.md']}}
    write('spec.json', spec)
    page_hashes = {name: hashlib.sha256((root/name).read_bytes()).hexdigest() for name in ('page.html','test.js')}
    report = {'pageIds': ['demo','archive'], 'exitCode': 0, 'testsPassed': 2, 'testsSkipped': 0,
              'browser': 'protocol-fixture', 'viewport': [1280, 720], 'command': 'protocol fixture',
              'checks': checks, 'phase': 'before-change',
              'pageBindings': {p['id']: {'route': p['route'], 'checks': checks, 'files': page_hashes} for p in pages}}
    tool = '.ai/tools/check_ui_contracts.py'
    evidence = ['--report', 'before.json', '--evidence', 'ui-evidence.json']

    def pack():
        (root/'pack.json').unlink(missing_ok=True)
        command('.ai/tools/project_context.py', 'build', '--spec', 'spec.json', '--output', 'pack.json')

    def card(expected=0, task='task.md'):
        result = command(tool, 'preflight', '--page', 'demo', '--task', task, '--pack', 'pack.json',
                         '--facts', 'facts.json', *evidence, expected=expected)
        return json.loads(result)

    def issues():
        return {e['field'] for e in card(1)['missing']}

    write('facts.json', facts)
    write('before.json', report)
    pack()
    subprocess.run(['python3', str(root/tool), 'snapshot', '--root', str(root), *evidence],
                   cwd=root.parent, check=True, stdout=subprocess.DEVNULL)
    before = {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in root.rglob('*') if p.is_file()}
    accepted = card()
    assert accepted['status'] == 'PASS' and accepted['route'] == '/demo'
    assert accepted['sources'] == page_hashes and accepted['referencePage']['id'] == 'archive'
    assert before == {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in root.rglob('*') if p.is_file()}
    assert card(1, 'different-task.md')['missing'][0]['field'] == 'contextPack'
    (root/'page.html').write_text('demo source changed')
    assert issues() == {'contextPack'}
    pack()
    command(tool, 'snapshot', *evidence, expected=1)  # a stale runner report cannot be re-blessed
    assert issues() == {'beforeEvidence'}
    (root/'page.html').write_text('demo source')
    write('facts.json', dict(facts, route='/wrong'))
    pack()
    assert issues() == {'page'}
    write('facts.json', dict(facts, referencePageId='demo'))
    pack()
    assert issues() == {'referencePage'}
    for selection in (None, {'path': 'facts.json', 'quote': '/archive'}, dict(acceptance, quote='/other')):
        write('facts.json', dict(facts, referenceAcceptance=selection))
        pack()
        assert issues() == {'referencePage'}
    broken = dict(facts['facts'], portal={'value': 'invented', 'refs': [{'path': 'facts.json', 'quote': 'invented'}]},
                  scrollClip={'value': 'unknown', 'refs': fact['refs']},
                  stacking={'value': 'wrong', 'refs': [{'path': 'page.html', 'quote': 'not in source'}]})
    write('facts.json', dict(facts, facts=broken))
    pack()
    assert issues() == {'portal', 'scrollClip', 'stacking'}
    oversized = dict(facts['facts'], theme=dict(fact, value='long ' * 7000))
    write('facts.json', dict(facts, facts=oversized))
    pack()
    assert issues() == {'size'}
    write('facts.json', facts)
    pack()
    write('before.json', dict(report, phase='after-change'))
    command(tool, 'snapshot', *evidence)
    assert issues() == {'beforeEvidence'}
    write('before.json', dict(report, status='failed'))
    command(tool, 'snapshot', *evidence, expected=1)
    write('before.json', dict(report, pageBindings=dict(report['pageBindings'],
                           archive=dict(report['pageBindings']['archive'], checks=['layout']))))
    command(tool, 'snapshot', *evidence, expected=1)  # aggregate checks cannot cover an untested reference
    print('PASS: read-only page card; task/route/reference/pack/before-report bindings; stale rerun, '
          'missing/false/circular observations, inconsistent status, missing per-page checks refused')


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    subprocess.run(['bash', str(REPO / 'initdir.sh')], cwd=root, check=True, stdout=subprocess.DEVNULL)
    skill = root / '.agents/skills/frontend-list-contract/SKILL.md'
    assert skill.is_file() and 'name: frontend-list-contract' in skill.read_text()
    assert 'schema/ui/list-page.json' in (root / 'AGENTS.md').read_text()
    (root / 'page.html').write_text('demo source')
    (root / 'test.js').write_text('demo tests')
    report = root / 'report.json'
    data = {'pageIds':['demo'],'exitCode':0,'testsPassed':1,'testsSkipped':0,'browser':'chromium','viewport':[1280,720], 'command':'fixture (not browser execution)', 'checks':['layout','tail-columns','search-behavior','pagination-behavior']}
    report.write_text(json.dumps(data))
    tool = root / '.ai/tools/check_ui_contracts.py'
    def run(mode, success):
        result = subprocess.run(['python3',str(tool),mode,'--report',str(report),'--evidence',str(root/'evidence.json')],cwd=root,capture_output=True,text=True)
        assert (result.returncode == 0) == success, result.stdout+result.stderr
    run('snapshot',False) # empty registry cannot establish acceptance
    registry={'pages':[{'id':'demo','route':'/demo','sources':['page.html'],'tests':['test.js'],'fieldMapping':{'createdBy':'fixture.creator','updatedAt':'fixture.changed'}}]}
    (root/'schema/ui/pages.json').write_text(json.dumps(registry))
    run('snapshot',True)
    run('verify',True)
    (root/'page.html').write_text('changed source')
    run('verify',False)
    run('snapshot',True)
    (root/'test.js').unlink()
    run('verify',False)
    (root/'test.js').write_text('demo tests')
    data['testsSkipped']=1
    report.write_text(json.dumps(data))
    run('snapshot',False)
    # Normal bootstrap reruns preserve registered project-specific mappings.
    before=(root/'schema/ui/pages.json').read_bytes()
    subprocess.run(['bash',str(REPO/'initdir.sh')],cwd=root,check=True,stdout=subprocess.DEVNULL)
    assert (root/'schema/ui/pages.json').read_bytes()==before
    check_page_preflight(root)
print('PASS: generated Codex entry, empty registry, fresh/stale evidence, missing tests, skipped tests, preservation')

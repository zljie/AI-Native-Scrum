const fs = require('node:fs');
const path = require('node:path');
const {pages} = require('./fixture.cjs');

const checks = ['layout', 'tail-columns', 'search-behavior', 'pagination-behavior'];
const sizes = [{width: 1280, height: 800}, {width: 390, height: 844}];
const passed = t => t.results.length === 1 && t.results[0].status === 'passed';
const fromFile = (tests, name) => tests.filter(t => path.basename(t.location.file) === name);
function observations(tests, name) {
  return tests.filter(passed).flatMap(t => t.results[0].attachments.filter(a => a.name === name && a.body)
    .map(a => JSON.parse(a.body)));
}
function save(file, tests, valid, details) {
  const summary = {browser: 'chromium', viewport: sizes[0], additionalViewports: sizes.slice(1),
    completedAt: new Date().toISOString(), status: valid ? 'passed' : 'failed', exitCode: valid ? 0 : 1,
    testsPassed: tests.filter(passed).length, testsTotal: tests.length,
    testsSkipped: tests.filter(t => !t.results.length || t.results.some(r => r.status === 'skipped')).length,
    tests: tests.map(t => ({title: t.title, status: t.results.at(-1)?.status ?? 'not-run'})), ...details};
  fs.writeFileSync(path.resolve('test-results', file), JSON.stringify(summary, null, 2) + '\n');
}

class ContractReporter {
  onBegin(config, suite) { this.suite = suite; }
  onEnd(result) {
    fs.mkdirSync(path.resolve('test-results'), {recursive: true});
    const tests = this.suite.allTests();
    const before = fromFile(tests, 'before.spec.cjs');
    const after = fromFile(tests, 'retrofit.spec.cjs');
    const legacy = fromFile(tests, 'list.spec.cjs');
    if (before.length) {
      const bindings = {};
      for (const {id, ...binding} of observations(before, 'observed-page-binding')) bindings[id] = binding;
      const ids = Object.keys(pages);
      const complete = before.length === ids.length && ids.every(id => bindings[id]);
      save('before-result.json', before, complete, {phase: 'before-change', command: before.length === tests.length ? 'npm run test:before' : 'npm test',
        pageIds: Object.keys(bindings), pageBindings: bindings, checks: complete ? checks : []});
    }
    const obs = observations(after, 'observed-form-binding');
    const bindings = {};
    for (const id of Object.keys(pages)) {
      const observed = obs.filter(o => o.id === id);
      if (observed.length !== sizes.length) continue;
      const covered = sizes.every(s => observed.some(o => o.viewport.width === s.width && o.viewport.height === s.height));
      const first = observed[0];
      const same = observed.every(o => o.route === first.route && JSON.stringify(o.files) === JSON.stringify(first.files)
        && JSON.stringify(o.checks) === JSON.stringify(first.checks));
      if (covered && same) bindings[id] = {route: first.route, files: first.files, checks: first.checks};
    }
    const completeForm = after.length === 2 && Object.keys(pages).every(id => bindings[id]);
    if (after.length) save('after-result.json', after, completeForm, {phase: 'after-change', pageIds: Object.keys(bindings),
      command: after.length === tests.length ? 'npm test -- tests/retrofit.spec.cjs' : 'npm test',
      pageBindings: bindings, checks: completeForm ? bindings['demo-list'].checks : []});
    if (legacy.length) {
      const valid = result.status === 'passed' && tests.every(passed) && legacy.length >= 9 && completeForm;
      save('contract-result.json', tests, valid, {pageIds: ['demo-list'], phase: 'after-change', command: 'npm test',
        pageBindings: valid ? {'demo-list': bindings['demo-list']} : {}, checks: valid ? bindings['demo-list'].checks : []});
    }
  }
}
module.exports = ContractReporter;

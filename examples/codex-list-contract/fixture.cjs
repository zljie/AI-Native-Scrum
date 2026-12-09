const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {pathToFileURL} = require('node:url');

const pages = {
  'demo-list': {view: 'reports', title: '报告列表', count: 12},
  'archive-list': {view: 'archive', title: '归档报告', count: 9},
};
const sources = ['index.html', 'list-theme.css', 'package-lock.json'];
const tests = ['tests/before.spec.cjs', 'fixture.cjs', 'playwright.config.cjs', 'contract-reporter.cjs'];
function pageUrl(root, view) {
  const url = pathToFileURL(path.join(root, 'index.html'));
  url.searchParams.set('list', view);
  return url.href;
}
function sourceHashes(phase = 'before') {
  const inputs = phase === 'after' ? [...sources, 'retrofit.js', 'retrofit.css', ...tests, 'tests/list.spec.cjs', 'tests/retrofit.spec.cjs'] : [...sources, ...tests];
  return Object.fromEntries(inputs.map(name => [
    'example/' + name, createHash('sha256').update(fs.readFileSync(path.join(__dirname, name))).digest('hex'),
  ]));
}
// Build an isolated candidate from the exact pre-change page, served at the same logical route.
function prepareAfter(root, fault = '') {
  if (!['', 'clip', 'mask'].includes(fault)) throw new Error('Unknown fixture fault: ' + fault);
  fs.mkdirSync(root, {recursive: true});
  for (const file of ['list-theme.css', 'retrofit.css', 'retrofit.js']) {
    fs.copyFileSync(path.join(__dirname, file), path.join(root, file));
  }
  const baseline = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');
  const enhanced = baseline.replace('</head>', '<link rel="stylesheet" href="retrofit.css"></head>')
    .replace('</body>', '<script src="retrofit.js" data-fixture-fault="' + fault + '"></script></body>');
  fs.writeFileSync(path.join(root, 'index.html'), enhanced);
}
// Exercise the registered page itself. Callers select the build, route and viewport first.
async function checkListBehavior(page, entry, expect) {
  await expect(page.getByRole('heading', {name: entry.title})).toBeVisible();
  const [search, table, pagination] = await Promise.all(['search', 'table', 'pagination'].map(
    name => page.locator('[data-contract="' + name + '"]').boundingBox()));
  expect(search.y + search.height).toBeLessThanOrEqual(table.y);
  expect(table.y + table.height).toBeLessThanOrEqual(pagination.y);
  await expect(page.getByRole('columnheader')).toHaveText(['报告名称', '创建人', '最后更新时间', '操作']);
  expect(await page.locator('.table-wrap').evaluate(el => el.scrollWidth > el.clientWidth)).toBe(page.viewportSize().width === 390);
  await expect(page.locator('#page')).toContainText('共 ' + entry.count + ' 条');
  await page.getByRole('button', {name: '下一页'}).click();
  await expect(page.locator('tbody tr').first()).toContainText('模拟报告 6');
  await page.getByRole('searchbox').fill('2');
  await page.getByRole('button', {name: '搜索', exact: true}).click();
  await expect(page.locator('tbody tr').first()).toContainText('模拟报告 2');
  await expect(page.locator('tbody tr')).toHaveCount(entry.count === 12 ? 2 : 1);
}
module.exports = {checkListBehavior, pages, sources, tests, pageUrl, sourceHashes, prepareAfter};

const {test, expect} = require('@playwright/test');
const path = require('node:path');
const {pages, pageUrl, sourceHashes, checkListBehavior} = require('../fixture.cjs');
const root = path.resolve(__dirname, '..');

for (const [id, entry] of Object.entries(pages)) {
  test('before change: ' + id, async ({page}, info) => {
    const files = sourceHashes();
    const href = pageUrl(root, entry.view);
    for (const width of [1280, 390]) {
      await page.setViewportSize({width, height: width === 390 ? 844 : 800});
      await page.goto(href);
      await expect(page).toHaveURL(href);
      await expect(page.getByRole('button', {name: '新增报告'})).toHaveCount(0);
      await checkListBehavior(page, entry, expect);
    }
    if (id === 'archive-list') {
      const trigger = page.getByRole('button', {name: '查看模拟报告 2', exact: true});
      await trigger.click();
      await expect(page.getByRole('dialog')).toBeVisible();
      expect(await page.locator('.dialog-portal').evaluate(el => ({
        inModal: !!el.closest('dialog:modal'), theme: getComputedStyle(el).getPropertyValue('--focus-ring').trim(),
        overflow: getComputedStyle(el.parentElement.querySelector('.dialog-scroll')).overflowY
      }))).toEqual({inModal: true, theme: '#2563eb', overflow: 'auto'});
      await page.keyboard.press('Escape');
      await expect(trigger).toBeFocused();
    }
    expect(sourceHashes()).toEqual(files);
    const binding = {id, route: 'file:///example/index.html' + new URL(page.url()).search,
      files, checks: ['layout', 'tail-columns', 'search-behavior', 'pagination-behavior']};
    await info.attach('observed-page-binding', {body: Buffer.from(JSON.stringify(binding)), contentType: 'application/json'});
  });
}

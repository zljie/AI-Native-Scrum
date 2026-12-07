const {test, expect} = require('@playwright/test');
const path = require('node:path');
const {prepareAfter, pageUrl, sourceHashes, pages, checkListBehavior} = require('../fixture.cjs');
const root = path.resolve(__dirname, '..');

async function listLayout(page) {
  return page.evaluate(() => {
    const regions = {};
    for (const name of ['search', 'table', 'pagination']) {
      const el = document.querySelector('[data-contract="' + name + '"]');
      const {x, y, width, height} = el.getBoundingClientRect();
      regions[name] = {x, y, width, height, scrollWidth: el.scrollWidth, clientWidth: el.clientWidth};
    }
    return {regions, headers: Array.from(document.querySelectorAll('th'), el => el.textContent)};
  });
}

for (const viewport of [{width: 1280, height: 800}, {width: 390, height: 844}]) {
  test('existing list with form at ' + viewport.width, async ({page}, info) => {
    const files = sourceHashes('after');
    const candidate = info.outputPath('candidate');
    prepareAfter(candidate, process.env.ANS_FORM_FAULT || '');
    await page.setViewportSize(viewport);
    await page.goto(pageUrl(root, 'reports'));
    const before = await listLayout(page);
    await page.goto(pageUrl(candidate, 'reports'));
    expect(await listLayout(page)).toEqual(before);
    await checkListBehavior(page, pages['demo-list'], expect);
    await page.reload();
    const trigger = page.getByRole('button', {name: '新增报告', exact: true});
    await trigger.click();
    const dialog = page.getByRole('dialog', {name: '新增报告'});
    const name = dialog.getByRole('textbox', {name: '名称'});
    const picker = dialog.getByRole('combobox');
    await expect(name).toBeFocused();
    await name.fill('模拟报告 1');
    await page.keyboard.press('Tab');
    await expect(picker).toBeFocused();
    await page.keyboard.press('Enter');
    const option = page.locator('[role="option"]').filter({hasText: '归档'});
    const hit = await option.evaluate(el => {
      const rect = el.getBoundingClientRect();
      const x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
      const top = document.elementFromPoint(x, y);
      const parent = el.parentElement.parentElement;
      const scroller = document.querySelector('.dialog-scroll').getBoundingClientRect();
      const modalRect = document.querySelector('#report-dialog').getBoundingClientRect();
      return {x, y, scrollBottom: scroller.bottom, dialogBottom: modalRect.bottom, receivesPointer: !!top && el.contains(top), hit: top && (top.id || top.tagName),
        host: parent.className || parent.tagName, parentOverflow: getComputedStyle(parent).overflowY,
        modal: !!el.closest('dialog:modal'), theme: getComputedStyle(el).getPropertyValue('--focus-ring').trim()};
    });
    // Do not scroll the option into view or bypass the actual hit target.
    await page.mouse.click(hit.x, hit.y);
    const selected = await picker.textContent();
    await info.attach('popup-hit', {body: Buffer.from(JSON.stringify({viewport, ...hit, selected})), contentType: 'application/json'});
    expect({receivesPointer: hit.receivesPointer, selected}, 'Actual pointer click at displayed option: ' + JSON.stringify(hit))
      .toEqual({receivesPointer: true, selected: '归档'});
    expect(hit.theme).toBe('#2563eb');
    await expect(picker).toBeFocused();
    await dialog.getByRole('button', {name: '保存'}).click();
    await expect(dialog.getByRole('alert')).toHaveText('报告名称已存在');
    await expect(name).toHaveValue('模拟报告 1');
    await expect(picker).toHaveText('归档');
    await picker.click();
    await page.keyboard.press('Escape');
    await expect(dialog).toBeVisible();
    await expect(picker).toBeFocused();
    await expect(picker).toHaveAttribute('aria-expanded', 'false');
    await page.keyboard.press('Escape');
    await expect(dialog).not.toBeVisible();
    await expect(trigger).toBeFocused();
    await trigger.press('Enter');
    await expect(name).toBeFocused();
    await expect(name).toHaveValue('');
    await name.fill('新建验收报告');
    await picker.click();
    await page.getByRole('option', {name: '专项'}).click();
    await dialog.getByRole('button', {name: '保存'}).click();
    await expect(dialog).not.toBeVisible();
    await expect(trigger).toBeFocused();
    await expect(page.locator('tbody tr').first()).toContainText('新建验收报告');
    await expect(page.locator('#page')).toHaveText('第 1 / 3 页 · 共 13 条');
    expect(await listLayout(page)).toEqual(before);
    const after = await listLayout(page);
    const route = 'file:///example/index.html' + new URL(page.url()).search;
    await page.goto(pageUrl(candidate, 'archive'));
    await expect(page.getByRole('heading', {name: '归档报告'})).toBeVisible();
    await expect(page.getByRole('button', {name: '新增报告'})).toHaveCount(0);
    const archiveDetail = page.getByRole('button', {name: '查看模拟报告 1', exact: true});
    await archiveDetail.click();
    await expect(page.getByRole('dialog', {name: '报告详情'})).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(archiveDetail).toBeFocused();
    await checkListBehavior(page, pages['archive-list'], expect);
    await info.attach('observed-form-binding', {body: Buffer.from(JSON.stringify({
      id: 'archive-list', viewport, route: 'file:///example/index.html' + new URL(page.url()).search, files,
      checks: ['layout', 'tail-columns', 'search-behavior', 'pagination-behavior', 'reference-intact'],
    })), contentType: 'application/json'});
    expect(sourceHashes('after')).toEqual(files);
    await info.attach('observed-form-binding', {body: Buffer.from(JSON.stringify({
      id: 'demo-list', viewport, route, files, checks: ['layout', 'tail-columns', 'search-behavior', 'pagination-behavior', 'pointer-hit', 'keyboard-focus',
        'dismiss-restore', 'error-retains-input', 'success-refresh', 'reference-intact'],
    })), contentType: 'application/json'});
    await info.attach('layout-observation', {body: Buffer.from(JSON.stringify({viewport, before, after})), contentType: 'application/json'});
  });
}

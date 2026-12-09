// This script is loaded only by the isolated candidate assembled from the baseline.
if (!archiveView) {
  const fault = document.currentScript.dataset.fixtureFault;
  const dialog = document.querySelector('#report-dialog');
  const scrollArea = dialog.querySelector('.dialog-scroll');
  const portal = dialog.querySelector('.dialog-portal');
  const searchForm = document.querySelector('[data-contract="search"]');
  const open = document.createElement('button');
  open.type = 'button';
  open.dataset.action = 'add-report';
  open.textContent = '新增报告';
  // Reserve the existing heading row for the new action at both widths.
  document.querySelector('h1').append(open);
  dialog.querySelector('h2').textContent = '新增报告';
  scrollArea.innerHTML = '<form class="entry-fields" id="entry"><label>名称<input name="name" required></label>' +
    '<label>类型<button type="button" role="combobox" aria-expanded="false" aria-haspopup="listbox">请选择</button></label></form>';
  const form = dialog.querySelector('#entry');
  const nameField = form.elements.name;
  const picker = form.querySelector('[role="combobox"]');
  const message = document.createElement('p');
  message.setAttribute('role', 'alert');
  form.after(message);
  const submit = document.createElement('button');
  submit.type = 'submit';
  submit.setAttribute('form', 'entry');
  submit.textContent = '保存';
  dialog.querySelector('footer').prepend(submit);
  let menu, category = '';
  function closeMenu() {
    if (!menu) return;
    menu.remove();
    menu = null;
    picker.removeAttribute('aria-controls');
    picker.setAttribute('aria-expanded', 'false');
    picker.focus();
  }
  function openMenu() {
    if (menu) return closeMenu();
    menu = document.createElement('div');
    menu.className = 'category-menu';
    menu.id = 'report-types';
    menu.setAttribute('role', 'listbox');
    menu.setAttribute('aria-label', '选择类型');
    picker.setAttribute('aria-controls', menu.id);
    picker.setAttribute('aria-expanded', 'true');
    for (const label of ['常规', '专项', '归档']) {
      const option = document.createElement('button');
      option.type = 'button';
      option.setAttribute('role', 'option');
      option.textContent = label;
      option.onclick = () => { category = label; picker.textContent = label; closeMenu(); };
      menu.append(option);
    }
    // Fault injection changes only the mount location, preserving option geometry and tests.
    const host = fault === 'clip' ? scrollArea : fault === 'mask' ? dialog.closest('main') : portal;
    host.append(menu);
    const anchor = picker.getBoundingClientRect();
    const parent = menu.offsetParent.getBoundingClientRect();
    menu.style.left = (anchor.left - parent.left - menu.offsetParent.clientLeft + menu.offsetParent.scrollLeft) + 'px';
    menu.style.top = (anchor.bottom - parent.top - menu.offsetParent.clientTop + menu.offsetParent.scrollTop) + 'px';
  }
  picker.onclick = openMenu;
  dialog.addEventListener('cancel', event => {
    if (menu) { event.preventDefault(); closeMenu(); }
  });
  dialog.addEventListener('close', () => { closeMenu(); open.focus(); });
  open.onclick = () => {
    form.reset(); category = ''; picker.textContent = '请选择'; message.textContent = '';
    dialog.showModal(); nameField.focus();
  };
  form.onsubmit = event => {
    event.preventDefault();
    const name = nameField.value.trim();
    if (data.some(row => row.name === name)) { message.textContent = '报告名称已存在'; return; }
    if (!name || !category) { message.textContent = '请填写名称并选择类型'; return; }
    data.unshift({name, category, author: '示例用户', updated: new Date().toISOString().slice(0, 10)});
    query = ''; page = 1; searchForm.reset(); render();
    dialog.close();
  };
}

'use strict';
const state = {
  view: 'kaohe',            // 'kaohe' | 'sources' | 'exports'
  date: '2026-07-29',       // 选中的数据日期
  rows: null,               // 聚合结果
  sources: null,            // 数据源信息
  loading: false,
  error: null,
  lastDownloadUrl: '',
  exportLog: JSON.parse(localStorage.getItem('rk-export-log') || '[]'),
};
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function toast(msg, type = '') {
  const root = document.getElementById('toast-root');
  const el = document.createElement('div');
  el.className = 'toast ' + type;
  el.innerHTML = (type === 'danger' ? '{{icon:close}} ' : type === 'success' ? '{{icon:check}} ' : '{{icon:info}} ') + esc(msg);
  root.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity .3s'; setTimeout(() => el.remove(), 320); }, 2800);
}

let modalCleanup = null;
function openModal(html, wide = false) {
  closeModal();
  const root = document.getElementById('modal-root');
  const mask = document.createElement('div');
  mask.className = 'modal-mask';
  const cls = wide === 'sm' ? 'sm' : (wide === 'lg' || wide === true) ? 'lg' : 'md';
  mask.innerHTML = `<div class="modal ${cls}">${html}</div>`;
  mask.addEventListener('mousedown', e => { if (e.target === mask) closeModal(); });
  root.appendChild(mask);
  modalCleanup = () => mask.remove();
}
function closeModal() { if (modalCleanup) { modalCleanup(); modalCleanup = null; } }
function modalShell(title, body, foot = '') {
  return `<div class="modal-hd"><div class="mh-title">${esc(title)}</div>
    <button class="mh-close" onclick="closeModal()" aria-label="关闭">{{icon:close}}</button></div>
    <div class="modal-bd">${body}</div>
    ${foot ? `<div class="modal-ft">${foot}</div>` : ''}`;
}

function nav(view) {
  state.view = view;
  render();
}
function crumbLabel() {
  const map = { kaohe: '自动聚合', sources: '数据源', exports: '导出记录' };
  return map[state.view] || '';
}

function render() {
  renderMenu();
  renderTopbar();
  renderView();
}
function renderMenu() {
  const menu = document.getElementById('menu');
  const mk = (key, iconName, label) =>
    `<div class="menu-item ${state.view === key ? 'active' : ''}" onclick="nav('${key}')">
      <span class="mi-icon">${icon(iconName)}</span>${label}</div>`;
  let html = `<div class="menu-group"><span class="mg-dot" style="background:#4E8AF4"></span>日考核</div>`;
  html += mk('kaohe', 'chart', '自动聚合');
  html += mk('sources', 'database', '数据源');
  html += mk('exports', 'download', '导出记录');
  document.getElementById('sidebarUser').innerHTML = `
    <span class="su-avatar">录</span>
    <div>
      <span class="su-name">物控计划 · 录入员</span>
      <div class="su-role">单用户模式</div>
    </div>`;
  menu.innerHTML = html;
}
function renderTopbar() {
  document.getElementById('crumb').innerHTML =
    `<span>日考核</span><span class="sep">/</span><span class="cur">${esc(crumbLabel())}</span>`;
}
function renderView() {
  const v = document.getElementById('view');
  if (state.view === 'sources') { renderSources(); return; }
  const tpls = {
    kaohe: () => renderKaohe(),
    exports: () => renderExports(),
  };
  v.innerHTML = `<div class="page">${(tpls[state.view] || tpls.kaohe)()}</div>`;
}

function openSidebar() {
  document.getElementById('sidebar').classList.add('open');
  document.getElementById('sidebarBackdrop').classList.add('show');
}
function closeSidebar() {
  document.getElementById('sidebar').classList.remove('open');
  document.getElementById('sidebarBackdrop').classList.remove('show');
}

function saveExportLog(entry) {
  state.exportLog.unshift(entry);
  state.exportLog = state.exportLog.slice(0, 50);
  localStorage.setItem('rk-export-log', JSON.stringify(state.exportLog));
}

// 顶栏实时时钟
function startClock() {
  const el = document.getElementById('clockText');
  const tick = () => {
    const d = new Date();
    const p = n => String(n).padStart(2, '0');
    el.textContent = `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
  };
  tick();
  setInterval(tick, 1000);
}

document.addEventListener('DOMContentLoaded', () => {
  startClock();
  render();
  document.getElementById('menu').addEventListener('click', closeSidebar);
  if (state.view === 'kaohe') initKaohe();
});

'use strict';
function icon(name) {
  return `<svg class="ql-ico" aria-hidden="true"><use href="#lucide-${name}"></use></svg>`;
}
function tag(cls, text) { return `<span class="tag ${cls}">${esc(text)}</span>`; }
function tagI(cls, name, text) { return `<span class="tag ${cls}">${icon(name)}${esc(text)}</span>`; }
function emptyState(opts) {
  const o = opts || {};
  return `<div class="empty-state">
    <div class="es-icon">${icon(o.icon || 'check')}</div>
    <div class="es-title">${esc(o.title || '暂无内容')}</div>
    ${o.hint ? `<div class="es-hint">${esc(o.hint)}</div>` : ''}
    ${o.actions ? `<div class="es-actions">${o.actions}</div>` : ''}
  </div>`;
}
const __ICON_NAMES = new Set(['home','list','folder','chart','plus','box','check','close','clock','info','target','refresh','arrow','gem','factory','calendar','download','database','file','upload']);
function withIcons(html) {
  if (typeof html !== 'string') return html;
  return html.replace(/\{\{icon:([\w-]+)\}\}/g, (m, n) =>
    __ICON_NAMES.has(n) ? '<svg class="ql-ico" aria-hidden="true"><use href="#lucide-' + n + '"></use></svg>' : '');
}
(function () {
  const d = Object.getOwnPropertyDescriptor(Element.prototype, 'innerHTML');
  if (d && !Element.prototype.__qlIconPatched) {
    const _set = d.set, _get = d.get;
    Object.defineProperty(Element.prototype, 'innerHTML', {
      configurable: true,
      get() { return _get.call(this); },
      set(v) { _set.call(this, withIcons(v == null ? '' : String(v))); },
    });
    Element.prototype.__qlIconPatched = true;
  }
})();

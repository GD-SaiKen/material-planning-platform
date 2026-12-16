/* 物控计划平台 · hash 路由与视图生命周期（ES5）
 * 视图注册在 HLH.views[key] = { mount(root), unmount() }；
 * 模板在 index.html 里以 <template id="tpl-<key>"> 提供，缺模板时回落到 tpl-pending。
 */
(function (window, document) {
  'use strict';

  var HLH = window.HLH = window.HLH || {};
  var views = HLH.views = HLH.views || {};

  var current = null;
  var meta = {};

  function hashKey() {
    var raw = (window.location.hash || '').replace(/^#\/?/, '');
    var key = raw.split('?')[0];
    return key || 'daily';
  }

  function setMeta(list) {
    meta = {};
    for (var i = 0; i < (list || []).length; i++) {
      meta[list[i].key] = list[i];
    }
    renderNav();
  }

  function moduleMeta(key) {
    if (key === 'workbench') { return { label: '计划工作台', group: '计划' }; }
    return meta[key] || { key: key, label: key, group: '', route: '#/' + key };
  }

  function renderNav() {
    var links = document.querySelectorAll('.menu-item[data-nav]');
    for (var i = 0; i < links.length; i++) {
      var key = links[i].getAttribute('data-nav');
      var info = meta[key];
      if (!info) { continue; }
      var label = links[i].querySelector('.mi-label');
      if (label) { label.textContent = info.label; }
      var badge = links[i].querySelector('.mi-badge');
      if (badge && info.ready === false) {
        badge.textContent = '未就绪';
        badge.className = 'mi-badge';
      }
    }
  }

  function setActive(key) {
    var links = document.querySelectorAll('.menu-item[data-nav]');
    for (var i = 0; i < links.length; i++) {
      links[i].className = links[i].getAttribute('data-nav') === key
        ? 'menu-item active' : 'menu-item';
    }
  }

  function setCrumbs(key) {
    var info = moduleMeta(key);
    var group = document.getElementById('crumbGroup');
    var label = document.getElementById('crumbLabel');
    if (group) { group.textContent = info.group || '工作流'; }
    if (label) { label.textContent = info.label || key; }
  }

  function templateFor(key) {
    return document.getElementById('tpl-' + key) || document.getElementById('tpl-pending');
  }

  function templateClone(tpl) {
    if (tpl.content) {
      return tpl.content.cloneNode(true);
    }
    // IE11 treats <template> children as ordinary DOM nodes and has no .content.
    // Parse its serialized innerHTML in a detached element instead.
    var box = document.createElement('div');
    var fragment = document.createDocumentFragment();
    box.innerHTML = tpl.innerHTML;
    while (box.firstChild) {
      fragment.appendChild(box.firstChild);
    }
    return fragment;
  }

  function mount(key) {
    var view = views[key] || views.pending;
    var tpl = templateFor(key);
    var host = document.getElementById('view');
    if (!host || !tpl) { return; }

    if (current && current.view && current.view.unmount) {
      current.view.unmount();
    }

    host.innerHTML = '';
    host.appendChild(templateClone(tpl));
    current = { key: key, view: view };
    HLH.router.key = key;

    setActive(key);
    setCrumbs(key);

    if (view && view.mount) {
      view.mount(host);
    }
  }

  // 已下线页面：老书签 / 历史链接直接跳到替代页，不落到「模块未就绪」。
  var RETIRED = { 'no-reply': 'reply' };

  function render() {
    var key = hashKey();
    if (RETIRED[key]) {
      window.location.replace('#/' + RETIRED[key]);
      return;
    }
    mount(key);
  }

  // 断线恢复后由 app.js 调用：不改变路由，只把当前视图重新挂一遍
  // （daily 会重新扫描，其它页面会重新取状态）。
  function refresh() {
    if (!current) {
      render();
      return;
    }
    mount(current.key);
  }

  function start() {
    window.addEventListener('hashchange', render, false);
    render();
  }

  HLH.router = {
    start: start,
    refresh: refresh,
    go: function (key) {
      window.location.hash = '#/' + key;
    },
    setMeta: setMeta,
    key: 'daily'
  };
}(window, document));

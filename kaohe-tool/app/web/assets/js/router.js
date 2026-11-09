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

  function mount(key) {
    var view = views[key] || views.pending;
    var tpl = templateFor(key);
    var host = document.getElementById('view');
    if (!host || !tpl) { return; }

    if (current && current.view && current.view.unmount) {
      current.view.unmount();
    }

    host.innerHTML = '';
    host.appendChild(tpl.content.cloneNode(true));
    current = { key: key, view: view };
    HLH.router.key = key;

    setActive(key);
    setCrumbs(key);

    if (view && view.mount) {
      view.mount(host);
    }
  }

  function render() {
    mount(hashKey());
  }

  function start() {
    window.addEventListener('hashchange', render, false);
    render();
  }

  HLH.router = {
    start: start,
    go: function (key) {
      window.location.hash = '#/' + key;
    },
    setMeta: setMeta,
    key: 'daily'
  };
}(window, document));

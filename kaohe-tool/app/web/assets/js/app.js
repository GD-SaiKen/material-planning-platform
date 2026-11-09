/* 物控计划平台 · 引导（ES5）
 * 只做三件事：侧栏交互、健康检查与能力标记、启动路由。
 * 各页面的业务在 views/*.js，共用渲染在 components.js。
 */
(function (window, document) {
  'use strict';

  var HLH = window.HLH;
  var dom = HLH.dom;
  var api = HLH.api;

  function openSidebar() {
    dom.addClass(document.getElementById('sidebar'), 'open');
    dom.addClass(document.getElementById('sidebarBackdrop'), 'show');
  }

  function closeSidebar() {
    dom.removeClass(document.getElementById('sidebar'), 'open');
    dom.removeClass(document.getElementById('sidebarBackdrop'), 'show');
  }

  HLH.shell = {
    openSidebar: openSidebar,
    closeSidebar: closeSidebar,
    setBadge: function (key, text, ok) {
      var link = document.querySelector('.menu-item[data-nav="' + key + '"]');
      if (!link) { return; }
      var badge = link.querySelector('.mi-badge');
      if (!badge) { return; }
      badge.textContent = text || '';
      badge.className = 'mi-badge' + (ok ? ' ok' : '');
    }
  };

  function bindShell() {
    dom.on(document.getElementById('menuBtn'), 'click', openSidebar);
    dom.on(document.getElementById('sidebarBackdrop'), 'click', closeSidebar);
    dom.each(dom.$$('.menu-item[data-nav]'), function (el) {
      dom.on(el, 'click', closeSidebar);
    });
  }

  function applyCapabilities(caps) {
    HLH.caps = caps || {};
    if (HLH.caps.canOpenFolder === false) {
      dom.addClass(document.body, 'no-native-folder');
    }
  }

  function health() {
    api.health(function (err, data) {
      var tag = document.getElementById('serverTag');
      var text = document.getElementById('serverState');
      var menu = document.getElementById('menuServerState');
      if (err) {
        if (tag) { tag.className = 'tag tag-red'; }
        if (text) { text.textContent = '服务未连接'; }
        if (menu) { menu.className = 'mi-badge'; menu.textContent = '离线'; }
        return;
      }

      if (tag) { tag.className = 'tag tag-green'; }
      if (text) { text.textContent = '服务在线'; }
      if (menu) { menu.className = 'mi-badge ok'; menu.textContent = '在线'; }

      if (data.version) {
        document.getElementById('version').textContent = 'v' + data.version;
        var sidebarVersion = document.getElementById('sidebarVersion');
        if (sidebarVersion) { sidebarVersion.textContent = 'v' + data.version; }
        var footerVersion = document.getElementById('footerVersion');
        if (footerVersion) { footerVersion.textContent = 'v' + data.version; }
      }
      applyCapabilities(data);
    });
  }

  function loadModules(callback) {
    api.modules(function (err, data) {
      HLH.modules = (!err && data && data.modules) || [];
      if (!err && HLH.router.setMeta) { HLH.router.setMeta(HLH.modules); }
      if (callback) { callback(); }
    });
  }

  function boot() {
    bindShell();
    health();

    loadModules(function () {
      HLH.router.start();
    });

    window.onbeforeunload = function () {
      if (HLH.busy) { return '正在运行，离开会中断查看结果。'; }
      return undefined;
    };
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot, false);
  } else {
    boot();
  }
}(window, document));

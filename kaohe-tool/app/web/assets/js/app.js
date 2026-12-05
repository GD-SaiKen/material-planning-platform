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

  // 健康检查：api.health 自带 10 秒超时；失败按 5/10/20/40/60 秒退避，
  // 成功后 30 秒心跳；从离线恢复时不用手动刷新，重载当前视图即可（1.3.1 口径）。
  var HEALTH_PERIOD_MS = 30000;
  var HEALTH_BACKOFF_MS = [5000, 10000, 20000, 40000, 60000];

  var healthTimer = null;
  var healthAttempt = 0;
  var wasOffline = false;

  function setServerState(online, data) {
    var tag = document.getElementById('serverTag');
    var text = document.getElementById('serverState');
    var menu = document.getElementById('menuServerState');

    if (!online) {
      if (tag) { tag.className = 'tag tag-red'; }
      if (text) { text.textContent = '服务未连接'; }
      if (menu) { menu.className = 'mi-badge'; menu.textContent = '离线'; }
      return;
    }

    if (tag) { tag.className = 'tag tag-green'; }
    if (text) { text.textContent = '服务在线'; }
    if (menu) { menu.className = 'mi-badge ok'; menu.textContent = '在线'; }

    if (data && data.version) {
      var version = document.getElementById('version');
      if (version) { version.textContent = 'v' + data.version; }
      var sidebarVersion = document.getElementById('sidebarVersion');
      if (sidebarVersion) { sidebarVersion.textContent = 'v' + data.version; }
      var footerVersion = document.getElementById('footerVersion');
      if (footerVersion) { footerVersion.textContent = 'v' + data.version; }
    }
    applyCapabilities(data);
  }

  function scheduleHealth(delay) {
    if (healthTimer) { window.clearTimeout(healthTimer); }
    healthTimer = window.setTimeout(checkHealth, delay);
  }

  function checkHealth() {
    api.health(function (err, data) {
      if (err) {
        wasOffline = true;
        setServerState(false);
        var index = Math.min(healthAttempt, HEALTH_BACKOFF_MS.length - 1);
        healthAttempt++;
        scheduleHealth(HEALTH_BACKOFF_MS[index]);
        return;
      }

      healthAttempt = 0;
      setServerState(true, data);
      if (wasOffline) {
        wasOffline = false;
        recoverView();
      }
      scheduleHealth(HEALTH_PERIOD_MS);
    });
  }

  // 恢复后重载当前路由：daily 会重新扫描，其它模块会重新取状态。
  // 正在生成时不打断，等下一轮心跳再补。
  function recoverView() {
    if (HLH.runState && HLH.runState.isBusy()) { return; }
    loadModules(function () {
      if (HLH.router && HLH.router.refresh) { HLH.router.refresh(); }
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
    checkHealth();

    dom.on(window, 'online', function () {
      healthAttempt = 0;
      checkHealth();
    });
    dom.on(window, 'offline', function () {
      wasOffline = true;
      setServerState(false);
    });

    loadModules(function () {
      HLH.router.start();
    });

    window.onbeforeunload = function () {
      if (HLH.runState && HLH.runState.isBusy()) {
        return '正在运行，离开会中断查看结果。';
      }
      return undefined;
    };
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot, false);
  } else {
    boot();
  }
}(window, document));

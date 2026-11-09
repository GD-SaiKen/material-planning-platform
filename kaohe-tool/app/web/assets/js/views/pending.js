/* 物控计划平台 · 未就绪视图（ES5）
 * 引擎/样本未到位的模块共用：明确说明缺什么，不给假运行按钮。
 */
(function (window, document) {
  'use strict';

  var HLH = window.HLH = window.HLH || {};
  var views = HLH.views = HLH.views || {};
  var comp = HLH.comp;
  var esc = HLH.fmt.esc;

  function mount(root) {
    var key = HLH.router.key;
    var info = null;
    var list = HLH.modules || [];
    for (var i = 0; i < list.length; i++) {
      if (list[i].key === key) { info = list[i]; }
    }

    var label = info ? info.label : key;
    var title = root.querySelector('#pdTitle');
    var sub = root.querySelector('#pdSub');
    var body = root.querySelector('#pdBody');
    if (title) { title.textContent = label + ' · 未就绪'; }
    if (sub) {
      sub.textContent = info && info.ready
        ? '引擎已就位，但本页面尚未接入。'
        : '该模块的引擎脚本尚未到位，页面只提供结构说明，不提供运行按钮。';
    }

    var slots = (info && info.slots) || [];
    var rows = '';
    for (var s = 0; s < slots.length; s++) {
      rows += '<div class="ig-item"><div class="ig-label">' + esc(slots[s].label)
            + '</div><div class="ig-value">' + esc(slots[s].note) + '</div></div>';
    }

    if (body) {
      body.innerHTML = comp.card('本页需要的数据源',
        '<div class="info-grid">' + (rows || '<p class="help">暂无槽位定义。</p>') + '</div>',
        { icon: 'folder' })
        + comp.warnings([{ level: 'info', text: '进入该模块前需要先完成引擎接入与验收。' }])
        + '<p class="page-foot">返回 <a href="#/daily">每日产能更新</a> 或去 '
        + '<a href="#/sources">数据源</a> 上传文件。</p>';
    }
  }

  views.pending = { mount: mount };
  var alias = ['month-plan', 'shortage', 'reply', 'no-reply'];
  for (var i = 0; i < alias.length; i++) {
    if (!views[alias[i]]) { views[alias[i]] = views.pending; }
  }
}(window, document));

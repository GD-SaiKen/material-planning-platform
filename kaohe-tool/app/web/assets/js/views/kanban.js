/* 物控计划平台 · 日欠料看板（ES5）
 * 数据源/参数/运行沿用 module-page 的通用骨架；结果区下面内嵌单文件看板。
 */
(function (window, document) {
  'use strict';

  var HLH = window.HLH = window.HLH || {};
  var views = HLH.views = HLH.views || {};

  var frame = null;

  function note() {
    return '看板数据与「导入」浏览器解析同源；同步后按 Ctrl+F5 或点「刷新预览」加载最新。'
         + ' 数据源请用「采购欠料回复」产出的最新 RENA 欠料表（53/54 列，含涂装/印刷回复）。';
  }

  function reload() {
    var node = frame || document.getElementById('kbFrame');
    if (node) {
      node.src = '/kanban/board?t=' + new Date().getTime();
    }
  }

  function mount(root) {
    HLH.modulePage.mount(root, 'kanban', {
      bodyId: 'kbBody',
      resultId: 'kbResult',
      resultNote: note,
      onResult: function (view) {
        if (view && view.ok) { reload(); }
      }
    });

    var body = root.querySelector('#kbBody');
    frame = root.querySelector('#kbFrame');
    if (body && !frame) {
      var card = document.createElement('div');
      card.className = 'card';
      card.innerHTML = '<div class="card-hd"><div class="ch-title">' + HLH.icon('chart')
        + '看板预览</div><button class="btn btn-sm" type="button" id="kbReload">'
        + HLH.icon('refresh') + '刷新预览</button></div>'
        + '<div class="card-bd kb-bd"><iframe id="kbFrame" class="kanban-frame" '
        + 'src="/kanban/board?t=' + new Date().getTime() + '" title="日欠料看板"></iframe></div>';
      body.insertBefore(card, body.firstChild);
      frame = root.querySelector('#kbFrame');
      var btn = root.querySelector('#kbReload');
      if (btn) {
        btn.addEventListener('click', reload, false);
      }
    }
  }

  views.kanban = {
    mount: mount,
    unmount: function () {
      HLH.modulePage.current = null;
      frame = null;
    }
  };
}(window, document));

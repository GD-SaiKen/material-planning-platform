/* 物控计划平台 · 前车间欠料分析（ES5） */
(function (window, document) {
  'use strict';

  var HLH = window.HLH = window.HLH || {};
  var views = HLH.views = HLH.views || {};

  function note(view) {
    var facts = (view && view.facts) || {};
    return '涂装 ' + (facts.paint || 0) + ' 个料号 / 组装 ' + (facts.assembly || 0)
         + ' 个料号。累计欠料是「各料号最大值之和」，不等于全表求和；'
         + '缺口 = max(累计欠料 − 毛胚结存, 0)。';
  }

  function mount(root) {
    HLH.modulePage.mount(root, 'shortage', {
      bodyId: 'shBody',
      resultId: 'shResult',
      resultNote: note
    });
  }

  views.shortage = { mount: mount, unmount: function () { HLH.modulePage.current = null; } };
}(window, document));

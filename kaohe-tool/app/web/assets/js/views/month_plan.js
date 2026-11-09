/* 物控计划平台 · 月计划回填（ES5） */
(function (window, document) {
  'use strict';

  var HLH = window.HLH = window.HLH || {};
  var views = HLH.views = HLH.views || {};

  function note(view) {
    var facts = (view && view.facts) || {};
    return '同一天两边数量不一致时以 MES 为准；表里手填、MES 里没有的日期条目会被丢弃。'
         + ' 本次冲突 ' + (facts.conflicts || 0) + ' 条 / 丢弃 ' + (facts.dropped || 0)
         + ' 条 / 超量 ' + (facts.over || 0) + ' 条。原始计划表只读。';
  }

  function mount(root) {
    HLH.modulePage.mount(root, 'month-plan', {
      bodyId: 'mpBody',
      resultId: 'mpResult',
      resultNote: note
    });
  }

  views['month-plan'] = { mount: mount, unmount: function () { HLH.modulePage.current = null; } };
}(window, document));

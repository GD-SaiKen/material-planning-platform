/* 物控计划平台 · 每日欠回复（ES5） */
(function (window, document) {
  'use strict';

  var HLH = window.HLH = window.HLH || {};
  var views = HLH.views = HLH.views || {};

  function note(view) {
    var facts = (view && view.facts) || {};
    return '欠回复 = 未回复 + 回复异常 + 逾期未回厂（本表 ' + (facts.abn || 0)
         + ' + ' + (facts.over || 0) + ' = ' + (facts.no_reply || 0) + ' 笔）。'
         + ' 同一天重跑会整段替换，不重复追加。';
  }

  function mount(root) {
    HLH.modulePage.mount(root, 'no-reply', {
      bodyId: 'nrBody',
      resultId: 'nrResult',
      resultNote: note
    });
  }

  views['no-reply'] = { mount: mount, unmount: function () { HLH.modulePage.current = null; } };
}(window, document));

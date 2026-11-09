/* 物控计划平台 · 采购欠料回复（ES5） */
(function (window, document) {
  'use strict';

  var HLH = window.HLH = window.HLH || {};
  var views = HLH.views = HLH.views || {};

  function note() {
    return '只写「该采购员在这个订单确实有欠料」的格位；OK 是「此单无欠料」占位，不是回复。'
         + ' 罗萍 / 刘七妹 / 刘七妹(精机M68) 三块永不写入。';
  }

  function mount(root) {
    HLH.modulePage.mount(root, 'reply', {
      bodyId: 'rpBody',
      resultId: 'rpResult',
      resultNote: note
    });
  }

  views.reply = { mount: mount, unmount: function () { HLH.modulePage.current = null; } };
}(window, document));

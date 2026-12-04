/* 每日产能更新 HLH · 基础工具（ES5，无依赖）
 * 这一层只放 DOM / 格式化工具，不放业务。
 */
(function (window, document) {
  'use strict';

  var HLH = window.HLH = window.HLH || {};
  var isIE11 = !!window.MSInputMethodContext && !!document.documentMode;

  HLH.browser = { isIE11: isIE11 };
  if (isIE11) {
    document.documentElement.className += document.documentElement.className ? ' ie11' : 'ie11';
  }

  function $(selector, root) {
    return (root || document).querySelector(selector);
  }

  function $$(selector, root) {
    return (root || document).querySelectorAll(selector);
  }

  function each(list, fn) {
    for (var i = 0; i < list.length; i++) {
      fn(list[i], i);
    }
  }

  function on(el, type, fn) {
    if (el && el.addEventListener) {
      el.addEventListener(type, fn, false);
    }
  }

  function addClass(el, name) {
    if (!el) { return; }
    if ((' ' + el.className + ' ').indexOf(' ' + name + ' ') === -1) {
      el.className = el.className ? el.className + ' ' + name : name;
    }
  }

  function removeClass(el, name) {
    if (!el) { return; }
    el.className = (' ' + el.className + ' ').replace(' ' + name + ' ', ' ').replace(/^\s+|\s+$/g, '');
  }

  function toggleClass(el, name, force) {
    if (!el) { return; }
    if (force) { addClass(el, name); } else { removeClass(el, name); }
  }

  function esc(value) {
    return String(value === null || value === undefined ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function num(value) {
    if (value === null || value === undefined || value === '') { return null; }
    var n = Number(value);
    return isFinite(n) ? n : null;
  }

  function group(value) {
    var negative = value < 0;
    var text = String(Math.abs(value)).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return (negative ? '\u2212' : '') + text;
  }

  function fmtInt(value) {
    var n = num(value);
    return n === null ? '—' : group(Math.round(n));
  }

  function fmtSigned(value) {
    var n = num(value);
    if (n === null) { return '—'; }
    if (n > 0) { return '+' + group(Math.round(n)); }
    return group(Math.round(n));
  }

  function fmtPct(value, digits) {
    var n = num(value);
    if (n === null) { return '—'; }
    return n.toFixed(digits === undefined ? 1 : digits) + '%';
  }

  function fmtDuration(seconds) {
    var total = Math.max(0, Math.round(num(seconds) || 0));
    var minutes = Math.floor(total / 60);
    var secs = total % 60;
    if (minutes >= 60) {
      return Math.floor(minutes / 60) + ' 小时 ' + (minutes % 60) + ' 分';
    }
    if (minutes > 0) {
      return minutes + ' 分 ' + secs + ' 秒';
    }
    return secs + ' 秒';
  }

  function fmtSize(bytes) {
    var n = num(bytes);
    if (!n) { return '—'; }
    if (n >= 1048576) { return (n / 1048576).toFixed(1) + ' MB'; }
    return Math.round(n / 1024) + ' KB';
  }

  function basename(path) {
    if (!path) { return ''; }
    var parts = String(path).split(/[\\/]/);
    return parts[parts.length - 1] || '';
  }

  function shortDate(iso) {
    if (!iso) { return '—'; }
    var parts = String(iso).split('-');
    return parts.length === 3 ? parts[1] + '-' + parts[2] : iso;
  }

  function pad2(n) {
    return (n < 10 ? '0' : '') + n;
  }

  // white-blue 图标：统一走 index.html 里的 Lucide sprite
  function icon(name) {
    return '<svg class="ql-ico" aria-hidden="true"><use href="#lucide-' + name
      + '" xlink:href="#lucide-' + name + '"></use></svg>';
  }

  HLH.icon = icon;

  HLH.dom = {
    $: $,
    $$: $$,
    each: each,
    on: on,
    addClass: addClass,
    removeClass: removeClass,
    toggleClass: toggleClass
  };

  HLH.fmt = {
    esc: esc,
    num: num,
    int: fmtInt,
    signed: fmtSigned,
    pct: fmtPct,
    duration: fmtDuration,
    size: fmtSize,
    basename: basename,
    shortDate: shortDate,
    pad2: pad2
  };
}(window, document));

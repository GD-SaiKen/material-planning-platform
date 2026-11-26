/* 物控计划平台 · 共享渲染组件（ES5）
 * 只返回 HTML 字符串，不做业务判断；统一由各视图塞进容器。
 * 所有用户数据必须过 esc()。
 */
(function (window) {
  'use strict';

  var HLH = window.HLH = window.HLH || {};
  var fmt = HLH.fmt;
  var esc = fmt.esc;
  var icon = HLH.icon;

  var TONE_CLASS = {
    success: 'is-success',
    danger: 'is-danger',
    warn: 'is-warn',
    info: 'is-info'
  };

  function pageHead(title, sub, tags) {
    var right = '';
    for (var i = 0; i < (tags || []).length; i++) {
      right += '<span class="tag ' + esc(tags[i].className || 'tag-plain') + '">'
             + esc(tags[i].text) + '</span>';
    }
    return '<div class="page-hd">'
         +   '<div><h1 class="page-title">' + icon('chart') + esc(title) + '</h1>'
         +     '<p class="page-sub">' + esc(sub) + '</p></div>'
         +   '<div class="btn-row">' + right + '</div>'
         + '</div>';
  }

  function card(title, body, options) {
    var opt = options || {};
    var head = '';
    if (title) {
      head = '<div class="card-hd"><div class="ch-title">'
           + (opt.icon ? icon(opt.icon) : '') + esc(title) + '</div>'
           + (opt.tag ? '<span class="tag tag-blue">' + esc(opt.tag) + '</span>' : '')
           + '</div>';
    }
    return '<div class="card"' + (opt.id ? ' id="' + esc(opt.id) + '"' : '') + '>'
         +   head
         +   '<div class="card-bd">' + body + '</div>'
         + '</div>';
  }

  function stat(item) {
    var tone = TONE_CLASS[item.tone] || '';
    return '<div class="stat">'
         +   '<div class="s-label">' + esc(item.label) + '</div>'
         +   '<div class="s-value ' + tone + '">' + esc(item.value)
         +     (item.unit ? '<span class="s-unit">' + esc(item.unit) + '</span>' : '')
         +   '</div>'
         +   '<div class="s-note">' + esc(item.note || '') + '</div>'
         + '</div>';
  }

  function statGrid(items) {
    var html = '';
    for (var i = 0; i < (items || []).length; i++) {
      html += stat(items[i]);
    }
    return '<div class="stats-grid">' + html + '</div>';
  }

  function cell(value, type) {
    if (value === null || value === undefined || value === '') {
      return '<td class="num">—</td>';
    }
    if (type === 'int') {
      return '<td class="num">' + esc(fmt.int(value)) + '</td>';
    }
    if (type === 'pct') {
      return '<td class="num">' + esc(fmt.pct(value)) + '</td>';
    }
    if (type === 'signed') {
      var n = fmt.num(value);
      var cls = n === null || n === 0 ? '' : (n < 0 ? 'neg' : 'pos');
      return '<td class="num ' + cls + '">' + esc(fmt.signed(value)) + '</td>';
    }
    if (type === 'date') {
      return '<td class="num">' + esc(fmt.shortDate(value)) + '</td>';
    }
    if (type === 'status') {
      return '<td><span class="tag tag-plain">' + esc(value) + '</span></td>';
    }
    return '<td>' + esc(value) + '</td>';
  }

  function table(spec) {
    var columns = spec.columns || [];
    var rows = spec.rows || [];
    if (!rows.length) {
      return empty(spec.empty || '暂无数据');
    }

    var head = '';
    for (var c = 0; c < columns.length; c++) {
      var num = columns[c].type === 'int' || columns[c].type === 'pct'
             || columns[c].type === 'signed' || columns[c].type === 'date';
      head += '<th' + (num ? ' class="num"' : '') + '>' + esc(columns[c].label) + '</th>';
    }

    var body = '';
    for (var r = 0; r < rows.length; r++) {
      body += '<tr>';
      for (var k = 0; k < columns.length; k++) {
        body += cell(rows[r][columns[k].key], columns[k].type);
      }
      body += '</tr>';
    }

    var note = '';
    if (spec.total && spec.truncated) {
      note = '<p class="help">共 ' + fmt.int(spec.total) + ' 行，此处显示前 '
           + fmt.int(rows.length) + ' 行；完整内容见下载文件。</p>';
    } else if (spec.note) {
      note = '<p class="help">' + esc(spec.note) + '</p>';
    }

    return '<div class="table-wrap"><table class="table"><thead><tr>' + head
         + '</tr></thead><tbody>' + body + '</tbody></table></div>' + note;
  }

  function tabs(items, activeId) {
    var html = '<div class="seg seg-tabs" role="tablist">';
    for (var i = 0; i < (items || []).length; i++) {
      var on = items[i].id === activeId;
      html += '<button class="seg-tab' + (on ? ' is-active' : '') + '" type="button"'
            + ' role="tab" aria-selected="' + (on ? 'true' : 'false') + '"'
            + ' data-tab="' + esc(items[i].id) + '">' + esc(items[i].label) + '</button>';
    }
    return html + '</div>';
  }

  function warnings(list) {
    var html = '';
    for (var i = 0; i < (list || []).length; i++) {
      var level = list[i].level === 'error' ? ' alert-danger' : ' alert-warn';
      html += '<div class="alert' + level + '"><div class="alert-title">'
            + icon(list[i].level === 'error' ? 'alert' : 'info') + ' 注意</div>'
            + '<p>' + esc(list[i].text) + '</p></div>';
    }
    return html;
  }

  function empty(text) {
    return '<div class="alert alert-warn"><p>' + esc(text) + '</p></div>';
  }

  function outputBar(outputs) {
    var html = '';
    for (var i = 0; i < (outputs || []).length; i++) {
      var item = outputs[i];
      html += '<a class="btn btn-download" href="' + esc(item.url) + '" download>'
            + icon('download') + esc(item.name) + '</a>';
      if (item.size) {
        html += '<span class="tag tag-plain">' + esc(fmt.size(item.size)) + '</span>';
      }
    }
    if (!html) { return empty('本次没有产生文件，请查看告警。'); }
    return '<div class="result-actions"><span class="ra-label">产物</span>'
         +   '<div class="btn-row">' + html + '</div></div>';
  }

  function errorBanner(message, log) {
    var html = '<div class="alert alert-danger" role="alert">'
             +   '<div class="alert-title">' + icon('alert') + ' 未能完成</div>'
             +   '<p>' + esc(message || '未知错误') + '</p>';
    if (log) {
      html += '<div class="btn-row"><button class="btn btn-sm" id="btnErrLog" type="button"'
            + ' aria-expanded="false">查看详细日志</button></div>'
            + '<pre class="alert-pre" id="errLog" hidden>' + esc(log) + '</pre>';
    }
    return html + '</div>';
  }

  function bindErrorBanner(root) {
    var btn = root.querySelector('#btnErrLog');
    var pre = root.querySelector('#errLog');
    if (!btn || !pre) { return; }
    HLH.dom.on(btn, 'click', function () {
      var open = pre.hidden;
      pre.hidden = !open;
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      btn.textContent = open ? '收起详细日志' : '查看详细日志';
    });
  }

  function format(value, type) {
    if (value === null || value === undefined || value === '') { return '—'; }
    if (type === 'int') { return fmt.int(value); }
    if (type === 'pct') { return fmt.pct(value); }
    if (type === 'signed') { return fmt.signed(value); }
    if (type === 'date') { return fmt.shortDate(value); }
    return String(value);
  }

  HLH.comp = {
    pageHead: pageHead,
    card: card,
    stat: stat,
    statGrid: statGrid,
    table: table,
    tabs: tabs,
    warnings: warnings,
    empty: empty,
    outputBar: outputBar,
    errorBanner: errorBanner,
    bindErrorBanner: bindErrorBanner,
    format: format
  };
}(window));

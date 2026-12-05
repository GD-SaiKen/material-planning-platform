/* 每日产能更新 HLH · 视图层（ES5，white-blue）
 * 只做“状态 -> HTML”，不发请求、不绑业务事件。
 */
(function (window, document) {
  'use strict';

  var HLH = window.HLH;
  var fmt = HLH.fmt;
  var esc = fmt.esc;
  var dom = HLH.dom;
  var icon = HLH.icon;

  var NUMBERS = ['01', '02', '03', '04'];

  var FALLBACK_SLOTS = [
    { key: 'master', label: '中宇产能表', note: '底稿 · 决定写入哪一天' },
    { key: 'qlbg', label: 'QLBG 欠料', note: '欠料 · 覆盖订单明细' },
    { key: 'tuyin', label: '齐套涂印 V2', note: '涂装 / 印刷齐套数' },
    { key: 'mes', label: 'MES 投产', note: '当班完工 · 按内容识别' }
  ];

  var running = false;
  var readyAll = false;

  function $(selector) { return document.querySelector(selector); }

  function slotsOf(state) {
    return (state && state.slots && state.slots.length) ? state.slots : FALLBACK_SLOTS;
  }

  function findFile(state, key, path) {
    var list = (state.candidates && state.candidates[key]) || [];
    for (var i = 0; i < list.length; i++) {
      if (list[i].path === path) { return list[i]; }
    }
    return null;
  }

  function syncRunButton() {
    var btn = $('#btnRun');
    if (!btn) { return; }
    btn.disabled = running || !readyAll || (HLH.runState && HLH.runState.isBusy());
    btn.innerHTML = running
      ? '正在生成…'
      : icon('play') + '开始生成';
  }

  // ------------------------------------------------------------- 源文件

  function renderSources(state) {
    var slots = slotsOf(state);
    var html = '';

    for (var i = 0; i < slots.length; i++) {
      var slot = slots[i];
      var key = slot.key;
      var picked = state.picked && state.picked[key] ? state.picked[key] : '';
      var list = (state.candidates && state.candidates[key]) || [];
      var options = '';

      if (!list.length) {
        options = '<option value="">（未找到，请上传）</option>';
      } else {
        var hasPicked = false;
        for (var j = 0; j < list.length; j++) {
          var item = list[j];
          var selected = item.path === picked;
          if (selected) { hasPicked = true; }
          options += '<option value="' + esc(item.path) + '"' + (selected ? ' selected' : '') + '>'
                   + esc(item.name) + '</option>';
        }
        if (picked && !hasPicked) {
          options = '<option value="' + esc(picked) + '" selected>' + esc(fmt.basename(picked)) + '</option>' + options;
        }
      }

      var chosen = findFile(state, key, picked);
      var meta = chosen ? (fmt.size(chosen.size) + ' · ' + chosen.mtime) : '未识别到文件';
      var tagClass = picked ? 'tag-green' : 'tag-orange';

      html += '<div class="source-row" data-slot="' + esc(key) + '">'
            +   '<div class="src-no">' + NUMBERS[i] + '</div>'
            +   '<div class="src-id">'
            +     '<div class="src-name">' + esc(slot.label) + '</div>'
            +     '<div class="src-note">' + esc(slot.note) + '</div>'
            +   '</div>'
            +   '<div class="src-pick">'
            +     '<label class="sr-only" for="sel-' + esc(key) + '">选择' + esc(slot.label) + '</label>'
            +     '<select class="select" id="sel-' + esc(key) + '" data-slot="' + esc(key) + '">' + options + '</select>'
            +     '<div class="src-meta" id="meta-' + esc(key) + '">' + esc(meta) + '</div>'
            +   '</div>'
            +   '<div class="src-state">'
            +     '<span class="tag ' + tagClass + '" id="state-' + esc(key) + '"><span class="dot"></span>'
            +       (picked ? '已就绪' : '缺失') + '</span>'
            +   '</div>'
            +   '<div class="src-act">'
            +     '<input class="sr-only" type="file" id="up-' + esc(key) + '" data-upload="' + esc(key) + '" accept=".xlsx,.xlsm">'
            +     '<label class="btn btn-sm" for="up-' + esc(key) + '">' + icon('upload') + '上传</label>'
            +   '</div>'
            +   '<div class="src-progress" id="progress-' + esc(key) + '" hidden><span></span></div>'
            + '</div>';
    }

    $('#sourceList').innerHTML = html;
  }

  function refreshSlot(state, key) {
    var picked = state.picked[key] || '';
    var chosen = findFile(state, key, picked);
    var tag = $('#state-' + key);
    var meta = $('#meta-' + key);

    if (tag) {
      tag.className = 'tag ' + (picked ? 'tag-green' : 'tag-orange');
      tag.innerHTML = '<span class="dot"></span>' + (picked ? '已就绪' : '缺失');
    }
    if (meta) {
      meta.textContent = chosen ? (fmt.size(chosen.size) + ' · ' + chosen.mtime) : '未识别到文件';
    }
  }

  function renderReady(state) {
    var slots = slotsOf(state);
    var missing = [];
    for (var i = 0; i < slots.length; i++) {
      if (!state.picked || !state.picked[slots[i].key]) {
        missing.push(slots[i].label);
      }
    }

    readyAll = missing.length === 0;
    var ready = slots.length - missing.length;

    var tag = $('#readyText');
    if (tag) {
      tag.className = 'tag ' + (readyAll ? 'tag-green' : 'tag-orange');
    }
    var label = $('#readyLabel');
    if (label) {
      label.textContent = readyAll
        ? '四份齐备 · 可以生成'
        : '缺少 ' + missing.length + ' 份：' + missing.join('、');
    }

    var badge = $('#menuReadyBadge');
    if (badge) {
      badge.textContent = ready + '/' + slots.length;
      badge.className = 'mi-badge' + (readyAll ? ' ok' : '');
    }

    syncRunButton();
    return readyAll;
  }

  function renderDirHint(state) {
    var hint = '源目录已识别';
    if (state.outdir) { hint += ' · 产物写到 ' + state.outdir; }
    if (state.outputName) { hint += ' · 本次将生成 ' + state.outputName; }
    $('#dirHint').textContent = hint;
  }

  // ------------------------------------------------------------- 状态与进度

  function setStatus(text, tone) {
    var el = $('#runStatus');
    el.textContent = text;
    el.className = 'run-status' + (tone ? ' is-' + tone : '');
  }

  function setBusy(busy) {
    running = !!busy;
    var progress = $('#runProgress');
    if (progress) { progress.hidden = !busy; }
    syncRunButton();
  }

  function setProgress(key, ratio) {
    var box = $('#progress-' + key);
    if (!box) { return; }
    var bar = box.firstChild;
    if (ratio === null || ratio === undefined) {
      box.hidden = true;
      if (bar) { bar.style.width = '0'; }
      return;
    }
    box.hidden = false;
    if (bar) { bar.style.width = Math.max(2, Math.round(ratio * 100)) + '%'; }
    var tag = $('#state-' + key);
    if (tag) {
      tag.className = 'tag tag-blue';
      tag.innerHTML = '<span class="dot"></span>上传 ' + Math.round(ratio * 100) + '%';
    }
  }

  function showError(message, log) {
    var box = $('#errorBox');
    var html = '<div class="alert-title">' + icon('alert') + ' 未能生成</div>'
             + '<p>' + esc(message || '未知错误') + '</p>';
    if (log) {
      html += '<div class="btn-row">'
            +   '<button class="btn btn-sm" id="btnErrLog" type="button" aria-expanded="false" aria-controls="errLog">查看详细日志</button>'
            + '</div>'
            + '<pre class="alert-pre" id="errLog" hidden></pre>';
    }
    box.className = 'alert alert-danger';
    box.innerHTML = html;
    box.hidden = false;

    if (log) {
      var pre = $('#errLog');
      pre.textContent = log;
      dom.on($('#btnErrLog'), 'click', function () {
        var open = pre.hidden;
        pre.hidden = !open;
        this.setAttribute('aria-expanded', open ? 'true' : 'false');
        this.textContent = open ? '收起详细日志' : '查看详细日志';
      });
    }
  }

  function clearError() {
    var box = $('#errorBox');
    box.hidden = true;
    box.innerHTML = '';
  }

  // ------------------------------------------------------------- 结果

  function cell(value, className) {
    var cls = 'num' + (className ? ' ' + className : '');
    if (value === null || value === undefined) {
      return '<td class="' + cls + '">—</td>';
    }
    return '<td class="' + cls + '">' + esc(value) + '</td>';
  }

  function behindClass(value) {
    var n = fmt.num(value);
    if (n === null || n === 0) { return ''; }
    return n < 0 ? 'neg' : 'pos';
  }

  function behindCell(value) {
    return cell(fmt.int(value), behindClass(value));
  }

  function table(headers, rows) {
    var html = '<div class="table-wrap"><table class="table"><thead><tr>';
    for (var i = 0; i < headers.length; i++) {
      html += '<th class="num">' + esc(headers[i]) + '</th>';
    }
    html += '</tr></thead><tbody>';
    for (var r = 0; r < rows.length; r++) {
      html += '<tr>' + rows[r] + '</tr>';
    }
    html += '</tbody></table></div>';
    return html;
  }

  function readyRows(rows) {
    var out = [];
    for (var i = 0; i < rows.length; i++) {
      var row = rows[i];
      out.push(
        '<td>' + esc(row.name) + '</td>'
        + cell(fmt.int(row.today))
        + cell(fmt.int(row.cum))
        + cell(fmt.int(row.need))
        + behindCell(row.behind)
        + cell(fmt.pct(row.importRate))
        + cell(fmt.shortDate(row.windowEnd))
      );
    }
    return out;
  }

  function outputRows(rows) {
    var out = [];
    for (var i = 0; i < rows.length; i++) {
      var row = rows[i];
      out.push(
        '<td>' + esc(row.name) + '</td>'
        + cell(fmt.int(row.done))
        + cell(fmt.int(row.plan))
        + cell(fmt.pct(row.rate))
        + behindCell(row.behind)
        + cell(fmt.int(row.workdays))
      );
    }
    return out;
  }

  function statCard(label, value, unit, note, tone) {
    return '<div class="stat">'
         +   '<div class="s-label">' + esc(label) + '</div>'
         +   '<div class="s-value' + (tone ? ' is-' + tone : '') + '">' + esc(value)
         +     (unit ? '<span class="s-unit">' + esc(unit) + '</span>' : '')
         +   '</div>'
         +   '<div class="s-note">' + esc(note) + '</div>'
         + '</div>';
  }

  function renderResult(view) {
    var meta = view.meta || {};
    var summary = view.summary || {};
    var result = $('#result');
    result.hidden = false;

    var targetDate = meta.targetDate || dateFromName(meta.outputName);

    $('#resultEyebrow').textContent = view.skipped ? '未重算' : '核算完成';
    $('#resultTitle').textContent = targetDate
      ? '中宇产能表 · ' + targetDate
      : '中宇产能表';

    if (view.skipped) {
      $('#resultMeta').textContent = view.reason || '产物已存在，未重算';
    } else {
      var bits = [];
      if (meta.newColumnDate) { bits.push('写入 ' + fmt.shortDate(meta.newColumnDate) + ' 一列'); }
      if (meta.targetDate) { bits.push('考核日 ' + fmt.shortDate(meta.targetDate)); }
      if (view.elapsed) { bits.push('用时 ' + fmt.duration(view.elapsed)); }
      if (meta.schedule) { bits.push(meta.schedule === 'single' ? '单休' : '双休'); }
      $('#resultMeta').textContent = bits.join(' · ');
    }

    var kpiHtml = '';
    if (!view.skipped) {
      var rate = fmt.num(summary.outputRate);
      var behind = fmt.num(summary.frontBehind);
      kpiHtml += statCard('齐料 · 当日', fmt.int(summary.frontToday), '套', '前工序 6 项', '');
      kpiHtml += statCard('组装产出 · 当日', fmt.int(summary.outputDone), '套', 'SP / BC / LP 合计', '');
      kpiHtml += statCard('组装达成率', fmt.pct(summary.outputRate), '', '产出 ÷ 计划',
        rate !== null && rate >= 100 ? 'success' : '');
      kpiHtml += statCard('齐料缺口 · 前工序', fmt.int(summary.frontBehind), '套', '负数表示还差',
        behind !== null && behind < 0 ? 'danger' : 'success');
    }
    $('#kpiRow').innerHTML = kpiHtml;

    var note = '';
    if (view.skipped) {
      note = 'output 里已经有同名产物。确认要覆盖，就点「强制重算」，或勾选上面的「强制重算」再生成一次。';
    } else {
      var tuyinBits = [];
      for (var t = 0; t < (view.tuyin || []).length; t++) {
        tuyinBits.push(view.tuyin[t].name + ' ' + fmt.int(view.tuyin[t].today));
      }
      note = '齐料缺口 = 应完成 − 已完成，负数表示还差。'
           + (tuyinBits.length ? ' 涂印当日：' + tuyinBits.join(' / ') + '。' : '')
           + ' 明细见下方。';
    }
    $('#resultNote').textContent = note;

    var download = $('#btnDownload');
    var openDir = $('#btnOpenDir');
    var force = $('#btnForce');

    if (meta.outputExists && meta.outputName) {
      download.href = HLH.api.downloadUrl(meta.outputName);
      download.hidden = false;
      openDir.hidden = false;
    } else {
      download.hidden = true;
      openDir.hidden = true;
    }
    force.hidden = !view.skipped;
  }

  function dateFromName(name) {
    var match = /(20\d{6})/.exec(name || '');
    if (!match) { return ''; }
    var raw = match[1];
    return raw.slice(0, 4) + '-' + raw.slice(4, 6) + '-' + raw.slice(6, 8);
  }

  function block(title, hint, body) {
    return '<div class="card">'
         +   '<div class="card-hd"><div class="ch-title">' + esc(title) + '</div>'
         +     (hint ? '<span class="tag tag-plain">' + esc(hint) + '</span>' : '')
         +   '</div>'
         +   '<div class="card-bd">' + body + '</div>'
         + '</div>';
  }

  function renderDetail(view) {
    var detail = $('#detail');
    var body = $('#detailBody');

    if (view.skipped) {
      detail.hidden = true;
      body.innerHTML = '';
      return;
    }

    var html = '';
    var ready = view.ready || [];
    var tuyin = view.tuyin || [];
    var output = view.output || [];

    if (ready.length) {
      html += block('齐料 · 前工序', '单位：套 · 窗口至 = 考核日 + 提前期',
        table(['部门', '当日', '累计', '应完成', '缺口', '导入达成率', '窗口至'], readyRows(ready)));
    }
    if (tuyin.length) {
      html += block('涂装 / 印刷', '当日取自齐套涂印 V2',
        table(['部门', '当日', '累计', '应完成', '缺口', '导入达成率', '窗口至'], readyRows(tuyin)));
    }
    if (output.length) {
      html += block('组装产出', 'MES 当班完工',
        table(['车间', '当日完工', '计划', '达成率', '落后', '上班天数'], outputRows(output)));
    }

    var sync = view.sync || {};
    var items = [
      ['QLBG 工单', fmt.int(sync.qlbgOrders)],
      ['欠料写回', fmt.int(sync.overlayRows) + ' 行'],
      ['清空欠料', fmt.int(sync.clearedRows) + ' 行'],
      ['新单追加', fmt.int(sync.appended)],
      ['标记已投', fmt.int(sync.marked)],
      ['入库回填', '涂装 ' + fmt.int(sync.inboundTuyin) + ' · 印刷 ' + fmt.int(sync.inboundYin)],
      ['Excel 重算', sync.recalc || '未执行'],
      ['跳过老单', fmt.int(sync.skippedOld)]
    ];
    var syncHtml = '';
    for (var s = 0; s < items.length; s++) {
      syncHtml += '<div class="ig-item">'
               +   '<div class="ig-label">' + esc(items[s][0]) + '</div>'
               +   '<div class="ig-value">' + esc(items[s][1]) + '</div>'
               + '</div>';
    }
    html += block('订单明细同步', '写回的是副本，原始底稿未被修改',
      '<div class="info-grid sync-grid">' + syncHtml + '</div>');

    var warnings = view.warnings || [];
    if (warnings.length) {
      var list = '';
      for (var w = 0; w < warnings.length; w++) {
        list += '<li>' + esc(warnings[w]) + '</li>';
      }
      html += '<div class="alert alert-warn"><div class="alert-title">注意</div><ul>' + list + '</ul></div>';
    }

    if (view.log) {
      html += '<div class="card"><div class="card-bd">'
            +   '<button class="btn btn-sm" id="btnLog" type="button" aria-expanded="false" aria-controls="logBody">'
            +     icon('list') + '查看运行日志</button>'
            +   '<pre class="log-pre" id="logBody" hidden></pre>'
            + '</div></div>';
    }

    body.innerHTML = html;
    detail.hidden = false;

    if (view.log) {
      var pre = $('#logBody');
      pre.textContent = view.log;
      dom.on($('#btnLog'), 'click', function () {
        var open = pre.hidden;
        pre.hidden = !open;
        this.setAttribute('aria-expanded', open ? 'true' : 'false');
        this.innerHTML = (open ? icon('list') + '收起运行日志' : icon('list') + '查看运行日志');
      });
    }
  }

  function scrollToResult() {
    var el = $('#result');
    var view = document.querySelector('.view');
    if (!el) { return; }
    if (view && view.scrollTo) {
      var top = el.getBoundingClientRect().top - view.getBoundingClientRect().top + view.scrollTop - 16;
      view.scrollTo(0, Math.max(0, top));
      return;
    }
    var fallback = el.getBoundingClientRect().top + (window.pageYOffset || 0) - 16;
    window.scrollTo(0, fallback);
  }

  HLH.ui = {
    renderSources: renderSources,
    refreshSlot: refreshSlot,
    renderReady: renderReady,
    renderDirHint: renderDirHint,
    setStatus: setStatus,
    setBusy: setBusy,
    setProgress: setProgress,
    showError: showError,
    clearError: clearError,
    renderResult: renderResult,
    renderDetail: renderDetail,
    scrollToResult: scrollToResult
  };
}(window, document));

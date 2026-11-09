/* 物控计划平台 · 数据源（ES5）
 * 一个工作目录，所有页面共用：列文件、标用途、上传覆盖同名文件。
 */
(function (window, document) {
  'use strict';

  var HLH = window.HLH = window.HLH || {};
  var views = HLH.views = HLH.views || {};
  var comp = HLH.comp;
  var api = HLH.api;
  var dom = HLH.dom;
  var fmt = HLH.fmt;
  var esc = fmt.esc;

  var root = null;

  function $(selector) { return root ? root.querySelector(selector) : null; }

  function usageText(usedBy) {
    if (!usedBy || !usedBy.length) { return '未被任何页面引用'; }
    var labels = [];
    for (var i = 0; i < usedBy.length; i++) {
      if (labels.indexOf(usedBy[i].label) === -1) { labels.push(usedBy[i].label); }
    }
    return labels.join(' / ');
  }

  function fileTable(files) {
    var columns = [
      { key: 'name', label: '文件名' },
      { key: 'dateText', label: '日期' },
      { key: 'sizeText', label: '大小' },
      { key: 'mtime', label: '修改时间' },
      { key: 'usage', label: '被哪些页面使用' }
    ];
    var rows = [];
    for (var i = 0; i < files.length; i++) {
      var d = files[i].date || '';
      rows.push({
        name: files[i].name,
        dateText: d ? d.slice(0, 4) + '-' + d.slice(4, 6) + '-' + d.slice(6, 8) : '',
        sizeText: fmt.size(files[i].size),
        mtime: files[i].mtime,
        usage: usageText(files[i].usedBy)
      });
    }
    return comp.table({ columns: columns, rows: rows, empty: '工作目录里还没有 .xlsx 文件。' });
  }

  function slotSummary(modules) {
    var html = '';
    for (var i = 0; i < modules.length; i++) {
      var m = modules[i];
      var items = '';
      for (var s = 0; s < m.slots.length; s++) {
        items += '<div class="ig-item"><div class="ig-label">' + esc(m.label) + ' · '
              + esc(m.slots[s].label) + '</div><div class="ig-value">'
              + esc(m.slots[s].note) + '</div></div>';
      }
      html += comp.card(m.label + ' 需要的数据源',
        '<div class="info-grid">' + items + '</div>',
        { icon: 'folder', tag: m.ready ? '已接入' : '未就绪' });
    }
    return html;
  }

  function render(data) {
    var dirTag = $('#srcDirTag');
    if (dirTag) { dirTag.textContent = data.dir; }

    var body = $('#srcBody');
    if (!body) { return; }

    var upload = '<div class="field-row">'
      + '<div class="field"><label class="field-label" for="srcDir">工作目录</label>'
      + '<input class="input" id="srcDir" type="text" value="' + esc(data.dir) + '"></div>'
      + '<button class="btn" id="srcRescan" type="button">'
      +   HLH.icon('refresh') + '扫描</button>'
      + '<input class="sr-only" type="file" id="srcUpload" accept=".xlsx,.xlsm">'
      + '<label class="btn btn-primary" for="srcUpload">'
      +   HLH.icon('upload') + '上传文件</label>'
      + '</div>'
      + '<p class="help" id="srcHint">上传会覆盖同名文件；源表只读，生成时永远写新副本。</p>';

    body.innerHTML = comp.card('工作目录', upload, { icon: 'folder' })
      + comp.card('目录里的文件（' + data.files.length + '）', fileTable(data.files),
                  { icon: 'file-spreadsheet' })
      + slotSummary(data.modules || []);

    dom.on($('#srcRescan'), 'click', function () {
      var dir = $('#srcDir').value;
      api.moduleScan(dir, 'daily', function (err) {
        if (err) { alert(err.message || '扫描失败'); return; }
        load();
      });
    });

    dom.on($('#srcUpload'), 'change', function (event) {
      var file = event.target.files && event.target.files[0];
      if (!file) { return; }
      var hint = $('#srcHint');
      hint.textContent = '正在上传 ' + file.name + ' …';
      api.upload(file, data.dir, null, function (err) {
        if (err) { hint.textContent = err.message || '上传失败'; return; }
        hint.textContent = '已上传 ' + file.name;
        load();
      });
    });
  }

  function load() {
    api.sources(function (err, data) {
      render((!err && data) || { dir: '（读取失败）', files: [], modules: HLH.modules || [] });
    });
  }

  function mount(container) {
    root = container;
    load();
  }

  function unmount() { root = null; }

  views.sources = { mount: mount, unmount: unmount };
}(window, document));

/* 物控计划平台 · 运行记录（ES5） */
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
  var filter = '';

  function $(selector) { return root ? root.querySelector(selector) : null; }

  function moduleOptions() {
    var html = '<option value="">全部模块</option>';
    for (var i = 0; i < (HLH.modules || []).length; i++) {
      var m = HLH.modules[i];
      html += '<option value="' + esc(m.key) + '"'
            + (filter === m.key ? ' selected' : '') + '>' + esc(m.label) + '</option>';
    }
    return html;
  }

  function rows(entries) {
    var out = [];
    for (var i = 0; i < entries.length; i++) {
      var item = entries[i];
      out.push({
        time: item.time,
        module: item.module,
        status: item.ok ? '成功' : '失败',
        elapsed: item.elapsed,
        files: (item.files || []).join('、'),
        outputs: (item.outputs || []).join('、'),
        error: item.error || ''
      });
    }
    return out;
  }

  function render(entries) {
    var body = $('#runsBody');
    var count = $('#runsCount');
    if (count) { count.textContent = '最近 ' + entries.length + ' 条'; }
    if (!body) { return; }

    var control = '<div class="field-row">'
      + '<div class="field"><label class="field-label" for="runsModule">模块</label>'
      + '<select class="select" id="runsModule">' + moduleOptions() + '</select></div>'
      + '<button class="btn" id="runsRefresh" type="button">'
      +   HLH.icon('refresh') + '刷新</button>'
      + '</div>';

    var columns = [
      { key: 'time', label: '时间' },
      { key: 'module', label: '模块' },
      { key: 'status', label: '结果', type: 'status' },
      { key: 'elapsed', label: '耗时(秒)', type: 'int' },
      { key: 'files', label: '输入文件' },
      { key: 'outputs', label: '产物' },
      { key: 'error', label: '错误摘要' }
    ];

    body.innerHTML = comp.card('筛选', control, { icon: 'list' })
      + comp.card('最近的运行', comp.table({
          columns: columns,
          rows: rows(entries),
          empty: '还没有运行记录。第一次运行后这里会出现一行。'
        }), { icon: 'history' });

    dom.on($('#runsRefresh'), 'click', load);
    dom.on($('#runsModule'), 'change', function (event) {
      filter = event.target.value;
      load();
    });
  }

  function load() {
    api.runs(filter, 100, function (err, data) {
      render((!err && data && data.runs) || []);
    });
  }

  function mount(container) {
    root = container;
    load();
  }

  function unmount() { root = null; }

  views.runs = { mount: mount, unmount: unmount };
}(window, document));

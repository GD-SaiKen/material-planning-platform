/* 物控计划平台 · 模块页共享运行器（ES5）
 * 三个新页面共用：数据源卡 -> 参数卡 -> 运行 -> KPI/表格/告警/下载。
 * 页面差异只在 cfg：标题、结果补充说明。
 */
(function (window, document) {
  'use strict';

  var HLH = window.HLH = window.HLH || {};
  var comp = HLH.comp;
  var api = HLH.api;
  var dom = HLH.dom;
  var fmt = HLH.fmt;
  var esc = fmt.esc;
  var icon = HLH.icon;

  function el(root, selector) { return root ? root.querySelector(selector) : null; }

  function optionField(opt) {
    var id = 'opt-' + opt.key;
    if (opt.type === 'checkbox') {
      return '<label class="check" for="' + id + '"><input type="checkbox" id="' + id + '"'
        + (opt.default ? ' checked' : '') + '><span>' + esc(opt.label)
        + (opt.hint ? '<em>' + esc(opt.hint) + '</em>' : '') + '</span></label>';
    }
    var control;
    if (opt.type === 'select') {
      var choices = '';
      for (var i = 0; i < (opt.choices || []).length; i++) {
        choices += '<option value="' + esc(opt.choices[i][0]) + '">'
                 + esc(opt.choices[i][1]) + '</option>';
      }
      control = '<select class="select" id="' + id + '">' + choices + '</select>';
    } else if (opt.type === 'date' || opt.type === 'month' || opt.type === 'number') {
      control = '<input class="input" id="' + id + '" type="' + opt.type + '">';
    } else {
      control = '<input class="input" id="' + id + '" type="text" autocomplete="off">';
    }
    return '<div class="field"><label class="field-label" for="' + id + '">'
         + esc(opt.label) + '</label>' + control
         + (opt.hint ? '<p class="help">' + esc(opt.hint) + '</p>' : '') + '</div>';
  }

  function readOptions(spec) {
    var out = {};
    var opts = (spec && spec.options) || [];
    for (var i = 0; i < opts.length; i++) {
      var node = document.getElementById('opt-' + opts[i].key);
      if (!node) { continue; }
      if (opts[i].type === 'checkbox') {
        out[opts[i].key] = !!node.checked;
      } else if (opts[i].type === 'number') {
        out[opts[i].key] = node.value ? Number(node.value) : null;
      } else {
        out[opts[i].key] = node.value;
      }
    }
    return out;
  }

  function slotsHtml(slots, picked, candidates) {
    var html = '';
    for (var i = 0; i < slots.length; i++) {
      var slot = slots[i];
      var list = candidates[slot.key] || [];
      var chosen = picked[slot.key] || '';
      var options = '';
      if (!list.length) {
        options = '<option value="">（未找到，请上传）</option>';
      } else {
        for (var j = 0; j < list.length; j++) {
          options += '<option value="' + esc(list[j].path) + '"'
                   + (list[j].path === chosen ? ' selected' : '') + '>'
                   + esc(list[j].name) + '</option>';
        }
      }
      html += '<div class="source-row">'
            +   '<div class="src-no">' + fmt.pad2(i + 1) + '</div>'
            +   '<div class="src-id"><div class="src-name">' + esc(slot.label) + '</div>'
            +     '<div class="src-note">' + esc(slot.note) + '</div></div>'
            +   '<div class="src-pick"><select class="select" data-slot="' + esc(slot.key) + '">'
            +     options + '</select></div>'
            +   '<div class="src-state"><span class="tag '
            +     (chosen ? 'tag-green' : 'tag-orange') + '"><span class="dot"></span>'
            +     (chosen ? '已就绪' : '缺失') + '</span></div>'
            +   '<div class="src-act">'
            +     '<input class="sr-only" type="file" id="up-' + esc(slot.key)
            +       '" data-upload="' + esc(slot.key) + '" accept=".xlsx,.xlsm">'
            +     '<label class="btn btn-sm" for="up-' + esc(slot.key) + '">'
            +       icon('upload') + '上传</label>'
            +   '</div>'
            + '</div>';
    }
    return html || comp.empty('本模块没有定义数据源槽位。');
  }

  function kpiHtml(view) {
    var kpis = (view.summary && view.summary.kpis) || [];
    if (!kpis.length) { return ''; }
    var items = [];
    for (var i = 0; i < kpis.length; i++) {
      items.push({
        label: kpis[i].label,
        value: comp.format(kpis[i].value, kpis[i].type || 'int'),
        unit: kpis[i].unit,
        note: kpis[i].note,
        tone: kpis[i].tone
      });
    }
    return comp.statGrid(items);
  }

  function tablesHtml(view) {
    var tables = view.tables || [];
    if (!tables.length) {
      return comp.empty('本次没有可展示的明细。下载文件可看完整内容。');
    }

    var bar = '';
    var panels = '';
    for (var i = 0; i < tables.length; i++) {
      var t = tables[i];
      bar += '<button class="seg-tab' + (i === 0 ? ' is-active' : '')
           + '" type="button" role="tab" data-tab="' + esc(t.id) + '"'
           + ' aria-selected="' + (i === 0 ? 'true' : 'false') + '">'
           + esc(t.title) + '</button>';
      panels += '<div class="card" data-panel="' + esc(t.id) + '"'
              + (i === 0 ? '' : ' hidden') + '>'
              +   '<div class="card-hd"><div class="ch-title">' + esc(t.title)
              +     '</div><span class="tag tag-plain">共 ' + fmt.int(t.total) + ' 行</span></div>'
              +   '<div class="card-bd">' + comp.table({
                    columns: t.columns, rows: t.rows, empty: t.empty,
                    note: t.note, total: t.total, truncated: t.truncated
                  }) + '</div>'
              + '</div>';
    }
    return '<div class="seg seg-tabs" role="tablist">' + bar + '</div>' + panels;
  }

  function bindTabs(root) {
    var buttons = root.querySelectorAll('[data-tab]');
    dom.each(buttons, function (btn) {
      dom.on(btn, 'click', function () {
        var id = btn.getAttribute('data-tab');
        dom.each(root.querySelectorAll('[data-tab]'), function (other) {
          var active = other.getAttribute('data-tab') === id;
          other.className = 'seg-tab' + (active ? ' is-active' : '');
          other.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        dom.each(root.querySelectorAll('[data-panel]'), function (panel) {
          panel.hidden = panel.getAttribute('data-panel') !== id;
        });
      });
    });
  }

  function renderResult(root, view, cfg) {
    var box = el(root, '#' + cfg.resultId);
    if (!box) { return; }

    if (!view.ok) {
      box.innerHTML = comp.errorBanner(view.error || '运行失败', view.log);
      comp.bindErrorBanner(box);
      return;
    }

    var html = kpiHtml(view);
    if (cfg.resultNote) {
      html += '<p class="result-note">' + esc(cfg.resultNote(view)) + '</p>';
    }
    html += tablesHtml(view);
    html += comp.warnings(view.warnings);
    html += comp.outputBar(view.outputs);
    box.innerHTML = html;
    bindTabs(box);
    if (cfg.onResult) { cfg.onResult(view); }
  }

  function setStatus(root, text, tone) {
    var node = el(root, '[data-status]');
    if (!node) { return; }
    node.textContent = text;
    node.className = 'run-status' + (tone ? ' is-' + tone : '');
  }

  function mount(root, key, cfg) {
    var spec = null;
    var list = HLH.modules || [];
    for (var i = 0; i < list.length; i++) {
      if (list[i].key === key) { spec = list[i]; }
    }

    var body = el(root, '#' + cfg.bodyId);
    var state = { dir: '', picked: {}, candidates: {}, slots: [], options: [] };
    var mounted = true;
    var loadSequence = 0;
    var uploadSequence = 0;
    var timerId = null;
    var runUnsubscribe = null;
    var readyForRun = false;
    var engineReady = true;

    body.innerHTML = comp.card('数据源', '<div id="mp-sources">加载中…</div>',
                       { icon: 'folder', tag: '第 1 步' })
      + comp.card('参数', '<div id="mp-params"></div>', { icon: 'target', tag: '第 2 步' })
      + '<div class="card"><div class="card-bd"><div class="run-row">'
      +   '<button class="btn btn-primary btn-lg" type="button" id="mp-run" disabled>'
      +     icon('play') + '开始运行</button>'
      +   '<p class="run-status" data-status role="status" aria-live="polite">等待识别源文件</p>'
      + '</div></div></div>'
      + '<div id="' + esc(cfg.resultId) + '"></div>';

    function missingText() {
      var missing = [];
      for (var i = 0; i < state.slots.length; i++) {
        if (state.slots[i].required !== false && !state.picked[state.slots[i].key]) {
          missing.push(state.slots[i].label);
        }
      }
      return missing.join('、');
    }

    function renderSources(data) {
      state.dir = data.dir || state.dir;
      state.slots = data.slots || [];
      state.picked = data.picked || {};
      state.candidates = data.candidates || {};
      state.options = data.options || (spec && spec.options) || [];
      readyForRun = data.ready !== false;
      engineReady = data.engineReady !== false;
      el(root, '#mp-sources').innerHTML = slotsHtml(state.slots, state.picked, state.candidates);

      var params = '';
      for (var k = 0; k < state.options.length; k++) {
        params += optionField(state.options[k]);
      }
      el(root, '#mp-params').innerHTML = params || '<p class="help">本模块没有额外参数。</p>';

      var ready = readyForRun;
      var btn = el(root, '#mp-run');
      if (btn) {
        btn.disabled = !ready || !engineReady
          || (HLH.runState && HLH.runState.isBusy());
      }
      setStatus(root, data.engineReady === false ? '引擎未安装，暂不能运行'
        : (ready ? '源文件已就绪' : '还缺：' + missingText()), ready ? 'ok' : 'err');
      renderTask(HLH.runState.get(key), HLH.runState.active());
    }

    function stopTimer() {
      if (timerId) {
        window.clearInterval(timerId);
        timerId = null;
      }
    }

    function startTimer(task) {
      stopTimer();
      timerId = window.setInterval(function () {
        if (!mounted || !task || task.status !== 'running') {
          stopTimer();
          return;
        }
        setStatus(root, '正在运行 · 已用时 ' + fmt.duration(
          (new Date().getTime() - task.startedAt) / 1000), 'busy');
      }, 1000);
      setStatus(root, '正在运行 · 已用时 ' + fmt.duration(
        (new Date().getTime() - task.startedAt) / 1000), 'busy');
    }

    function renderTask(task, activeTask) {
      var btn = el(root, '#mp-run');
      if (task && task.status === 'running') {
        if (btn) { btn.disabled = true; }
        startTimer(task);
        return;
      }

      stopTimer();
      if (btn) { btn.disabled = !readyForRun || !engineReady || !!activeTask; }
      if (task && task.status === 'error') {
        var error = task.error || task.result || {};
        setStatus(root, '运行失败', 'err');
        renderResult(root, {
          ok: false,
          error: error.message || error.error || '运行失败',
          log: error.log
        }, cfg);
      } else if (task && task.status === 'success' && task.result) {
        setStatus(root, '完成 · 用时 ' + fmt.duration(task.result.elapsed), 'ok');
        renderResult(root, task.result, cfg);
      }
      if (activeTask && (!task || activeTask.id !== task.id)) {
        setStatus(root, '其他模块正在运行，请等待完成', 'busy');
      } else if (!task && !activeTask) {
        setStatus(root, readyForRun ? '源文件已就绪' : '还缺：' + missingText(),
          readyForRun ? 'ok' : 'err');
      }
    }

    function load() {
      var sequence = ++loadSequence;
      api.moduleState(key, function (err, data) {
        if (!mounted || sequence !== loadSequence) { return; }
        if (err) {
          el(root, '#mp-sources').innerHTML =
            comp.errorBanner(err.message || '读取数据源失败');
          return;
        }
        renderSources(data);
      });
    }

    function run() {
      if (HLH.runState.isBusy()) {
        setStatus(root, '已有任务正在运行，请等待完成', 'busy');
        return;
      }
      var payload = {
        files: state.picked,
        options: readOptions({ options: state.options })
      };
      el(root, '#' + cfg.resultId).innerHTML = '';
      var task = HLH.runState.start(key, payload, function (done) {
        api.moduleRun(key, payload, done);
      });
      if (!task) {
        setStatus(root, '已有任务正在运行，请等待完成', 'busy');
      }
    }

    dom.on(el(root, '#mp-run'), 'click', run);

    dom.on(el(root, '#mp-sources'), 'change', function (event) {
      var target = event.target || event.srcElement;
      if (!target) { return; }
      if (target.tagName === 'SELECT') {
        state.picked[target.getAttribute('data-slot')] = target.value;
        var btn = el(root, '#mp-run');
        if (btn) {
          btn.disabled = (HLH.runState && HLH.runState.isBusy())
            || missingText() !== '';
        }
        setStatus(root, missingText() ? '还缺：' + missingText() : '源文件已就绪',
                  missingText() ? 'err' : 'ok');
      } else if (target.type === 'file') {
        var file = target.files && target.files[0];
        var slot = target.getAttribute('data-upload');
        var uploadId = ++uploadSequence;
        target.value = '';
        if (!file) { return; }
        setStatus(root, '正在上传 ' + file.name + ' …', 'busy');
        api.upload(file, state.dir, null, function (err, data) {
          if (!mounted || uploadId !== uploadSequence) { return; }
          if (err) { setStatus(root, err.message || '上传失败', 'err'); return; }
          state.picked[slot] = data.path;
          load();
        });
      }
    });

    runUnsubscribe = HLH.runState.subscribe(key, renderTask);
    load();
    HLH.modulePage.current = {
      root: root,
      key: key,
      reload: load,
      cleanup: function () {
        mounted = false;
        loadSequence++;
        uploadSequence++;
        stopTimer();
        if (runUnsubscribe) {
          runUnsubscribe();
          runUnsubscribe = null;
        }
      }
    };
  }

  HLH.modulePage = {
    mount: mount,
    current: null,
    unmount: function () {
      if (HLH.modulePage.current && HLH.modulePage.current.cleanup) {
        HLH.modulePage.current.cleanup();
      }
      HLH.modulePage.current = null;
    }
  };
}(window, document));

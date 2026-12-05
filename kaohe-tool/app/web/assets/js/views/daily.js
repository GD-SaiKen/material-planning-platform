/* 物控计划平台 · 每日产能更新视图（ES5）
 * 控制器逻辑与 1.3.0 app.js 一致：扫描 -> 选择/上传 -> 生成 -> 展示。
 * 侧栏与健康检查已上移到 app.js；本文件只负责 #tpl-daily 里的节点。
 */
(function (window, document) {
  'use strict';

  var HLH = window.HLH;
  var fmt = HLH.fmt;
  var dom = HLH.dom;
  var ui = HLH.ui;
  var api = HLH.api;

  var state = {
    dir: '',
    outdir: '',
    slots: [],
    candidates: {},
    picked: {},
    outputName: '',
    result: null
  };

  var root = null;
  var timerId = null;
  var running = false;
  var viewGeneration = 0;
  var scanSequence = 0;
  var uploadSequence = 0;
  var runUnsubscribe = null;

  function $(selector) { return root ? root.querySelector(selector) : null; }

  function copyPicked(source) {
    var out = {};
    for (var key in source) {
      if (source.hasOwnProperty(key)) { out[key] = source[key]; }
    }
    return out;
  }

  function expectedOutputName(path) {
    var name = fmt.basename(path || '');
    var match = /(20\d{6})/.exec(name);
    if (!match) { return ''; }
    var raw = match[1];
    var day = new Date(
      parseInt(raw.slice(0, 4), 10),
      parseInt(raw.slice(4, 6), 10) - 1,
      parseInt(raw.slice(6, 8), 10)
    );
    if (isNaN(day.getTime())) { return ''; }
    day.setDate(day.getDate() + 1);
    return '中宇产能表' + day.getFullYear() + fmt.pad2(day.getMonth() + 1)
         + fmt.pad2(day.getDate()) + '.xlsx';
  }

  function todayName() {
    var now = new Date();
    return '中宇产能表' + now.getFullYear() + fmt.pad2(now.getMonth() + 1)
         + fmt.pad2(now.getDate()) + '.xlsx';
  }

  function catchupOn() {
    var el = $('#optCatchup');
    return !!(el && el.checked);
  }

  function missingLabels() {
    var missing = [];
    for (var i = 0; i < state.slots.length; i++) {
      if (!state.picked[state.slots[i].key]) { missing.push(state.slots[i].label); }
    }
    return missing;
  }

  function updateDerived() {
    state.outputName = catchupOn() ? todayName() : expectedOutputName(state.picked.master);
    ui.renderReady(state);
    ui.renderDirHint(state);
    if (HLH.shell && HLH.shell.setBadge) {
      var ready = 0;
      for (var i = 0; i < state.slots.length; i++) {
        if (state.picked[state.slots[i].key]) { ready++; }
      }
      HLH.shell.setBadge('daily', ready + '/' + state.slots.length,
                         ready === state.slots.length);
    }
  }

  function setToday() {
    var el = $('#todayTag');
    if (!el) { return; }
    var now = new Date();
    el.textContent = now.getFullYear() + '-' + fmt.pad2(now.getMonth() + 1)
                   + '-' + fmt.pad2(now.getDate());
  }

  function scan(keepPicks, done) {
    var generation = viewGeneration;
    var sequence = ++scanSequence;
    ui.setStatus('正在扫描工作目录…', 'busy');
    api.scan(state.dir, function (err, data) {
      if (generation !== viewGeneration || sequence !== scanSequence) { return; }
      if (err) {
        ui.setStatus(err.message || '扫描失败', 'err');
        if (done) { done(err); }
        return;
      }

      state.dir = data.dir;
      state.outdir = data.outdir;
      state.slots = data.slots || [];
      state.candidates = data.candidates || {};

      if (keepPicks && state.picked) {
        var next = copyPicked(state.picked);
        var keys = ['master', 'qlbg', 'tuyin', 'mes'];
        for (var k = 0; k < keys.length; k++) {
          var key = keys[k];
          var current = next[key];
          var list = state.candidates[key] || [];
          var exists = false;
          for (var i = 0; i < list.length; i++) {
            if (list[i].path === current) { exists = true; }
          }
          if (!current || !exists) { next[key] = data.picked[key] || ''; }
        }
        state.picked = next;
      } else {
        state.picked = copyPicked(data.picked);
      }

      $('#dirInput').value = state.dir;
      ui.renderSources(state);
      updateDerived();

      var missing = missingLabels();
      if (missing.length) {
        ui.setStatus('还缺：' + missing.join('、'), 'err');
      } else {
        ui.setStatus('四份源文件已识别', 'ok');
      }
      renderRunState(HLH.runState.get('daily'), HLH.runState.active());
      if (done) { done(null); }
    });
  }

  function uploadFile(input) {
    var generation = viewGeneration;
    var uploadId = ++uploadSequence;
    var key = input.getAttribute('data-upload');
    var file = input.files && input.files[0];
    input.value = '';
    if (!file) { return; }
    if (!/\.(xlsx|xlsm)$/i.test(file.name)) {
      ui.setStatus('只支持 .xlsx / .xlsm 文件', 'err');
      return;
    }

    ui.clearError();
    ui.setStatus('正在上传 ' + file.name + ' …', 'busy');
    ui.setProgress(key, 0);

    api.upload(file, state.dir, function (ratio) {
      if (generation !== viewGeneration || uploadId !== uploadSequence) { return; }
      ui.setProgress(key, ratio);
    }, function (err, data) {
      if (generation !== viewGeneration || uploadId !== uploadSequence) { return; }
      ui.setProgress(key, null);
      if (err) {
        ui.setStatus(err.message || '上传失败', 'err');
        ui.refreshSlot(state, key);
        return;
      }
      state.picked[key] = data.path;
      scan(true, function () {
        var select = $('#sel-' + key);
        if (select) { select.value = data.path; }
        updateDerived();
        ui.setStatus('已上传 ' + data.name, 'ok');
      });
    });
  }

  function scheduleValue() {
    var single = $('#schSingle');
    return single && single.checked ? 'single' : 'double';
  }

  function startTimer(task) {
    stopTimer();
    timerId = window.setInterval(function () {
      if (!task || task.status !== 'running' || root === null) {
        stopTimer();
        return;
      }
      var seconds = (new Date().getTime() - task.startedAt) / 1000;
      ui.setStatus('正在生成 · 已用时 ' + fmt.duration(seconds), 'busy');
    }, 1000);
    ui.setStatus('正在生成 · 已用时 ' + fmt.duration(
      (new Date().getTime() - task.startedAt) / 1000), 'busy');
  }

  function stopTimer() {
    if (timerId) {
      window.clearInterval(timerId);
      timerId = null;
    }
  }

  function renderRunState(task, activeTask) {
    if (task && task.status === 'running') {
      running = true;
      ui.setBusy(true);
      startTimer(task);
      return;
    }

    running = false;
    stopTimer();
    ui.setBusy(false);
    if (task && task.status === 'error') {
      var error = task.error || task.result || {};
      ui.showError(error.message || error.error || '生成失败', error.log);
      ui.setStatus('生成失败', 'err');
    } else if (task && task.status === 'success' && task.result) {
      state.result = task.result;
      ui.renderResult(task.result);
      ui.renderDetail(task.result);
      if (task.result.skipped) {
        ui.setStatus('产物已存在，未重算', 'err');
      } else {
        ui.setStatus('生成完成 · 用时 ' + fmt.duration(task.result.elapsed), 'ok');
      }
    }
    if (activeTask && activeTask.key !== 'daily') {
      ui.setStatus('其他模块正在运行，请等待完成', 'busy');
    } else if (!task && !activeTask) {
      var missing = missingLabels();
      ui.setStatus(missing.length ? '还缺：' + missing.join('、') : '四份源文件已识别',
        missing.length ? 'err' : 'ok');
    }
    ui.renderReady(state);
  }

  function run() {
    if (running || (HLH.runState && HLH.runState.isBusy())) {
      ui.setStatus('已有任务正在运行，请等待完成', 'busy');
      return;
    }

    var files = copyPicked(state.picked);
    if (!files.master) {
      ui.setStatus('请先选定底稿（中宇产能表）', 'err');
      var select = $('#sel-master');
      if (select) { select.focus(); }
      return;
    }

    ui.clearError();
    var payload = {
      files: files,
      options: {
        master: files.master,
        force: $('#optForce').checked,
        recalc: $('#optRecalc').checked,
        catchup: catchupOn(),
        schedule: scheduleValue()
      }
    };
    var task = HLH.runState.start('daily', payload, function (done) {
      api.run(payload, done);
    });
    if (!task) {
      ui.setStatus('已有任务正在运行，请等待完成', 'busy');
      return;
    }
    ui.scrollToResult();
  }

  function bind() {
    var input = $('#dirInput');
    var scanButton = $('#btnScan');

    dom.on(scanButton, 'click', function () {
      state.dir = input.value;
      scan(false);
    });

    dom.on(input, 'keydown', function (event) {
      var key = event.keyCode || event.which;
      if (key === 13) {
        if (event.preventDefault) { event.preventDefault(); }
        state.dir = input.value;
        scan(false);
        return false;
      }
    });

    var list = $('#sourceList');
    dom.on(list, 'change', function (event) {
      var target = event.target || event.srcElement;
      if (!target) { return; }
      if (target.tagName === 'SELECT') {
        var key = target.getAttribute('data-slot');
        state.picked[key] = target.value;
        ui.refreshSlot(state, key);
        updateDerived();
      } else if (target.type === 'file') {
        uploadFile(target);
      }
    });

    dom.on($('#btnRun'), 'click', run);

    dom.on($('#btnForce'), 'click', function () {
      $('#optForce').checked = true;
      run();
    });

    dom.on($('#btnOpenDir'), 'click', function () {
      if (!state.result || !state.result.meta) { return; }
      api.openFolder(state.result.meta.outputPath, function (err) {
        if (err) { ui.setStatus(err.message || '打开文件夹失败', 'err'); }
      });
    });
  }

  function applyCapabilities() {
    var caps = HLH.caps || {};
    if (caps.canRecalcExcel === false) {
      var recalc = $('#optRecalc');
      if (recalc) {
        recalc.checked = false;
        recalc.disabled = true;
        if (recalc.parentNode) { dom.addClass(recalc.parentNode, 'is-disabled'); }
      }
      var hint = $('#recalcHint');
      if (hint) { hint.textContent = '当前服务未装 Excel，打开表时自动重算'; }
    }
  }

  function mount(container) {
    viewGeneration++;
    root = container;
    bind();
    setToday();
    applyCapabilities();
    ui.renderSources({ picked: {}, candidates: {} });
    if (runUnsubscribe) { runUnsubscribe(); }
    runUnsubscribe = HLH.runState.subscribe('daily', renderRunState);
    scan(false);
  }

  function unmount() {
    viewGeneration++;
    uploadSequence++;
    stopTimer();
    if (runUnsubscribe) {
      runUnsubscribe();
      runUnsubscribe = null;
    }
    ui.setBusy(false);
    running = false;
    root = null;
  }

  HLH.views.daily = { mount: mount, unmount: unmount };
}(window, document));

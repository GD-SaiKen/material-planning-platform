/* 物控计划平台 · 前端运行会话（ES5）
 * 运行请求跨路由保存，页面只负责把当前会话渲染到自己的 DOM。
 */
(function (window) {
  'use strict';

  var HLH = window.HLH = window.HLH || {};
  var records = {};
  var listeners = [];
  var nextId = 1;
  var active = null;

  function notify() {
    for (var i = 0; i < listeners.length; i++) {
      listeners[i].fn(records[listeners[i].key] || null, active);
    }
  }

  function subscribe(key, fn) {
    var item = { key: key, fn: fn };
    listeners.push(item);
    fn(records[key] || null, active);
    return function () {
      for (var i = listeners.length - 1; i >= 0; i--) {
        if (listeners[i] === item) { listeners.splice(i, 1); }
      }
    };
  }

  function start(key, payload, request) {
    if (active) { return null; }

    var task = {
      id: key + '-' + (nextId++),
      key: key,
      payload: payload,
      startedAt: new Date().getTime(),
      status: 'running',
      result: null,
      error: null
    };
    records[key] = task;
    active = task;
    notify();

    function finish(err, data) {
      if (records[key] !== task || task.status !== 'running') { return; }
      task.error = err || null;
      task.result = data || null;
      task.status = err || !data || data.ok === false ? 'error' : 'success';
      active = null;
      notify();
    }

    try {
      request(finish);
    } catch (error) {
      finish({ message: error.message || '请求启动失败' }, null);
    }
    return task;
  }

  HLH.runState = {
    start: start,
    subscribe: subscribe,
    get: function (key) { return records[key] || null; },
    active: function () { return active; },
    isBusy: function () { return !!active; }
  };
}(window));

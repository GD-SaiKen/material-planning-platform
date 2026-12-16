/* 物控计划平台 · 接口层（ES5 + XHR）
 * 只负责“发请求 / 解析 JSON / 归一化错误”，不碰 DOM。
 * 回调统一为 cb(error, data)：error 为 null 表示成功。
 */
(function (window) {
  'use strict';

  var HLH = window.HLH;

  function parse(responseText, status) {
    var data = null;
    try {
      data = JSON.parse(responseText);
    } catch (e) {
      data = null;
    }
    if (!data || typeof data !== 'object') {
      return {
        error: {
          ok: false,
          status: status,
          message: status === 0
            ? '无法连接本机服务，请确认黑色命令行窗口还在运行。'
            : '服务返回了无法解析的内容（HTTP ' + status + '）。'
        }
      };
    }
    if (status >= 400 || data.ok === false) {
      return { error: data };
    }
    return { data: data };
  }

  function fail(cb, error) {
    cb({
      ok: false,
      message: (error && (error.error || error.message)) || '请求失败'
    }, null);
  }

  function request(method, url, body, contentType, cb, timeoutMs) {
    var xhr;
    var settled = false;
    try {
      xhr = new XMLHttpRequest();
    } catch (e) {
      fail(cb, { message: '当前浏览器不支持 XMLHttpRequest。' });
      return;
    }

    // 超时与 readystatechange 可能同时到达：只认第一次回调。
    function done(error, data) {
      if (settled) { return; }
      settled = true;
      cb(error, data);
    }

    function failure(error) {
      if (!error.message) {
        error.message = error.error || '请求失败';
      }
      done(error, null);
    }

    xhr.open(method, url, true);
    if (contentType) {
      xhr.setRequestHeader('Content-Type', contentType);
    }

    xhr.onreadystatechange = function () {
      if (xhr.readyState !== 4) { return; }
      var result = parse(xhr.responseText, xhr.status);
      if (result.error) {
        failure(result.error);
      } else {
        done(null, result.data);
      }
    };

    // 只有健康检查传 timeoutMs：生成要 1–3 分钟，绝不能给 /api/run 设超时。
    if (timeoutMs) {
      xhr.timeout = timeoutMs;
      xhr.ontimeout = function () {
        failure({
          status: 0,
          message: '请求超时（' + Math.round(timeoutMs / 1000)
            + ' 秒），请确认服务是否还在运行。'
        });
      };
    }

    try {
      xhr.send(body || null);
    } catch (e) {
      failure({ message: '请求发送失败：' + e.message });
    }
  }

  function get(url, cb, timeoutMs) {
    request('GET', url, null, null, cb, timeoutMs);
  }

  function postJson(url, payload, cb) {
    request('POST', url, JSON.stringify(payload), 'application/json; charset=utf-8', cb);
  }

  // 健康检查单独给 10 秒：服务重启的那几秒要能快速失败并按退避重试，
  // 不能像 /api/run 那样无限等。
  var HEALTH_TIMEOUT_MS = 10000;

  function health(cb) {
    get('/api/health', cb, HEALTH_TIMEOUT_MS);
  }

  function modules(cb) {
    get('/api/modules', cb);
  }

  function state(cb) {
    get('/api/state', cb);
  }

  function moduleState(key, cb) {
    get('/api/state?module=' + encodeURIComponent(key), cb);
  }

  function scan(dir, cb) {
    get('/api/scan?dir=' + encodeURIComponent(dir || ''), cb);
  }

  function moduleScan(dir, key, cb) {
    get('/api/scan?dir=' + encodeURIComponent(dir || '')
        + '&module=' + encodeURIComponent(key), cb);
  }

  function sources(cb) {
    get('/api/sources', cb);
  }

  function run(payload, cb) {
    postJson('/api/run', payload, cb);
  }

  function moduleRun(key, payload, cb) {
    postJson('/api/run', {
      module: key,
      files: payload.files,
      options: payload.options
    }, cb);
  }

  function runs(key, limit, cb) {
    get('/api/runs?module=' + encodeURIComponent(key || '')
        + '&limit=' + encodeURIComponent(String(limit || 50)), cb);
  }

  function upload(file, dir, onProgress, cb) {
    var xhr;
    try {
      xhr = new XMLHttpRequest();
    } catch (e) {
      cb({ ok: false, message: '当前浏览器不支持文件上传。' }, null);
      return;
    }

    var url = '/api/upload?name=' + encodeURIComponent(file.name)
            + '&dir=' + encodeURIComponent(dir || '');
    xhr.open('POST', url, true);

    if (xhr.upload && onProgress) {
      xhr.upload.onprogress = function (event) {
        if (event.lengthComputable) {
          onProgress(event.loaded / event.total);
        }
      };
    }

    xhr.onreadystatechange = function () {
      if (xhr.readyState !== 4) { return; }
      var data = null;
      try { data = JSON.parse(xhr.responseText); } catch (e) { data = null; }
      if (!data) {
        cb({ ok: false, message: '上传返回无法解析的内容（HTTP ' + xhr.status + '）。' }, null);
        return;
      }
      if (xhr.status >= 400 || data.ok === false) {
        cb(data, null);
        return;
      }
      cb(null, data);
    };

    try {
      xhr.send(file);
    } catch (e) {
      cb({ ok: false, message: '上传失败：' + e.message }, null);
    }
  }

  function openFolder(path, cb, key) {
    var url = '/api/open?path=' + encodeURIComponent(path || '');
    if (key) { url += '&module=' + encodeURIComponent(key); }
    get(url, cb);
  }

  function downloadUrl(name, key) {
    var url = '/api/download?name=' + encodeURIComponent(name || '');
    if (key) { url += '&module=' + encodeURIComponent(key); }
    return url;
  }

  HLH.api = {
    workbench: function (cb) { get('/api/workbench', cb); },
    workbenchHistory: function (order, cb) {
      get('/api/workbench?order=' + encodeURIComponent(order), cb);
    },
    workbenchFeedback: function (payload, cb) { postJson('/api/workbench/feedback', payload, cb); },
    health: health,
    modules: modules,
    state: state,
    moduleState: moduleState,
    scan: scan,
    moduleScan: moduleScan,
    sources: sources,
    run: run,
    moduleRun: moduleRun,
    runs: runs,
    upload: upload,
    openFolder: openFolder,
    downloadUrl: downloadUrl
  };
}(window));

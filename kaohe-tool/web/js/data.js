'use strict';
// API 封装:前端只通过 fetch 调本地后端 /api/*
const api = {
  async getSources() {
    return _get('/api/sources');
  },
  async aggregate(date) {
    return _get('/api/aggregate?date=' + encodeURIComponent(date));
  },
  async detectDate() {
    return _get('/api/detect_date');
  },
  async export(date, rows, targets) {
    const body = { date, rows };
    if (targets && Object.keys(targets).length) body.targets = targets;
    return _post('/api/export', body);
  },
  async upload(files) {
    const fd = new FormData();
    for (const f of files) fd.append('files', f);
    const r = await fetch('/api/upload', { method: 'POST', body: fd });
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || ('上传失败 ' + r.status));
    return data;
  },
};

async function _get(url) {
  const r = await fetch(url);
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || ('请求失败 ' + r.status));
  return data;
}

async function _post(url, body) {
  const r = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || ('请求失败 ' + r.status));
  return data;
}

'use strict';
const fmtNum = n => (n === null || n === undefined) ? '—' : Number(n).toLocaleString('en-US');

function missingDepartments(rows) {
  return (rows || []).filter(r => r.value === null || r.value === undefined).map(r => r.name);
}

function onDateChange(v) {
  if (!v) return;
  state.date = String(v).slice(0, 10);
}

async function aggregate() {
  state.loading = true;
  state.error = null;
  render();
  try {
    const data = await api.aggregate(state.date);
    state.rows = data.rows;
    state.loading = false;
    render();
  } catch (e) {
    state.loading = false;
    state.rows = null;
    state.error = e.message;
    render();
    toast('聚合失败：' + e.message, 'danger');
  }
}

async function initKaohe() {
  try {
    const d = await api.detectDate();
    if (d && d.date) state.date = String(d.date).slice(0, 10);
  } catch (e) {
    // 推断失败沿用默认日期，仍尝试聚合
  }
  aggregate();
}

function doExport() {
  if (!state.rows) return;
  const missing = missingDepartments(state.rows);
  if (missing.length) {
    toast('不能导出，以下部门没有数据：' + missing.join('、'), 'danger');
    return;
  }
  const tableRows = state.rows.map((r, i) => {
    const defT = (r.daily_target != null) ? r.daily_target : (r.target != null ? r.target : '');
    return `<tr>
      <td><b>${esc(r.name)}</b></td>
      <td class="num">${fmtNum(r.value)}</td>
      <td><input class="input" id="tgt-${i}" type="number" value="${esc(defT)}" style="width:110px;text-align:right"></td>
      <td>${tag('tag-blue', '实算 · 写入')}</td>
    </tr>`;
  }).join('');
  const body = `
    <div style="font-size:13px;color:var(--text-2);margin-bottom:8px">确认生成前请核对 ${esc(state.date)} 的 11 行数值；每日目标可改（写入 D 列）：</div>
    <table class="table">
      <thead><tr><th>部门</th><th class="num">值</th><th class="num">每日目标</th><th>处理</th></tr></thead>
      <tbody>${tableRows}</tbody>
    </table>
    <div style="margin-top:12px;font-size:12.5px;color:var(--text-2)">将写入 ${state.rows.length} 行实算，并折入 QLBG 欠料、必要时开新周。<br>写入目录：<code>output/</code>，副本名 = <code>中宇产能表&lt;次日8位日期&gt;.xlsx</code>（成功后自动作为下一轮主表）</div>`;
  openModal(modalShell('确认导出', body,
    `<button class="btn" onclick="closeModal()">取消</button>
     <button class="btn btn-primary" onclick="confirmExport()">{{icon:download}} 确认生成</button>`), 'sm');
}

function collectTargets() {
  const targets = {};
  (state.rows || []).forEach((r, i) => {
    const el = document.getElementById('tgt-' + i);
    if (!el) return;
    const v = String(el.value || '').trim();
    if (v === '') return;
    const n = Number(v);
    if (Number.isFinite(n)) targets[r.name] = n;
  });
  return targets;
}

function downloadLastExport() {
  const url = state.lastDownloadUrl;
  if (!url) return;
  window.location.href = url;
}

async function confirmExport() {
  try {
    const targets = collectTargets();
    const res = await api.export(state.date, targets);
    if (!res.success) throw new Error('后端未完成 11 行写入');
    saveExportLog({
      date: state.date,
      path: res.path,
      time: new Date().toLocaleString('zh-CN'),
      written: (res.written || []).length,
    });
    toast('已生成并提升下一轮主表', 'success');
    state.lastDownloadUrl = res.download_url || '';
    const fold = res.orders_fold || {};
    const week = res.week || {};
    const foldLine = res.orders_fold
      ? `订单明细：更新 ${fold.updated || 0} · 追加 ${fold.appended || 0}`
      : '订单明细：未折入（无 QLBG 或开关关闭）';
    const weekLine = week.created
      ? `周块：新建自 ${week.monday || ''}`
      : '周块：沿用';
    const written = (res.written || []).map(w =>
      `<div class="ig-item"><span class="ig-label">${esc(w.name)}</span><span class="ig-value">${esc(w.cell)} = ${fmtNum(w.value)}</span></div>`).join('');
    openModal(modalShell('副本已生成',
      `<div style="font-size:13.5px;color:var(--text-2);margin-bottom:10px">原总表未改动。${esc(foldLine)}；${esc(weekLine)}。</div>
       <div class="info-grid">${written}</div>
       <div style="margin-top:12px;font-size:12.5px;color:var(--text-2)">精机当日格标蓝表示欠料可能滞后，请看一眼核对。<br>路径：<code style="word-break:break-all;color:var(--text)">${esc(res.path)}</code></div>`,
      `<button class="btn" onclick="closeModal()">关闭</button>
       <button class="btn btn-primary" onclick="downloadLastExport()">{{icon:download}} 下载总表副本</button>`), 'sm');
  } catch (e) {
    toast('导出失败：' + e.message, 'danger');
  }
}

function renderKaohe() {
  const dateVal = state.date;
  const rows = state.rows;
  const loading = state.loading;

  const head = `
    <div class="page-hd">
      <div>
        <div class="page-title">{{icon:chart}} 日考核自动聚合</div>
        <div class="page-sub">选数据日期 → 聚合 → 核对 → 导出并下载（无需账号，一次完成欠料/目标/周块/11 行）</div>
      </div>
      <div class="btn-row">
        <div class="field">
          <label>数据日期</label>
          <input class="input" type="date" value="${esc(dateVal)}" onchange="onDateChange(this.value)">
          <div class="field-hint">可查看历史日期；只有当前最新主表日期允许导出。</div>
        </div>
        <button class="btn btn-primary" style="align-self:flex-end" onclick="aggregate()" ${loading ? 'disabled' : ''}>{{icon:refresh}} ${loading ? '聚合中…' : '聚合'}</button>
      </div>
    </div>`;

  if (!rows) {
    const err = state.error;
    return head + `<div class="card"><div class="card-bd">${emptyState({
      icon: err ? 'close' : 'info',
      title: err ? '无法聚合' : '暂无聚合结果',
      hint: err ? err : '选择数据日期后点击「聚合」' })}</div></div>`;
  }

  const outputRows = rows.filter(r => r.kind === 'output');
  const readyRows = rows.filter(r => r.kind === 'ready');

  const outputTotal = outputRows.reduce((s, r) => s + (r.value || 0), 0);
  const readyDaily = readyRows.filter(r => r.target !== null);
  const readyDailyTotal = readyDaily.reduce((s, r) => s + (r.value || 0), 0);
  const behind = rows.filter(r => r.gap !== null && r.gap < 0).length;

  const kpi = `
    <div class="stats-grid">
      <div class="stat"><div class="s-label">${icon('target')} 产出合计</div>
        <div class="s-value">${fmtNum(outputTotal)}</div><div class="s-note">SP + BC + LP 当日产出</div></div>
      <div class="stat"><div class="s-label">${icon('box')} 齐料合计</div>
        <div class="s-value">${fmtNum(readyDailyTotal)}</div><div class="s-note">涂装 + 印刷 当日齐套</div></div>
      <div class="stat"><div class="s-label">${icon('info')} 未达标</div>
        <div class="s-value" style="color:${behind > 0 ? 'var(--warning)' : 'var(--success)'}">${behind}</div><div class="s-note">当日产出/齐套低于目标的部门数</div></div>
    </div>`;

  const rowHtml = r => {
    const isCumulative = r.target === null;
    const gapHtml = r.gap === null
      ? `<span class="muted">${r.cert === 'estimate' ? '提前期估算' : '累计'}</span>`
      : r.gap >= 0
        ? `<span class="gap-ok">+${fmtNum(r.gap)}</span>`
        : `<span class="gap-bad">${fmtNum(r.gap)}</span>`;
    const srcTag = r.cert === 'exact' ? tag('tag-blue', r.source) : tag('tag-orange', r.source);
    const main = `<tr>
      <td><b>${esc(r.name)}</b></td>
      <td class="num">${fmtNum(r.value)}</td>
      <td>${srcTag}</td>
      <td class="num">${r.target === null ? '<span class="muted">—</span>' : fmtNum(r.target)}</td>
      <td class="num">${gapHtml}</td>
    </tr>`;
    const note = r.note ? `<tr class="note-row"><td colspan="5">{{icon:info}} ${esc(r.note)}</td></tr>` : '';
    return main + note;
  };

  const missing = missingDepartments(rows);
  const missingNote = missing.length
    ? `<span class="muted" style="font-size:12px">缺少数据：${esc(missing.join('、'))}</span>`
    : '';
  const table = `
    <div class="card">
      <div class="card-hd">
        <span class="ch-title">{{icon:list}} ${esc(dateVal)} 日考核 · 11 行</span>
        <span style="display:flex;align-items:center;gap:8px">
          ${missingNote}
          <button class="btn btn-primary btn-sm" onclick="doExport()" ${missing.length ? 'disabled' : ''}>{{icon:download}} 导出总表副本</button>
        </span>
      </div>
      <div class="card-bd" style="padding:0">
        <table class="table">
          <thead><tr><th style="width:26%">部门</th><th class="num">值</th><th style="width:22%">来源</th><th class="num">目标</th><th class="num">缺口</th></tr></thead>
          <tbody>
            <tr class="t-sec"><td colspan="5">产出（当日产出，写入日列）</td></tr>
            ${outputRows.map(rowHtml).join('')}
            <tr class="t-sec"><td colspan="5">齐料</td></tr>
            ${readyRows.map(rowHtml).join('')}
          </tbody>
        </table>
      </div>
    </div>`;

  return head + kpi + table;
}

async function renderSources() {
  const v = document.getElementById('view');
  const shell = (sub, body) => `<div class="page">
    <div class="page-hd"><div>
      <div class="page-title">{{icon:database}} 数据源</div>
      <div class="page-sub">${sub}</div></div></div>
    ${body}</div>`;

  v.innerHTML = shell('正在读取 inbox 目录…', `<div class="card"><div class="card-bd">${emptyState({ icon: 'info', title: '加载中…' })}</div></div>`);

  let sources;
  try {
    sources = await api.getSources();
  } catch (e) {
    v.innerHTML = shell(esc(e.message), `<div class="card"><div class="card-bd">${emptyState({ icon: 'info', title: '加载失败', hint: e.message })}</div></div>`);
    return;
  }

  const uploadCard = `
    <div class="card">
      <div class="card-hd"><span class="ch-title">{{icon:upload}} 上传源文件</span>
        <span class="muted" style="font-size:12px">中宇产能表 / MES / 涂印V2 / QLBG（可多选、同名覆盖）</span></div>
      <div class="card-bd">
        <div class="upload-zone" onclick="pickUpload()"
             ondragover="event.preventDefault();event.currentTarget.classList.add('drag')"
             ondragleave="event.currentTarget.classList.remove('drag')"
             ondrop="onDropUpload(event)">
          <div class="uz-hint">{{icon:upload}} 拖拽 .xlsx 到这里，或点击选择</div>
        </div>
        <input type="file" id="fileInput" multiple accept=".xlsx" style="display:none" onchange="onFilesChosen(this)">
      </div>
    </div>`;

  const names = { master: '中宇产能表 · 订单明细', mes: 'MES · 投产（内容识别）', tuyin: '齐套涂印V2 · 邮件', qlbg: 'QLBG按人员RENA · 欠料' };
  const keys = ['master', 'mes', 'tuyin', 'qlbg'];
  const rows = keys.map(k => {
    const s = sources[k];
    const statusCell = s.exists ? (s.mtime || '—') : tag('tag-red', '未找到');
    const pathCell = s.path ? esc(s.path) : '<span class="muted">请把文件放进 inbox 或上传</span>';
    let hint = '';
    if (k === 'qlbg') {
      hint = `写入订单明细欠料并参与齐套（开关 ${sources.overlay ? '开' : '关'}）${s.exists ? '' : '；未发现时按订单明细原样'}`;
    } else if (k === 'tuyin' || k === 'mes') {
      hint = '只更新日考核，不改欠料';
    }
    const nameCell = hint
      ? `<b>${esc(names[k])}</b><div class="muted" style="font-size:11.5px">${esc(hint)}</div>`
      : `<b>${esc(names[k])}</b>`;
    return `<tr>
      <td>${nameCell}</td>
      <td style="word-break:break-all;color:var(--text-2)">${pathCell}</td>
      <td>${statusCell}</td>
      <td class="num">${s.rows === null ? '—' : fmtNum(s.rows)}</td>
    </tr>`;
  }).join('');

  v.innerHTML = shell(`inbox 目录：<code style="word-break:break-all">${esc(sources.dir)}</code>（可上传或手动放入当天最新四份文件）`, `
    ${uploadCard}
    <div class="card"><div class="card-bd" style="padding:0">
      <table class="table">
        <thead><tr><th>文件</th><th>路径</th><th>修改时间</th><th class="num">行数</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div></div>`);
}

function pickUpload() {
  const el = document.getElementById('fileInput');
  if (el) el.click();
}

function onFilesChosen(input) {
  doUpload(Array.from(input.files || []));
  input.value = '';
}

function onDropUpload(e) {
  e.preventDefault();
  e.currentTarget.classList.remove('drag');
  const files = Array.from(e.dataTransfer.files || []).filter(f => (f.name || '').toLowerCase().endsWith('.xlsx'));
  if (files.length) doUpload(files);
  else toast('请选择 .xlsx 文件', 'warn');
}

async function doUpload(files) {
  if (!files || !files.length) return;
  try {
    const res = await api.upload(files);
    const parts = [];
    if (res.saved && res.saved.length) parts.push('已保存：' + res.saved.join('、'));
    if (res.overwritten && res.overwritten.length) parts.push('已覆盖：' + res.overwritten.join('、'));
    if (res.rejected && res.rejected.length) parts.push('已忽略（非 xlsx）：' + res.rejected.join('、'));
    if (res.errors && res.errors.length) parts.push('失败：' + res.errors.map(e => e.name).join('、'));
    toast(parts.join('；') || '上传完成', (res.errors && res.errors.length) ? 'danger' : 'success');
    renderSources();
  } catch (e) {
    toast('上传失败：' + e.message, 'danger');
  }
}

function renderExports() {
  const log = state.exportLog;
  const rows = log.map(e => `<tr>
    <td>${esc(e.date)}</td>
    <td style="word-break:break-all;color:var(--text-2)">${esc(e.path)}</td>
    <td class="num">${e.written}</td>
    <td>${esc(e.time)}</td>
  </tr>`).join('');

  return `
    <div class="page-hd"><div>
      <div class="page-title">{{icon:download}} 导出记录</div>
      <div class="page-sub">最近 50 次生成的副本（保存在本机浏览器）</div></div></div>
    <div class="card"><div class="card-bd" style="padding:0">
      ${log.length ? `<table class="table">
        <thead><tr><th>数据日期</th><th>副本路径</th><th class="num">写入格数</th><th>导出时间</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>` : emptyState({ icon: 'download', title: '暂无导出记录', hint: '在「自动聚合」页点击「导出总表副本」后此处留痕' })}
    </div></div>`;
}

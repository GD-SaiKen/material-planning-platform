// 日欠料看板 · 离线解析壳（与看板浏览器导入 doImport 同源；技能 qlbg-dashboard-sync）
// 用法: node parse_offline.js <欠料表.xlsx> <TODAY=YYYY-MM-DD> <xlsx_block.js> <engine_functions.js>
// 输出: stdout 一行 JSON {ok, D:[...], S:[...], error?}
'use strict';
const fs = require('fs');
const vm = require('vm');

function main() {
  const [, , file, dateStr, xlsxPath, enginePath] = process.argv;
  try {
    if (!file || !xlsxPath || !enginePath) throw new Error('参数缺失');
    const ctx = {
      console: { log: () => {}, error: () => {} },
      Date, Math, JSON, RegExp, String, Number, Array, Object, Error, Boolean,
      isNaN, isFinite, parseFloat, parseInt, Map, Set, Symbol, Promise,
    };
    ctx.globalThis = ctx;
    vm.createContext(ctx);

    const xlsxSrc = fs.readFileSync(xlsxPath, 'utf8');
    vm.runInContext(
      xlsxSrc + '\n;this.__XLSX = (typeof XLSX !== "undefined") ? XLSX : (typeof window !== "undefined" ? window.XLSX : null);',
      ctx, { timeout: 120000 }
    );
    const XLSX = ctx.__XLSX;
    if (!XLSX) throw new Error('xlsx.js 加载失败');

    const TODAY = new Date((dateStr || new Date().toISOString().slice(0, 10)) + 'T00:00:00');
    let engine = fs.readFileSync(enginePath, 'utf8');
    engine = 'let TODAY = new Date(' + JSON.stringify(TODAY.getTime()) + '); let S = []; let D = [];\n' + engine;
    vm.runInContext(engine, ctx, { timeout: 120000 });

    if (typeof ctx.parseWorkbook !== 'function') throw new Error('parseWorkbook 未找到（引擎抽取不完整）');
    const buf = fs.readFileSync(file);
    const wb = XLSX.read(buf, { type: 'buffer', cellDates: true });
    const rows = ctx.sheetRows(wb, wb.SheetNames[0]);
    const p = ctx.parseWorkbook(rows, null);
    if (!p || !p.D || !p.D.length) throw new Error('解析结果为空（表内没有有效工单行）');
    process.stdout.write(JSON.stringify({ ok: true, D: p.D, S: p.S }));
  } catch (e) {
    process.stdout.write(JSON.stringify({ ok: false, error: String((e && e.message) || e) }));
    process.exitCode = 0; // 错误走 JSON，交给 Python 侧判定
  }
}
main();

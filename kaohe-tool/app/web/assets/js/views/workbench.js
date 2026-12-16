/* 计划工作台。工单事实来自日欠料看板，现场跟进记录单独展示。 */
(function (window) {
  'use strict';
  var HLH = window.HLH;
  var esc = HLH.fmt.esc;
  var pageSize = 30;

  function cell(value) {
    return '<td>' + esc(value == null || value === '' ? '—' : String(value)) + '</td>';
  }

  function table(headers, rows) {
    return '<div class="wb-scroll"><table><thead><tr><th>' + headers.join('</th><th>')
      + '</th></tr></thead><tbody>' + rows.join('') + '</tbody></table></div>';
  }

  function options(values) {
    return values.map(function (v) { return '<option>' + esc(v) + '</option>'; }).join('');
  }

  function mount(host) {
    var root = host.querySelector('#workbenchPage');
    var board, page = 0, itemsByOrder, loadSequence = 0;
    var source = root.querySelector('#wbSource'), orders = root.querySelector('#wbOrders');
    var owner = root.querySelector('#wbOwner'), search = root.querySelector('#wbSearch');
    var detail = root.querySelector('#wbDetail');

    function list() {
      detail.innerHTML = '';
      if (!board) { return; }
      var q = search.value.toLowerCase().trim();
      var rows = board.orders.filter(function (row) {
        var id = row['工单号'], items = itemsByOrder[id] || [];
        if (!owner.value && id.toLowerCase().indexOf(q) >= 0) { return true; }
        return items.some(function (item) {
          return (!owner.value || item['人员'] === owner.value)
            && (id.toLowerCase().indexOf(q) >= 0 || String(item['料号']).toLowerCase().indexOf(q) >= 0);
        });
      });
      if (!rows.length) {
        orders.textContent = board.source ? '没有匹配的工单。' : '';
        return;
      }
      var start = page * pageSize, shown = rows.slice(start, start + pageSize);
      orders.innerHTML = table(['工单号', '车间', '上线日期', '欠料条数', '齐套状态'], shown.map(function (row, i) {
        return '<tr><td><button type="button" class="wb-link" data-row="' + i + '">'
          + esc(row['工单号']) + '</button></td>' + cell(row['车间']) + cell(row['上线'])
          + cell(row['欠料条数']) + cell(row['齐套状态']) + '</tr>';
      })) + '<div class="wb-pager"><span>' + (start + 1) + '–' + (start + shown.length) + ' / ' + rows.length
        + '</span><button type="button" class="btn btn-sm" id="wbPrev">上一页</button>'
        + '<button type="button" class="btn btn-sm" id="wbNext">下一页</button></div>';
      var prev = orders.querySelector('#wbPrev'), next = orders.querySelector('#wbNext');
      prev.disabled = !page;
      next.disabled = start + shown.length >= rows.length;
      prev.onclick = function () { page--; list(); };
      next.onclick = function () { page++; list(); };
      orders.onclick = function (ev) {
        var index = ev.target.getAttribute('data-row');
        if (index !== null) { openOrder(shown[Number(index)]); }
      };
    }

    function openOrder(row) {
      var id = row['工单号'], items = itemsByOrder[id] || [];
      var targets = ['车间 · 印刷', '车间 · 涂装'];
      items.forEach(function (item) {
        var target = '跟进人 · ' + item['人员'];
        if (item['人员'] && targets.indexOf(target) < 0) { targets.push(target); }
      });
      detail.innerHTML = '<div class="card"><div class="card-hd"><h2 class="ch-title">工单 ' + esc(id)
        + '</h2></div><div class="card-bd"><p>涂装回复：' + esc(row['涂装回复'] || '—')
        + '　印刷回复：' + esc(row['印刷回复'] || '—') + '</p>'
        + (items.length ? table(['跟进人', '料号', '欠料数量', '待检', '来源回复'], items.map(function (item) {
          return '<tr>' + cell(item['人员']) + cell(item['料号']) + cell(item['欠料数量'])
            + cell(item['待检']) + cell(item['回复']) + '</tr>';
        })) : '<p>来源表中没有欠料明细。</p>')
        + '<h3>登记跟进</h3><form class="wb-form"><label>反馈对象<select name="target" required>'
        + '<option value="">请选择</option>' + options(targets) + '</select></label>'
        + '<label>登记人<input name="author" maxlength="60" required></label>'
        + '<label>预计到料 / 完成日期<input name="expected" type="date"></label>'
        + '<label class="wb-note">跟进情况<textarea name="note" rows="2" maxlength="1000" required></textarea></label>'
        + '<button class="btn" type="submit">保存跟进</button><span role="status" class="wb-status"></span></form>'
        + '<h3>跟进历史</h3><div class="wb-history"></div></div></div>';
      var form = detail.querySelector('form'), history = detail.querySelector('.wb-history');
      var status = form.querySelector('.wb-status'), save = form.querySelector('button');
      if (owner.value) { form.elements.target.value = '跟进人 · ' + owner.value; }
      var historyVersion = 0;
      function loadHistory() {
        var version = ++historyVersion;
        HLH.api.workbenchHistory(id, function (err, data) {
          if (version !== historyVersion) { return; }
          if (err) { history.textContent = err.message; return; }
          history.innerHTML = data.history.length ? table(['登记时间', '反馈对象', '登记人', '预计日期', '跟进情况'],
            data.history.map(function (r) {
              return '<tr>' + cell(r.created.replace('T', ' ')) + cell(r.target) + cell(r.author)
                + cell(r.expected) + cell(r.note) + '</tr>';
            })) : '暂无跟进记录。';
        });
      }
      var lastBody, requestId;
      form.onsubmit = function (ev) {
        ev.preventDefault();
        var fields = form.elements;
        var payload = { order: id, revision: board.revision, target: fields.target.value, author: fields.author.value,
          expected: fields.expected.value, note: fields.note.value };
        var body = JSON.stringify(payload);
        if (body !== lastBody) {
          requestId = Date.now().toString(36) + '-' + Math.random().toString(36).slice(2);
          lastBody = body;
        }
        payload.requestId = requestId;
        save.disabled = true;
        HLH.api.workbenchFeedback(payload, function (err) {
          save.disabled = false;
          if (err) { status.textContent = err.message; return; }
          lastBody = null;
          fields.note.value = '';
          status.textContent = '跟进已保存';
          loadHistory();
        });
      };
      loadHistory();
      detail.scrollIntoView();
    }

    function load() {
      var seq = ++loadSequence;
      source.textContent = '正在读取已同步的看板…';
      HLH.api.workbench(function (err, data) {
        if (seq !== loadSequence) { return; }
        if (err) { source.textContent = err.message; return; }
        var names = [], current = owner.value;
        board = data;
        itemsByOrder = Object.create(null);
        data.items.forEach(function (item) {
          var id = item['工单号'];
          if (!itemsByOrder[id]) { itemsByOrder[id] = []; }
          itemsByOrder[id].push(item);
          if (item['人员'] && names.indexOf(item['人员']) < 0) { names.push(item['人员']); }
        });
        owner.innerHTML = '<option value="">全部</option>' + options(names.sort());
        if (names.indexOf(current) >= 0) { owner.value = current; }
        page = 0;
        source.textContent = data.source ? data.date + '　·　' + data.source
          : '尚无已同步的欠料数据。请先在日欠料看板中同步 RENA 欠料表。';
        list();
      });
    }
    search.oninput = owner.onchange = function () { page = 0; list(); };
    root.querySelector('#wbRefresh').onclick = load;
    load();
  }
  HLH.views = HLH.views || {};
  HLH.views.workbench = { mount: mount };
}(window));

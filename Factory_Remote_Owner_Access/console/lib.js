/* Factory Tantra Owner Console - pure rendering helpers (data -> HTML strings). No DOM access, no inline styles/handlers
   (the page's Content-Security-Policy forbids them). Every dynamic value goes through esc(). */
(function (root) {
  'use strict';
  const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const num = (v, d = 0) => (v == null || v === '' || isNaN(v)) ? '–' : Number(v).toLocaleString('en-IN', { maximumFractionDigits: d });
  const pct = (v, d = 1) => (v == null ? '–' : (Number(v) * 100).toFixed(d) + '%');
  const money = (v) => (v == null ? '–' : '₹' + Number(v).toLocaleString('en-IN', { maximumFractionDigits: 2 }));
  const bytes = (b) => {
    if (b == null) return '–';
    const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0; let x = Number(b);
    while (x >= 1024 && i < u.length - 1) { x /= 1024; i++; }
    return x.toFixed(i ? 1 : 0) + ' ' + u[i];
  };
  const date = (v) => (v ? esc(String(v).slice(0, 10)) : '–');
  const badge = (text, kind) => `<span class="badge ${esc(kind || 'neutral')}">${esc(text)}</span>`;
  const riskBadge = (r) => badge(String(r).replace(/_/g, ' '), { late: 'bad', high: 'bad', medium: 'warn', low: 'good', insufficient_data: 'neutral', no_delivery_date: 'neutral' }[r]);

  function card(title, value, sub, kind) {
    return `<div class="card ${esc(kind || '')}"><div class="card-title">${esc(title)}</div><div class="card-value">${esc(value)}</div>${sub ? `<div class="card-sub">${esc(sub)}</div>` : ''}</div>`;
  }
  function note(text, kind) { return text ? `<p class="note ${esc(kind || '')}">${esc(text)}</p>` : ''; }
  function section(title, body, extra) { return `<section class="panel"><h2>${esc(title)}${extra || ''}</h2>${body}</section>`; }

  /* cols: [{key, label, num?, fmt?: (value,row)=>html (must escape itself), raw?: true}] */
  function table(id, cols, rows, opts) {
    opts = opts || {};
    if (!rows || !rows.length) return `<p class="empty">${esc(opts.empty || 'No data.')}</p>`;
    const head = cols.map((c, i) => `<th data-col="${i}" class="${c.num ? 'num ' : ''}sortable">${esc(c.label)}</th>`).join('');
    const body = rows.map((r) => '<tr>' + cols.map((c) => {
      const v = r[c.key];
      const cell = c.fmt ? c.fmt(v, r) : esc(v == null ? '–' : v);
      const sortv = typeof v === 'number' ? v : (v == null ? '' : String(v));
      return `<td class="${c.num ? 'num' : ''}" data-v="${esc(sortv)}">${cell}</td>`;
    }).join('') + '</tr>').join('');
    const filter = opts.filter === false ? '' : `<input type="search" class="tbl-filter" data-table="${esc(id)}" placeholder="Filter…" aria-label="Filter table">`;
    const csv = opts.csv ? `<button class="btn small" data-export="${esc(opts.csv)}">Export CSV</button>` : '';
    return `<div class="tbl-tools">${filter}${csv}</div><div class="tbl-wrap"><table id="${esc(id)}" class="data"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
  }

  /* Horizontal bar chart as inline SVG. items: [{label, value}] */
  function bars(items, opts) {
    opts = opts || {};
    const data = (items || []).filter((i) => i.value != null && !isNaN(i.value));
    if (!data.length) return '<p class="empty">Nothing to chart yet.</p>';
    const max = Math.max.apply(null, data.map((d) => Math.abs(d.value))) || 1;
    const rowH = 28, left = 150, width = 640, h = data.length * rowH + 8;
    const fmt = opts.fmt || ((v) => num(v, 1));
    const rows = data.map((d, i) => {
      const w = Math.max(2, Math.round((Math.abs(d.value) / max) * (width - left - 90)));
      const y = i * rowH + 4;
      return `<text x="0" y="${y + 17}" class="chart-label">${esc(String(d.label).slice(0, 22))}</text>` +
        `<rect x="${left}" y="${y + 3}" width="${w}" height="16" rx="3" class="bar ${d.value < 0 ? 'neg' : ''}"></rect>` +
        `<text x="${left + w + 6}" y="${y + 17}" class="chart-val">${esc(fmt(d.value))}</text>`;
    }).join('');
    return `<svg class="chart" viewBox="0 0 ${width} ${h}" role="img" aria-label="${esc(opts.title || 'chart')}">${rows}</svg>`;
  }

  // ---------------------------------------------------------------- views
  function overview(o) {
    const st = o.orders_by_status || {};
    const risks = o.orders_at_risk || {};
    const d = o.delivery || {};
    const f = (o.finance && o.finance.months) || [];
    const bn = o.bottleneck;
    return `<div class="cards">${card('Open / in progress', num((st.open || 0) + (st.in_progress || 0)), 'orders')}` +
      card('Completed (all time)', num(st.completed || 0), 'orders') +
      card('Pieces completed', num(o.pieces_completed_in_window), 'last ' + o.window_days + ' days') +
      card('Rejection rate', pct(o.rejection_rate), num(o.pieces_rejected_in_window) + ' pieces rejected', (o.rejection_rate || 0) > 0.05 ? 'warn' : '') +
      card('On-time delivery', d.on_time_rate == null ? '–' : pct(d.on_time_rate, 0), d.orders_measured ? d.orders_measured + ' orders measured' : 'no completed orders with delivery dates') +
      card('Orders at risk', num((risks.late || 0) + (risks.high || 0)), 'late or high risk', ((risks.late || 0) + (risks.high || 0)) ? 'bad' : 'good') + '</div>' +
      section('Bottleneck', bn ? `<p><strong>${esc(bn.process)}</strong> has ${num(bn.pending_pieces)} pieces waiting; at its recent pace (${num(bn.pieces_per_day, 1)} pieces/day) that is about <strong>${num(bn.days_to_clear_backlog, 1)} working days</strong> of work.</p>` : '<p class="empty">No bottleneck can be named yet (needs at least 3 days of recorded output in a department with pending work).</p>') +
      section('Revenue and actual expenses by month', f.length ? table('t-fin', [{ key: 'month', label: 'Month' }, { key: 'revenue_completed_orders', label: 'Revenue', num: true, fmt: money }, { key: 'actual_expenses', label: 'Actual expenses', num: true, fmt: money }], f, { filter: false }) + note(o.finance.note) : '<p class="empty">No prices or cost entries have been recorded yet. Enter them under Profitability (owner only).</p>');
  }

  function risk(r) {
    const cols = [{ key: 'order_number', label: 'Order' }, { key: 'company', label: 'Customer' }, { key: 'delivery_date', label: 'Delivery', fmt: date },
      { key: 'delay_risk', label: 'Risk', fmt: riskBadge }, { key: 'remaining_pieces', label: 'Remaining', num: true, fmt: (v) => num(v) },
      { key: 'current_departments', label: 'Now in', fmt: (v) => esc((v || []).join(', ')) }, { key: 'expected_completion', label: 'Expected', fmt: date },
      { key: 'reason', label: 'Why' }];
    return section('Orders at risk of missing delivery', table('t-risk', cols, r.orders, { csv: 'delay-risk', empty: 'No open orders.' }) + note(r.method, 'muted'));
  }

  function bottlenecks(b) {
    const cols = [{ key: 'process', label: 'Department' }, { key: 'pending_pieces', label: 'Pending', num: true, fmt: (v) => num(v) },
      { key: 'pieces_per_day', label: 'Pieces/day', num: true, fmt: (v) => num(v, 1) }, { key: 'days_to_clear_backlog', label: 'Days to clear', num: true, fmt: (v) => num(v, 1) },
      { key: 'machine_downtime_minutes', label: 'Downtime (min)', num: true, fmt: (v) => num(v) }, { key: 'employees_with_matching_job_title', label: 'Staff', num: true },
      { key: 'delayed_steps', label: 'Past deadline', num: true }, { key: 'confidence', label: 'Data' }];
    const chart = bars(b.processes.filter((p) => p.days_to_clear_backlog != null).map((p) => ({ label: p.process, value: p.days_to_clear_backlog })), { title: 'Days to clear backlog', fmt: (v) => num(v, 1) + ' d' });
    return section('Days of work waiting, by department', chart) + section('Department detail', table('t-bn', cols, b.processes, { csv: 'bottlenecks' }) + note(b.method, 'muted') +
      (b.missing.length ? note('No prediction for: ' + b.missing.join(', ') + ' (not enough recorded output yet).', 'warn') : ''));
  }

  function capacity(c) {
    const cols = [{ key: 'process', label: 'Department' }, { key: 'daily_capacity', label: 'Per day', num: true, fmt: (v) => num(v, 1) }, { key: 'weekly_capacity', label: 'Per week', num: true, fmt: (v) => num(v) },
      { key: 'committed_pieces', label: 'Committed', num: true, fmt: (v) => num(v) }, { key: 'capacity_in_horizon', label: 'Capacity in ' + c.horizon_days + ' d', num: true, fmt: (v) => num(v) },
      { key: 'available_in_horizon', label: 'Available', num: true, fmt: (v, r) => v == null ? badge('no history', 'neutral') : (v < 0 ? badge(num(v), 'bad') : esc(num(v))) }, { key: 'note', label: 'Note' }];
    const extra = c.additional_capacity_pieces == null ? 'cannot be estimated yet' : num(c.additional_capacity_pieces) + ' pieces' + (c.limiting_department ? ' (limited by ' + c.limiting_department + ')' : '');
    return `<div class="cards">${card('Room for new work', c.additional_capacity_pieces == null ? '–' : num(c.additional_capacity_pieces), extra)}` +
      card('Avg pieces per component', num(c.average_pieces_per_component, 1), 'from existing orders') + card('Basis', 'ESTIMATE', 'last ' + c.history_days + ' days of output', 'warn') + '</div>' +
      section('Capacity by department', table('t-cap', cols, c.departments, { csv: 'capacity' }) + note(c.note, 'muted'));
  }

  function quality(q) {
    const dep = [{ key: 'process', label: 'Department' }, { key: 'good', label: 'Good', num: true }, { key: 'rejected', label: 'Rejected', num: true }, { key: 'rework', label: 'Rework', num: true },
      { key: 'rejection_rate', label: 'Rejection rate', num: true, fmt: (v) => pct(v) }];
    const kv = (o) => Object.keys(o || {}).map((k) => ({ label: k, value: o[k] }));
    return note(q.fairness_note, 'muted') + section('By department', table('t-q', dep, q.by_department, { csv: 'quality-departments' })) +
      section('Rejected pieces by machine', bars(kv(q.rejections_by_machine), { title: 'by machine', fmt: (v) => num(v) })) +
      section('Rejected pieces by material and thickness', bars(kv(q.rejections_by_material_thickness), { title: 'by material', fmt: (v) => num(v) })) +
      section('Drawings with repeated rejections', table('t-qd', [{ key: 'drawing', label: 'Drawing / part' }, { key: 'rejected', label: 'Rejected', num: true }, { key: 'days_with_rejects', label: 'Days', num: true }], q.recurring_by_drawing, { filter: false, empty: 'None.' })) +
      note(q.defect_categories && q.defect_categories.note, 'warn');
  }

  function utilisation(u) {
    const e = [{ key: 'name', label: 'Employee' }, { key: 'active_days', label: 'Active days', num: true }, { key: 'pieces', label: 'Pieces', num: true, fmt: (v) => num(v) },
      { key: 'standard_minutes_produced', label: 'Std minutes', num: true, fmt: (v) => num(v) }, { key: 'utilisation_vs_workday', label: 'vs 8-hour day', num: true, fmt: (v) => pct(v, 0) }];
    const m = [{ key: 'name', label: 'Machine' }, { key: 'active_days', label: 'Active days', num: true }, { key: 'pieces', label: 'Pieces', num: true, fmt: (v) => num(v) },
      { key: 'standard_minutes_produced', label: 'Std minutes', num: true, fmt: (v) => num(v) }, { key: 'utilisation_vs_factory_days', label: 'Utilisation', num: true, fmt: (v) => pct(v, 0) },
      { key: 'downtime_minutes', label: 'Downtime (min)', num: true, fmt: (v) => num(v) }];
    return section('Employees', table('t-ue', e, u.employees, { csv: 'utilisation-employees' })) + section('Machines', table('t-um', m, u.machines, { csv: 'utilisation-machines', empty: 'No production has been recorded against a machine.' })) + note(u.method, 'muted');
  }

  function inventory(i) {
    return section('Below minimum stock', table('t-inv', [{ key: 'name', label: 'Item' }, { key: 'quantity', label: 'In stock', num: true }, { key: 'min_stock', label: 'Minimum', num: true }, { key: 'unit', label: 'Unit' }], i.below_minimum, { csv: 'inventory-below-minimum', empty: 'Nothing is below its minimum.' })) +
      section('Days of cover at the recent usage rate', table('t-cov', [{ key: 'name', label: 'Item' }, { key: 'available', label: 'Available', num: true, fmt: (v) => num(v, 1) }, { key: 'used_in_window', label: 'Used', num: true, fmt: (v) => num(v, 1) }, { key: 'days_of_cover', label: 'Days of cover', num: true, fmt: (v) => num(v, 1) }], i.days_of_cover, { filter: false, empty: 'No recorded usage in this period.' })) +
      section('No movement for 90 days', table('t-dead', [{ key: 'name', label: 'Item' }, { key: 'quantity', label: 'Quantity', num: true }, { key: 'last_movement', label: 'Last movement', fmt: date }], i.no_movement_90_days, { filter: false, empty: 'None.' })) + note(i.note, 'muted');
  }

  function profitability(p) {
    const cols = [{ key: 'order_number', label: 'Order', fmt: (v, r) => `<a href="#finance/${esc(r.order_id)}">${esc(v)}</a>` }, { key: 'status', label: 'Status' },
      { key: 'customer_price', label: 'Price', num: true, fmt: money }, { key: 'actual_cost', label: 'Actual cost', num: true, fmt: money }, { key: 'estimated_cost', label: 'Estimated cost', num: true, fmt: money },
      { key: 'contribution_actual', label: 'Contribution', num: true, fmt: money }, { key: 'margin_pct_actual', label: 'Margin', num: true, fmt: (v) => v == null ? '–' : esc(v) + '%' },
      { key: 'missing', label: 'Missing data', fmt: (v) => esc((v || []).join('; ')) }];
    return `<div class="cards">${card('Orders with complete data', num(p.orders_with_complete_data) + ' / ' + num(p.orders_total), 'price + actual cost entered')}` +
      card('Total contribution', money(p.total_contribution_actual), 'only where complete') + '</div>' +
      section('Orders', table('t-prof', cols, p.orders, { csv: 'profitability' }) + note(p.note, 'muted'));
  }

  function storage(d) {
    const lines = [['Database', d.database_bytes], ['  of which indexes', d.index_bytes], ['Drawing storage (indexed PDFs)', d.drawing_storage_bytes], ['Attachments', d.attachment_bytes],
      ['Photographs', d.photograph_bytes], ['Logs', d.log_bytes], ['Temporary files', d.temporary_bytes], ['Backups', d.backup_bytes], ['Total', d.total_bytes]];
    const warn = (d.warnings || []).map((w) => note(w, 'warn')).join('');
    const growth = d.growth && d.growth.bytes_per_day != null ? bytes(d.growth.bytes_per_day) + ' / day' : 'not enough history';
    const bk = (d.backups && d.backups.backups) || [];
    return warn + `<div class="cards">${card('Disk used', d.disk.used_pct + '%', bytes(d.disk.free_bytes) + ' free', d.disk.used_pct > 85 ? 'bad' : '')}` + card('Growth', growth, d.estimated_days_until_disk_full != null ? '≈ ' + d.estimated_days_until_disk_full + ' days until full' : (d.capacity_note || '')) +
      card('Last clean-up', d.last_cleanup ? String(d.last_cleanup).slice(0, 10) : 'never', 'next: ' + (d.next_scheduled_cleanup ? String(d.next_scheduled_cleanup).slice(0, 10) : '–')) +
      card('Duplicate PDFs', num(d.duplicates.duplicate_groups), bytes(d.duplicates.reclaimable_bytes) + ' reclaimable (report only)') + '</div>' +
      section('Where the space goes', table('t-st', [{ key: 0, label: 'Area' }, { key: 1, label: 'Size', num: true, fmt: (v) => esc(bytes(v)) }], lines.map((l) => ({ 0: l[0], 1: l[1] })), { filter: false })) +
      section('Largest files', table('t-big', [{ key: 'kind', label: 'Kind' }, { key: 'name', label: 'Name' }, { key: 'bytes', label: 'Size', num: true, fmt: (v) => esc(bytes(v)) }], d.largest_files, { filter: false, empty: 'None.' })) +
      section('Backups', table('t-bk', [{ key: 'name', label: 'File' }, { key: 'location', label: 'Where' }, { key: 'created', label: 'Created', fmt: date }, { key: 'bytes', label: 'Size', num: true, fmt: (v) => esc(bytes(v)) }, { key: 'ok', label: 'Verified', fmt: (v) => badge(v ? 'valid' : 'FAILED', v ? 'good' : 'bad') }], bk, { filter: false, empty: 'No backups yet.' })) +
      section('Clean-up', '<p>Preview what would be removed (nothing is deleted by a preview):</p><button class="btn" id="btn-cleanup-dry">Preview clean-up</button> <button class="btn danger" id="btn-cleanup-run">Run clean-up now</button><div id="cleanup-out"></div>');
  }

  function security(s) {
    return `<div class="cards">${card('Failed sign-ins', num(s.failures), 'last ' + s.window_hours + ' h', s.failures > 20 ? 'bad' : '')}${card('Suspicious addresses', num((s.suspicious || []).length), '10 or more failures', (s.suspicious || []).length ? 'bad' : 'good')}</div>` +
      section('Recent failures', table('t-sec', [{ key: 'at', label: 'When', fmt: (v) => esc(String(v || '').replace('T', ' ').slice(0, 19)) }, { key: 'username', label: 'Username typed' }, { key: 'ip', label: 'Address' }, { key: 'reason', label: 'Reason' }], s.recent, { empty: 'No failed sign-ins in this period.' })) +
      note('Passwords are never recorded. Accounts lock for 15 minutes after 5 wrong passwords.', 'muted');
  }

  function orderFinance(f) {
    const e = (f.entries || []).map((x) => ({ id: x.id, kind: x.kind, basis: x.basis, amount: x.amount, incurred_on: x.incurred_on, note: x.note, state: x.voided ? 'voided: ' + x.void_reason : 'active' }));
    const sum = `<div class="cards">${card('Customer price', money(f.customer_price))}${card('Actual cost', money(f.actual_cost), 'entered as actual')}${card('Estimated cost', money(f.estimated_cost), 'kept separate', 'warn')}${card('Contribution (actual)', money(f.contribution_actual), f.margin_pct_actual != null ? f.margin_pct_actual + '% margin' : 'needs price + actual cost')}</div>`;
    const forms = `<form id="form-price" class="inline"><label>Customer price <input name="customer_price" type="number" step="0.01" min="0" required></label><button class="btn">Save price</button></form>` +
      `<form id="form-cost" class="inline"><label>Kind <select name="kind">${['material', 'labour', 'machine', 'electricity', 'outsourced', 'rework', 'other'].map((k) => `<option>${k}</option>`).join('')}</select></label>` +
      `<label>Basis <select name="basis"><option>actual</option><option>estimate</option></select></label><label>Amount <input name="amount" type="number" step="0.01" min="0" required></label>` +
      `<label>Note <input name="note" maxlength="300"></label><button class="btn">Add cost</button></form>`;
    return `<p><a href="#finance">← all orders</a></p><h2>Order ${esc(f.order_number)}</h2>` + sum + note((f.missing || []).length ? 'Missing: ' + f.missing.join('; ') : '', 'warn') + section('Add data', forms) +
      section('Entries (never edited or deleted - wrong ones are voided)', table('t-ent', [{ key: 'id', label: '#' }, { key: 'kind', label: 'Kind' }, { key: 'basis', label: 'Basis' }, { key: 'amount', label: 'Amount', num: true, fmt: money }, { key: 'incurred_on', label: 'Date', fmt: date }, { key: 'note', label: 'Note' }, { key: 'state', label: 'State', fmt: (v, r) => (v === 'active' ? `<button class="btn small" data-void="${esc(r.id)}">Void</button>` : esc(v)) }], e, { filter: false, empty: 'No entries yet.' }));
  }

  const api = { esc, num, pct, money, bytes, date, badge, riskBadge, card, note, section, table, bars, views: { overview, risk, bottlenecks, capacity, quality, utilisation, inventory, profitability, storage, security, orderFinance } };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.TantraLib = api;
})(typeof window !== 'undefined' ? window : globalThis);

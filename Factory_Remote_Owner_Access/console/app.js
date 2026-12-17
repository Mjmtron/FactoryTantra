/* Factory Tantra Owner Console - browser shell. Talks only to this server's API. The access token lives in memory; the
   refresh token is an HttpOnly cookie that scripts cannot read. */
(function () {
  'use strict';
  const L = window.TantraLib, $ = (s) => document.querySelector(s);
  let token = null, user = null, timer = null, current = { route: 'overview', arg: null };

  const PAGES = [
    { id: 'overview', title: 'Business overview', perm: 'dashboard.owner', path: (d) => '/owner/overview?days=' + d, view: 'overview' },
    { id: 'risk', title: 'Orders at risk', perm: 'dashboard.owner', path: (d) => '/owner/delay-risk?days=' + d, view: 'risk' },
    { id: 'bottlenecks', title: 'Departments & bottlenecks', perm: 'dashboard.owner', path: (d) => '/owner/bottlenecks?days=' + d, view: 'bottlenecks' },
    { id: 'capacity', title: 'Capacity planning', perm: 'dashboard.owner', path: (d) => '/owner/capacity?days=' + d, view: 'capacity' },
    { id: 'quality', title: 'Quality & rejections', perm: 'dashboard.owner', path: (d) => '/owner/quality?days=' + d, view: 'quality' },
    { id: 'people', title: 'Employee & machine utilisation', perm: 'dashboard.owner', path: (d) => '/owner/utilisation?days=' + d, view: 'utilisation' },
    { id: 'inventory', title: 'Inventory intelligence', perm: 'dashboard.owner', path: (d) => '/owner/inventory?days=' + d, view: 'inventory' },
    { id: 'finance', title: 'Profitability', perm: 'finance.read', path: () => '/owner/finance/profitability', view: 'profitability' },
    { id: 'storage', title: 'Storage health', perm: 'storage.manage', path: () => '/storage/dashboard', view: 'storage' },
    { id: 'security', title: 'Security', perm: 'audit.read', path: (d) => '/owner/security/login-failures?hours=' + Math.min(d * 24, 720), view: 'security' },
  ];

  async function raw(path, opts, retry) {
    opts = opts || {};
    const headers = Object.assign({ Accept: 'application/json' }, opts.headers || {});
    if (token) headers.Authorization = 'Bearer ' + token;
    if (opts.json !== undefined) { headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(opts.json); }
    const r = await fetch(path, { method: opts.method || 'GET', headers, body: opts.body, credentials: 'same-origin' });
    if (r.status === 401 && retry !== false && await refresh()) return raw(path, opts, false);
    if (r.status === 401) { showLogin(); throw new Error('Signed out'); }
    return r;
  }
  async function api(path, opts) {
    const r = await raw(path, opts);
    let body = null;
    try { body = await r.json(); } catch (e) { /* empty */ }
    if (!r.ok) throw new Error((body && body.detail && (typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail))) || ('Request failed (' + r.status + ')'));
    return body;
  }
  async function refresh() {
    try {
      const r = await fetch('/auth/web/refresh', { method: 'POST', headers: { 'X-Tantra-Web': '1' }, credentials: 'same-origin' });
      if (!r.ok) return false;
      const b = await r.json(); token = b.access_token; user = b.user; schedule(b.expires_minutes); return true;
    } catch (e) { return false; }
  }
  function schedule(min) { clearTimeout(timer); timer = setTimeout(refresh, Math.max((min || 30) - 2, 1) * 60000); }

  function showLogin(msg) {
    token = null; user = null; clearTimeout(timer);
    $('#app-view').classList.add('hidden'); $('#login-view').classList.remove('hidden');
    $('#https-warning').classList.toggle('hidden', location.protocol === 'https:' || ['localhost', '127.0.0.1'].includes(location.hostname));
    const e = $('#login-error'); e.textContent = msg || ''; e.classList.toggle('hidden', !msg);
  }
  function showApp() {
    $('#login-view').classList.add('hidden'); $('#app-view').classList.remove('hidden');
    $('#who').textContent = user.full_name + ' (' + user.role + ')';
    const perms = new Set(user.permissions);
    $('#nav').innerHTML = PAGES.filter((p) => perms.has(p.perm)).map((p) => `<a href="#${L.esc(p.id)}" data-id="${L.esc(p.id)}">${L.esc(p.title)}</a>`).join('');
    route();
  }

  async function login(ev) {
    ev.preventDefault();
    const f = ev.target, btn = f.querySelector('button');
    btn.disabled = true;
    try {
      const r = await fetch('/auth/web/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin',
        body: JSON.stringify({ username: f.elements.username.value.trim(), password: f.elements.password.value, device_name: navigator.platform || 'browser' }) });
      const b = await r.json().catch(() => ({}));
      if (!r.ok) { showLogin(typeof b.detail === 'string' ? b.detail : 'Sign-in failed'); return; }
      token = b.access_token; user = b.user; schedule(b.expires_minutes); f.elements.password.value = ''; showApp();
    } catch (e) { showLogin('Cannot reach the server'); } finally { btn.disabled = false; }
  }
  async function logout() {
    try { await fetch('/auth/web/logout', { method: 'POST', headers: { 'X-Tantra-Web': '1' }, credentials: 'same-origin' }); } catch (e) { /* ignore */ }
    showLogin();
  }

  function parseHash() { const h = location.hash.replace(/^#/, '').split('/'); return { route: h[0] || 'overview', arg: h[1] || null }; }
  function days() { return parseInt($('#period').value, 10) || 30; }

  async function route() {
    if (!user) return;
    current = parseHash();
    const perms = new Set(user.permissions);
    document.querySelectorAll('#nav a').forEach((a) => a.classList.toggle('active', a.dataset.id === current.route));
    const c = $('#content');
    if (current.route === 'finance' && current.arg) {
      if (!perms.has('finance.read')) { c.innerHTML = L.note('Owner-only page.', 'bad'); return; }
      $('#page-title').textContent = 'Order profitability';
      return load(c, () => api('/owner/finance/orders/' + encodeURIComponent(current.arg)), (d) => L.views.orderFinance(d));
    }
    const page = PAGES.find((p) => p.id === current.route && perms.has(p.perm)) || PAGES.find((p) => perms.has(p.perm));
    if (!page) { c.innerHTML = L.note('Your role has no console pages.', 'bad'); return; }
    $('#page-title').textContent = page.title;
    $('.period').classList.toggle('hidden', ['finance', 'storage'].includes(page.id));
    load(c, () => api(page.path(days())), (d) => L.views[page.view](d));
  }
  let loadSeq = 0;   // only the newest navigation may draw: a slow response for a page you already left is discarded
  async function load(c, fetcher, render) {
    const mine = ++loadSeq;
    c.innerHTML = '<p class="empty">Loading…</p>';
    try {
      const data = await fetcher();
      if (mine !== loadSeq) return;
      c.innerHTML = render(data); wire(c);
    } catch (e) { if (mine === loadSeq) c.innerHTML = L.note('Could not load: ' + e.message, 'bad'); }
  }

  // ---- table sorting / filtering / CSV export / actions (event delegation; no inline handlers because of the CSP)
  function wire(c) {
    c.querySelectorAll('th.sortable').forEach((th) => th.addEventListener('click', () => sortTable(th)));
    c.querySelectorAll('.tbl-filter').forEach((i) => i.addEventListener('input', () => filterTable(i)));
    c.querySelectorAll('[data-export]').forEach((b) => b.addEventListener('click', () => exportCsv(b.dataset.export, b)));
    c.querySelectorAll('[data-void]').forEach((b) => b.addEventListener('click', () => voidEntry(b.dataset.void)));
    const fp = c.querySelector('#form-price'), fc = c.querySelector('#form-cost');
    if (fp) fp.addEventListener('submit', (e) => { e.preventDefault(); mutate(() => api('/owner/finance/orders/' + current.arg + '/price', { method: 'PUT', json: { customer_price: parseFloat(fp.elements.customer_price.value) } })); });
    if (fc) fc.addEventListener('submit', (e) => { e.preventDefault(); mutate(() => api('/owner/finance/orders/' + current.arg + '/costs', { method: 'POST', json: { kind: fc.elements.kind.value, basis: fc.elements.basis.value, amount: parseFloat(fc.elements.amount.value), note: fc.elements.note.value } })); });
    const d = c.querySelector('#btn-cleanup-dry'), r = c.querySelector('#btn-cleanup-run');
    if (d) d.addEventListener('click', () => cleanup(true));
    if (r) r.addEventListener('click', () => { if (confirm('Delete the files listed in the preview? Protected data is never touched.')) cleanup(false); });
  }
  function sortTable(th) {
    const t = th.closest('table'), i = +th.dataset.col, asc = th.dataset.dir !== 'asc';
    t.querySelectorAll('th').forEach((x) => delete x.dataset.dir); th.dataset.dir = asc ? 'asc' : 'desc';
    const rows = Array.from(t.tBodies[0].rows), numeric = th.classList.contains('num');
    rows.sort((a, b) => {
      const x = a.cells[i].dataset.v, y = b.cells[i].dataset.v;
      const r = numeric ? ((x === '' ? -Infinity : +x) - (y === '' ? -Infinity : +y)) : x.localeCompare(y);
      return asc ? r : -r;
    });
    rows.forEach((r) => t.tBodies[0].appendChild(r));
  }
  function filterTable(inp) {
    const t = document.getElementById(inp.dataset.table), q = inp.value.toLowerCase();
    Array.from(t.tBodies[0].rows).forEach((r) => { r.classList.toggle('hidden', q && !r.textContent.toLowerCase().includes(q)); });
  }
  async function exportCsv(kind, btn) {
    btn.disabled = true;
    try {
      const r = await raw('/owner/export/' + encodeURIComponent(kind) + '.csv?days=' + days());
      if (!r.ok) throw new Error('Export failed (' + r.status + ')');
      const url = URL.createObjectURL(await r.blob()), a = document.createElement('a');
      a.href = url; a.download = 'tantra_' + kind + '.csv'; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
    } catch (e) { alert(e.message); } finally { btn.disabled = false; }
  }
  async function mutate(fn) { try { await fn(); route(); } catch (e) { alert(e.message); } }
  function voidEntry(id) { const reason = prompt('Why is this entry wrong? (required)'); if (reason && reason.length >= 3) mutate(() => api('/owner/finance/costs/' + id + '/void', { method: 'POST', json: { reason } })); }
  async function cleanup(dry) {
    const out = $('#cleanup-out'); out.innerHTML = '<p class="empty">Working…</p>';
    try {
      const r = await api('/storage/cleanup?dry_run=' + dry, { method: 'POST' });
      const w = (r.warnings || []).map((x) => L.note(x, 'warn')).join('');
      out.innerHTML = L.note((dry ? 'Preview: would delete ' : 'Deleted ') + r.files_deleted + ' file(s), freeing ' + L.bytes(r.bytes_freed) + '. Skipped: ' + r.files_skipped + '.') + w;
    } catch (e) { out.innerHTML = L.note(e.message, 'bad'); }
  }

  document.addEventListener('DOMContentLoaded', async () => {
    $('#login-form').addEventListener('submit', login);
    $('#btn-logout').addEventListener('click', logout);
    $('#btn-refresh').addEventListener('click', route);
    $('#period').addEventListener('change', route);
    window.addEventListener('hashchange', route);
    if (await refresh()) showApp(); else showLogin();
  });
})();

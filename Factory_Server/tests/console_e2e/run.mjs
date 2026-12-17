// End-to-end test of the Owner Console: loads the real page + scripts in jsdom and talks to a live server.
// usage: node run.mjs <baseUrl> <ownerUser> <ownerPassword> <employeeUser> <employeePassword> <orderId>
import { JSDOM, ResourceLoader } from 'jsdom';
const [base, ownerU, ownerP, empU, empP, orderId] = process.argv.slice(2);
const noData = orderId === '0';   // empty database (remote-access smoke test): skip the checks that need an order
const results = [];
const check = (name, ok, extra) => { results.push({ name, ok: !!ok, extra: extra || '' }); if (!ok) console.error('FAIL', name, extra || ''); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(fn, what, ms = 8000) { const t = Date.now(); while (Date.now() - t < ms) { try { const v = fn(); if (v) return v; } catch (e) { /* retry */ } await sleep(40); } throw new Error('timeout waiting for ' + what); }

function cookieFetch(jar) {
  return async (url, init = {}) => {
    const u = new URL(url, base + '/owner-console/');
    const headers = new Headers(init.headers || {});
    const send = [...jar.entries()].filter(([, c]) => u.pathname.startsWith(c.path)).map(([k, c]) => `${k}=${c.value}`).join('; ');
    if (send) headers.set('Cookie', send);
    const r = await fetch(u, { ...init, headers, redirect: 'manual' });
    for (const sc of r.headers.getSetCookie()) {
      const [kv, ...attrs] = sc.split(';'); const [k, v] = [kv.slice(0, kv.indexOf('=')), kv.slice(kv.indexOf('=') + 1)];
      const path = (attrs.map((a) => a.trim()).find((a) => a.toLowerCase().startsWith('path=')) || 'path=/').slice(5);
      if (/max-age=0/i.test(sc) || v === '' || /expires=thu, 01 jan 1970/i.test(sc)) jar.delete(k); else jar.set(k, { value: v, path, flags: sc.toLowerCase() });
    }
    return r;
  };
}

async function openConsole(jar, dialogs = {}) {
  const dom = await JSDOM.fromURL(base + '/owner-console/', {
    runScripts: 'dangerously', resources: 'usable', pretendToBeVisual: true,
    beforeParse(w) {
      w.fetch = cookieFetch(jar); w.URL.createObjectURL = () => 'blob:x'; w.URL.revokeObjectURL = () => {};
      w.confirm = () => true; w.prompt = () => dialogs.prompt || null; w.alert = (m) => { w.__alerts = (w.__alerts || []).concat(m); };
      w.Blob = Blob; w.HTMLAnchorElement.prototype.click = function () { w.__downloads = (w.__downloads || []).concat(this.download); };
    },
  });
  await until(() => dom.window.TantraLib && dom.window.document.readyState === 'complete', 'scripts loaded');
  return dom;
}
const $ = (w, s) => w.document.querySelector(s);
const visible = (w, s) => { const e = $(w, s); return e && !e.classList.contains('hidden'); };

async function signIn(w, u, p) {
  const f = $(w, '#login-form'); f.elements.username.value = u; f.elements.password.value = p;
  f.dispatchEvent(new w.Event('submit', { cancelable: true, bubbles: true }));
}

try {
  // ---------- static security: no inline scripts / handlers / styles (the CSP forbids them)
  const html = await (await fetch(base + '/owner-console/')).text();
  check('page has no inline <script>', !/<script(?![^>]*\bsrc=)[^>]*>/i.test(html));
  check('page has no inline event handlers or style attributes', !/\son\w+\s*=|\sstyle\s*=/.test(html));
  const csp = (await fetch(base + '/owner-console/')).headers.get('content-security-policy') || '';
  check('CSP header present', csp.includes("script-src 'self'") && csp.includes("frame-ancestors 'none'"));

  // ---------- bad login / employee refused
  const jarE = new Map(); let dom = await openConsole(jarE); let w = dom.window;
  await until(() => visible(w, '#login-view'), 'login view');
  check('login view shown when signed out', visible(w, '#login-view') && !visible(w, '#app-view'));
  check('plain-http warning shown for non-localhost? (localhost: hidden)', !visible(w, '#https-warning'));
  await signIn(w, 'nobody', 'wrongpassword1');
  await until(() => visible(w, '#login-error'), 'error shown');
  check('wrong password shows an error', /invalid username or password/i.test($(w, '#login-error').textContent));
  await signIn(w, empU, empP);
  await until(() => /owner and administrators/.test($(w, '#login-error').textContent), 'employee refusal');
  check('employee cannot enter the console', visible(w, '#login-view'));
  check('no session cookie kept for refused employee', !jarE.has('tantra_rt'));
  dom.window.close();

  // ---------- owner flow
  const jar = new Map(); dom = await openConsole(jar); w = dom.window;
  await until(() => visible(w, '#login-view'), 'login view');
  await signIn(w, ownerU, ownerP);
  await until(() => visible(w, '#app-view'), 'app view');
  const ck = jar.get('tantra_rt');
  check('refresh cookie is HttpOnly + SameSite=Strict + scoped to /auth/web', ck && ck.flags.includes('httponly') && ck.flags.includes('samesite=strict') && ck.path === '/auth/web');
  check('refresh token is not readable from page scripts', !w.document.cookie.includes('tantra_rt'));
  await until(() => $(w, '#nav a'), 'nav');
  const navIds = [...w.document.querySelectorAll('#nav a')].map((a) => a.dataset.id);
  check('owner sees all pages', ['overview', 'risk', 'bottlenecks', 'capacity', 'quality', 'people', 'inventory', 'finance', 'storage', 'security'].every((x) => navIds.includes(x)), navIds.join());
  await until(() => $(w, '#content .cards'), 'overview cards');
  check('overview renders KPI cards', w.document.querySelectorAll('#content .card').length >= 6 && $(w, '#page-title').textContent === 'Business overview');

  for (const id of navIds) {
    w.location.hash = '#' + id;
    await until(() => !$(w, '#content').textContent.includes('Loading…') && $(w, '#content').children.length, 'page ' + id);
    const txt = $(w, '#content').textContent;
    check(`page "${id}" loads without error`, !/Could not load/.test(txt) && txt.length > 30, txt.slice(0, 80));
  }

  if (!noData) {
  // tables: sort + filter + XSS escaping (the pytest fixture created a customer named with HTML)
  w.location.hash = '#risk';
  await until(() => $(w, '#t-risk'), 'risk table');
  check('HTML in data is escaped (no injected <img>)', !$(w, '#content img') && $(w, '#t-risk').textContent.includes('<img'));
  const th = $(w, '#t-risk th'); th.click(); const d1 = th.dataset.dir; th.click();
  check('column sort toggles direction', d1 === 'asc' && th.dataset.dir === 'desc');
  const flt = $(w, '.tbl-filter'); flt.value = 'zzz-no-match'; flt.dispatchEvent(new w.Event('input'));
  check('filter hides non-matching rows', [...$(w, '#t-risk').tBodies[0].rows].every((r) => r.classList.contains('hidden')));
  flt.value = ''; flt.dispatchEvent(new w.Event('input'));
  check('clearing the filter shows rows again', [...$(w, '#t-risk').tBodies[0].rows].some((r) => !r.classList.contains('hidden')));
  $(w, '[data-export]').click();
  await until(() => (w.__downloads || []).length, 'csv download');
  check('CSV export downloads a file', w.__downloads[0] === 'tantra_delay-risk.csv');

  }

  // period selector re-queries
  w.location.hash = '#bottlenecks'; await until(() => !$(w, '#content').textContent.includes('Loading…') && $(w, '#content').children.length, 'bottlenecks page');
  const sel = $(w, '#period'); sel.value = '90'; sel.dispatchEvent(new w.Event('change'));
  await sleep(600); check('period change reloads the page without error', $(w, '#content').children.length > 0 && !/Could not load/.test($(w, '#content').textContent));

  if (!noData) {
  // finance: set price, add actual + estimated cost, void
  w.location.hash = '#finance'; await until(() => $(w, '#t-prof'), 'profit table');
  w.location.hash = '#finance/' + orderId; await until(() => $(w, '#form-price'), 'finance form');
  const fp = $(w, '#form-price'); fp.elements.customer_price.value = '1000'; fp.dispatchEvent(new w.Event('submit', { cancelable: true, bubbles: true }));
  await until(() => $(w, '#content').textContent.includes('1,000'), 'price saved');
  const fc = $(w, '#form-cost'); fc.elements.kind.value = 'labour'; fc.elements.basis.value = 'actual'; fc.elements.amount.value = '250'; fc.dispatchEvent(new w.Event('submit', { cancelable: true, bubbles: true }));
  await until(() => $(w, '#content').textContent.includes('750'), 'contribution shown');
  check('contribution = price - actual cost (1000-250)', $(w, '#content').textContent.includes('750') && $(w, '#content').textContent.includes('75% margin'));
  dom.window.prompt = () => 'entered twice by mistake';
  $(w, '[data-void]').click();
  await until(() => $(w, '#content').textContent.includes('voided: entered twice'), 'void shown');
  check('voided entry stays visible in history', $(w, '#content').textContent.includes('voided: entered twice'));

  }
  w.location.hash = '#finance'; await until(() => $(w, '#content').textContent.length > 20, 'finance page');

  // storage preview does not delete anything
  w.location.hash = '#storage'; await until(() => $(w, '#btn-cleanup-dry'), 'storage page');
  $(w, '#btn-cleanup-dry').click(); await until(() => $(w, '#cleanup-out').textContent.includes('Preview'), 'preview text');
  check('clean-up preview works and states a count', /would delete \d+ file/.test($(w, '#cleanup-out').textContent));

  // session restore from cookie (new window, same jar), then logout
  w.close();
  dom = await openConsole(jar); w = dom.window;
  await until(() => visible(w, '#app-view'), 'session restored');
  check('session restored from cookie without typing the password', visible(w, '#app-view'));
  $(w, '#btn-logout').click();
  await until(() => visible(w, '#login-view'), 'logged out');
  check('sign out returns to login and clears cookie', !jar.has('tantra_rt'));
  w.close();
  dom = await openConsole(jar); await sleep(400);
  check('after sign out a reload stays signed out', visible(dom.window, '#login-view'));
  dom.window.close();
} catch (e) {
  check('script completed', false, String(e && e.stack || e));
}
const failed = results.filter((r) => !r.ok);
console.log(JSON.stringify({ total: results.length, failed: failed.length, results }, null, 0));
process.exit(failed.length ? 1 : 0);

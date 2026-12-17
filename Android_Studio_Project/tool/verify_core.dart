// Live verification of the pure-Dart core (API client + models + offline sync engine) against a running server.
//   1) start the server with demo data  (python -m seed.sample_data)
//   2) dart run tool/verify_core.dart http://127.0.0.1:8000
// Uses only dart:io so it runs without Flutter. Exit code 0 = every check passed.
import 'dart:io';

import 'package:factory_tantra/core/models/models.dart';
import 'package:factory_tantra/core/network/api_client.dart';
import 'package:factory_tantra/core/network/api_exception.dart';
import 'package:factory_tantra/core/network/http_transport.dart';
import 'package:factory_tantra/core/network/token_store.dart';
import 'package:factory_tantra/core/sync/local_store.dart';
import 'package:factory_tantra/core/sync/optimistic.dart';
import 'package:factory_tantra/core/sync/sync_engine.dart';

class IoTransport implements HttpTransport {
  final HttpClient _c = HttpClient();
  @override
  Future<TransportResponse> send(
    String method,
    Uri url, {
    Map<String, String>? headers,
    List<int>? body,
    Duration timeout = const Duration(seconds: 15),
  }) async {
    try {
      final req = await _c.openUrl(method, url).timeout(timeout);
      headers?.forEach(req.headers.set);
      if (body != null) req.add(body);
      final res = await req.close().timeout(timeout);
      final bytes = <int>[];
      await for (final chunk in res) {
        bytes.addAll(chunk);
      }
      return TransportResponse(res.statusCode, bytes);
    } on SocketException catch (e) {
      throw NetworkException(e.message);
    }
  }
}

/// Simulates a bad network around the real transport.
class FlakyTransport implements HttpTransport {
  FlakyTransport(this.inner);
  final HttpTransport inner;
  bool offline = false; // request never leaves the phone
  bool dropNextResponse = false; // server RECEIVES and applies it, but the phone never hears back
  @override
  Future<TransportResponse> send(
    String method,
    Uri url, {
    Map<String, String>? headers,
    List<int>? body,
    Duration timeout = const Duration(seconds: 15),
  }) async {
    if (offline) throw NetworkException('simulated: no connectivity');
    final r = await inner.send(method, url, headers: headers, body: body, timeout: timeout);
    if (dropNextResponse && method == 'POST' && url.path.contains('progress')) {
      dropNextResponse = false;
      throw NetworkException('simulated: response lost');
    }
    return r;
  }
}

int passed = 0, failed = 0;
void check(String name, bool ok, [String detail = '']) {
  if (ok) {
    passed++;
    stdout.writeln('  PASS  $name');
  } else {
    failed++;
    stdout.writeln('  FAIL  $name ${detail.isEmpty ? '' : '-> $detail'}');
  }
}

Future<void> main(List<String> args) async {
  final base = args.isNotEmpty ? args.first : 'http://127.0.0.1:8000';
  final io = IoTransport();

  stdout.writeln('== admin: assign work');
  final adminTokens = MemoryTokenStore();
  final admin = ApiClient(baseUrl: base, transport: io, tokens: adminTokens);
  check('server healthy', await admin.checkHealth());
  await admin.login('admin1', 'Demo@12345', device: 'verify');
  final me = AppUser.fromJson(await admin.get('/auth/me') as Map<String, dynamic>);
  check(
    'AppUser parses role + permissions',
    me.role == 'admin' && me.can('tasks.assign') && !me.can('system.configure'),
  );
  final users = (await admin.get('/users') as List).cast<Map<String, dynamic>>();
  final designerId = users.firstWhere((u) => u['username'] == 'designer1')['id'] as int;
  final orders = (await admin.get('/orders', query: {'search': 'DEMO-001'}) as List)
      .map((e) => OrderSummary.fromJson(e as Map<String, dynamic>))
      .toList();
  check('OrderSummary parses', orders.length == 1 && orders.first.components == 5 && orders.first.company.isNotEmpty);
  final comps = (await admin.get('/components', query: {'order_id': orders.first.id}) as List)
      .cast<Map<String, dynamic>>();
  final comp = ComponentItem.fromJson(await admin.get('/components/${comps.first['id']}') as Map<String, dynamic>);
  check('ComponentItem parses 7 workflow steps', comp.steps.length == 7 && comp.steps.first.process == 'Designing');
  final taskId = comp.steps.first.id;
  await admin.post('/tasks/$taskId/assign', {'assignee_id': designerId});
  final inv = (await admin.get('/inventory') as List)
      .map((e) => InventoryItemModel.fromJson(e as Map<String, dynamic>))
      .toList();
  check('InventoryItemModel parses', inv.isNotEmpty && inv.first.available <= inv.first.quantity);

  stdout.writeln('== worker: offline-first progress');
  final tokens = MemoryTokenStore();
  var expired = 0;
  final flaky = FlakyTransport(io);
  final worker = ApiClient(baseUrl: base, transport: flaky, tokens: tokens, onSessionExpired: () => expired++);
  final store = MemoryLocalStore();
  final sync = SyncEngine(api: worker, store: store);
  await worker.login('designer1', 'Demo@12345', device: 'verify-phone');

  Future<TaskItem> mine() async {
    final list = (await worker.get('/tasks/mine') as List)
        .map((e) => TaskItem.fromJson(e as Map<String, dynamic>))
        .toList();
    return list.firstWhere((t) => t.id == taskId);
  }

  var t = await mine();
  check(
    'TaskItem parses task card fields',
    t.stage == 'Designing' &&
        t.requiredQty == 20 &&
        t.completedQty == 0 &&
        t.pendingQty == 20 &&
        t.orderNumber == 'DEMO-001' &&
        t.company.isNotEmpty,
  );

  var r = await sync.submitProgress(taskId, const ProgressInput(completed: 5));
  check('online submit sent immediately', !r.queued && r.xpAwarded > 0);
  t = await mine();
  check(
    'server shows 5 done',
    t.completedQty == 5 && t.pendingQty == 15,
    'completed=${t.completedQty} pending=${t.pendingQty} required=${t.requiredQty}',
  );

  flaky.offline = true;
  r = await sync.submitProgress(taskId, const ProgressInput(completed: 3));
  check('offline submit is queued, not lost', r.queued && await sync.pendingCount() == 1);
  var f = await sync.flush();
  check('flush while offline keeps the queue', f.offline && await sync.pendingCount() == 1);
  flaky.offline = false;
  t = await mine();
  check('server unchanged while queued', t.completedQty == 5);
  f = await sync.flush();
  check('reconnect flush applies the op', f.applied == 1 && f.stillPending == 0);
  t = await mine();
  check('server now 8 done', t.completedQty == 8);
  f = await sync.flush();
  check('second flush is a no-op', f.applied == 0 && f.duplicates == 0 && f.rejected == 0);

  stdout.writeln('== lost response must not double count');
  flaky.dropNextResponse = true;
  r = await sync.submitProgress(taskId, const ProgressInput(completed: 2));
  check('phone queues op it could not confirm', r.queued && await sync.pendingCount() == 1);
  t = await mine();
  check('server DID apply it (10 done)', t.completedQty == 10);
  f = await sync.flush();
  check('replay recognised as duplicate', f.duplicates == 1 && f.applied == 0 && f.stillPending == 0);
  t = await mine();
  check('still exactly 10 (no double count)', t.completedQty == 10);

  stdout.writeln('== conflicts and refusals');
  flaky.offline = true;
  await sync.submitProgress(taskId, const ProgressInput(completed: 50));
  await sync.submitStart(taskId);
  flaky.offline = false;
  f = await sync.flush();
  final cs = await sync.conflicts();
  check(
    'overproduction rejected into conflicts',
    f.rejected == 1 && cs.length == 1 && cs.first.reason.contains('Overproduction'),
    cs.isEmpty ? '' : cs.first.reason,
  );
  check('independent op in same batch still applied', f.applied == 1);
  await sync.dismissConflict(cs.first.clientOpId);
  check('conflict can be dismissed', (await sync.conflicts()).isEmpty && await sync.pendingCount() == 0);
  try {
    await sync.submitProgress(taskId, const ProgressInput(completed: 99));
    check('online refusal throws ApiException', false, 'no exception');
  } on ApiException catch (e) {
    check(
      'online refusal throws ApiException(409) and is NOT queued',
      e.isConflict && await sync.pendingCount() == 0,
      e.message,
    );
  }

  stdout.writeln('== bulk update (online, atomic)');
  final c2 = ComponentItem.fromJson(await admin.get('/components/${comps[1]['id']}') as Map<String, dynamic>);
  final c3 = ComponentItem.fromJson(await admin.get('/components/${comps[2]['id']}') as Map<String, dynamic>);
  await admin.post('/tasks/${c2.steps.first.id}/assign', {'assignee_id': designerId});
  await admin.post('/tasks/${c3.steps.first.id}/assign', {'assignee_id': designerId});
  try {
    await worker.post('/tasks/bulk-progress', {
      'items': [
        {'step_id': c2.steps.first.id, 'completed': 5},
        {'step_id': c3.steps.first.id, 'completed': 999},
      ],
    });
    check('bulk with one bad row is refused', false, 'no exception');
  } on ApiException catch (e) {
    check(
      'bulk with one bad row is refused with per-row detail',
      e.status == 422 && e.message.contains('#2'),
      e.message,
    );
  }
  final after = (await worker.get('/tasks/mine') as List)
      .map((e) => TaskItem.fromJson(e as Map<String, dynamic>))
      .toList();
  check('atomic bulk saved nothing', after.firstWhere((x) => x.id == c2.steps.first.id).completedQty == 0);

  stdout.writeln('== bulk save whose response is lost');
  final k2 = sync.newOpId(), k3 = sync.newOpId();
  flaky.dropNextResponse = true;
  var lost = false;
  try {
    await worker.post('/tasks/bulk-progress', {
      'atomic': true,
      'items': [
        {'step_id': c2.steps.first.id, 'completed': 5, 'client_op_id': k2},
        {'step_id': c3.steps.first.id, 'completed': 3, 'client_op_id': k3},
      ],
    });
  } on NetworkException {
    lost = true;
    await sync.queueProgress(c2.steps.first.id, const ProgressInput(completed: 5), opId: k2);
    await sync.queueProgress(c3.steps.first.id, const ProgressInput(completed: 3), opId: k3);
  }
  check('bulk response lost -> both rows queued with the same keys', lost && await sync.pendingCount() == 2);
  var tasks2 = (await worker.get('/tasks/mine') as List)
      .map((e) => TaskItem.fromJson(e as Map<String, dynamic>))
      .toList();
  check(
    'server DID apply the bulk (5 and 3)',
    tasks2.firstWhere((x) => x.id == c2.steps.first.id).completedQty == 5 &&
        tasks2.firstWhere((x) => x.id == c3.steps.first.id).completedQty == 3,
  );
  final overlaid = overlayPending(tasks2, await store.pendingOps());
  check('optimistic overlay marks queued rows as pending sync', overlaid.where((x) => x.pendingSync).length == 2);
  f = await sync.flush();
  check(
    'replay of lost bulk = 2 duplicates, 0 applied',
    f.duplicates == 2 && f.applied == 0 && await sync.pendingCount() == 0,
  );
  tasks2 = (await worker.get('/tasks/mine') as List).map((e) => TaskItem.fromJson(e as Map<String, dynamic>)).toList();
  check(
    'no double counting after replay',
    tasks2.firstWhere((x) => x.id == c2.steps.first.id).completedQty == 5 &&
        tasks2.firstWhere((x) => x.id == c3.steps.first.id).completedQty == 3,
  );

  stdout.writeln('== tokens and sessions');
  final before = await tokens.readAccess();
  tokens.access = 'garbage.token.value';
  final who = await worker.get('/auth/me') as Map<String, dynamic>;
  final now = await tokens.readAccess();
  check(
    'expired/invalid access token is refreshed transparently',
    who['username'] == 'designer1' && now != 'garbage.token.value' && expired == 0,
    'now==before:${now == before} expired=$expired',
  );
  await worker.logout();
  try {
    await worker.get('/auth/me');
    check('after logout the API refuses', false, 'no exception');
  } on ApiException catch (e) {
    check('after logout the API refuses (401) and app is told session ended', e.isUnauthorized && expired == 1);
  }
  check('wrong password -> ApiException(401)', await () async {
    try {
      await ApiClient(baseUrl: base, transport: io, tokens: MemoryTokenStore()).login('designer1', 'nope-nope');
      return false;
    } on ApiException catch (e) {
      return e.status == 401;
    }
  }());
  final dead = ApiClient(baseUrl: 'http://127.0.0.1:1', transport: io, tokens: MemoryTokenStore());
  check('unreachable server -> NetworkException / health=false', !(await dead.checkHealth()));

  stdout.writeln('== staff features (admin session)');
  final designer = users.firstWhere((u) => u['username'] == 'designer1');
  final prof = await admin.get('/users/$designerId/profile') as Map<String, dynamic>;
  final xp0 = (prof['gamification'] as Map)['xp'] as int;
  check(
    'profile has identity, job title, stats, daily series, devices',
    (prof['user'] as Map)['job_title'] == 'Designer' &&
        (prof['daily'] as List).length == 14 &&
        (prof['stats'] as Map).containsKey('all') &&
        prof.containsKey('devices'),
  );
  check(
    'profile reflects the production recorded earlier',
    ((prof['stats'] as Map)['all'] as Map)['pieces'] as int >= 10,
    '${(prof['stats'] as Map)['all']}',
  );
  check('employee list shows job title', designer['job_title'] == 'Designer');
  await admin.post('/users/$designerId/award-xp', {'xp': 25, 'reason': 'verification bonus'});
  final prof2 = await admin.get('/users/$designerId/profile') as Map<String, dynamic>;
  check(
    'bonus XP is added and listed',
    (prof2['gamification'] as Map)['xp'] == xp0 + 25 && ((prof2['bonus_awards'] as List).first as Map)['xp'] == 25,
  );
  final wl = (await admin.get('/employees/workload') as List).cast<Map<String, dynamic>>();
  check(
    'workload lists employees with open tasks and XP',
    wl.isNotEmpty && wl.first.containsKey('open_tasks') && wl.first.containsKey('xp'),
  );
  final dry1 = await admin.post('/tasks/auto-assign', {'dry_run': true}) as Map<String, dynamic>;
  final dry2 = await admin.post('/tasks/auto-assign', {'dry_run': true}) as Map<String, dynamic>;
  check(
    'auto-assign dry run proposes work and changes nothing',
    (dry1['assigned'] as List).isNotEmpty && (dry1['assigned'] as List).length == (dry2['assigned'] as List).length,
  );
  final bytes = await admin.requestBytes('/import/export');
  check('orders export is an Excel file', bytes.length > 500 && bytes[0] == 0x50 && bytes[1] == 0x4B);
  try {
    await ApiClient(
      baseUrl: base,
      transport: io,
      tokens: adminTokens,
    ).post('/users/$designerId/award-xp', {'xp': 0, 'reason': 'x'});
    check('invalid bonus is refused', false, 'no exception');
  } on ApiException catch (e) {
    check('invalid bonus is refused (422)', e.status == 422);
  }

  stdout.writeln('\n$passed passed, $failed failed');
  exit(failed == 0 ? 0 : 1);
}

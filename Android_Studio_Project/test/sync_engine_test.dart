import 'dart:convert';

import 'package:factory_tantra/core/network/api_client.dart';
import 'package:factory_tantra/core/network/http_transport.dart';
import 'package:factory_tantra/core/network/token_store.dart';
import 'package:factory_tantra/core/sync/local_store.dart';
import 'package:factory_tantra/core/sync/sync_engine.dart';
import 'package:flutter_test/flutter_test.dart';

/// Scripted fake server so the offline logic is tested without a network.
class FakeTransport implements HttpTransport {
  bool offline = false;
  final List<String> seen = [];
  final Set<String> applied = {};
  @override
  Future<TransportResponse> send(
    String method,
    Uri url, {
    Map<String, String>? headers,
    List<int>? body,
    Duration timeout = const Duration(seconds: 15),
  }) async {
    if (offline) throw NetworkException('offline');
    seen.add('$method ${url.path}');
    if (url.path == '/sync/batch') {
      final ops = (jsonDecode(utf8.decode(body!))['ops'] as List).cast<Map<String, dynamic>>();
      final results = ops.map((o) {
        final id = o['client_op_id'] as String;
        if ((o['data'] as Map)['completed'] == 999) {
          return {'client_op_id': id, 'result': 'rejected', 'reason': 'Overproduction'};
        }
        if (!applied.add(id)) return {'client_op_id': id, 'result': 'duplicate'};
        return {'client_op_id': id, 'result': 'applied'};
      }).toList();
      return TransportResponse(200, utf8.encode(jsonEncode({'results': results})));
    }
    return TransportResponse(
      200,
      utf8.encode(
        jsonEncode({
          'task': {'id': 1},
          'xp_awarded': 3,
        }),
      ),
    );
  }
}

void main() {
  late FakeTransport net;
  late MemoryLocalStore store;
  late SyncEngine sync;
  var n = 0;

  setUp(() {
    net = FakeTransport();
    store = MemoryLocalStore();
    final api = ApiClient(baseUrl: 'http://x', transport: net, tokens: MemoryTokenStore()..access = 't');
    sync = SyncEngine(api: api, store: store, idGenerator: () => 'op-${n++}');
  });

  test('online submit is sent immediately and not queued', () async {
    final r = await sync.submitProgress(1, const ProgressInput(completed: 2));
    expect(r.queued, isFalse);
    expect(await sync.pendingCount(), 0);
  });

  test('offline submit is queued and replays once online', () async {
    net.offline = true;
    final r = await sync.submitProgress(1, const ProgressInput(completed: 2));
    expect(r.queued, isTrue);
    expect(await sync.pendingCount(), 1);
    expect((await sync.flush()).offline, isTrue);
    expect(await sync.pendingCount(), 1);
    net.offline = false;
    final f = await sync.flush();
    expect(f.applied, 1);
    expect(await sync.pendingCount(), 0);
  });

  test('replaying an op the server already applied is a duplicate, not a second application', () async {
    await sync.queueProgress(1, const ProgressInput(completed: 2), opId: 'same');
    net.applied.add('same'); // the server applied it but the phone never heard back
    final f = await sync.flush();
    expect(f.duplicates, 1);
    expect(f.applied, 0);
    expect(await sync.pendingCount(), 0);
  });

  test('rejected ops become conflicts and can be dismissed', () async {
    await sync.queueProgress(1, const ProgressInput(completed: 999));
    final f = await sync.flush();
    expect(f.rejected, 1);
    final c = await sync.conflicts();
    expect(c.single.reason, 'Overproduction');
    await sync.dismissConflict(c.single.clientOpId);
    expect(await sync.conflicts(), isEmpty);
  });

  test('ops are replayed oldest first', () async {
    await sync.queueProgress(1, const ProgressInput(completed: 1), opId: 'a');
    await sync.queueProgress(1, const ProgressInput(completed: 2), opId: 'b');
    expect((await store.pendingOps()).map((o) => o.clientOpId), ['a', 'b']);
  });
}

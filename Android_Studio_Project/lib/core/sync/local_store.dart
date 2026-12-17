import 'queued_op.dart';

/// Local persistence contract used by the sync engine. The app uses SQLite; tests use the in-memory version.
abstract class LocalStore {
  Future<void> addOp(QueuedOp op);
  Future<List<QueuedOp>> pendingOps(); // oldest first
  Future<List<QueuedOp>> rejectedOps();
  Future<void> removeOp(String clientOpId);
  Future<void> markRejected(String clientOpId, String reason);
  Future<void> putCache(String key, String json);
  Future<String?> getCache(String key);
}

class MemoryLocalStore implements LocalStore {
  final List<QueuedOp> _ops = [];
  final Map<String, String> _cache = {};

  @override
  Future<void> addOp(QueuedOp op) async => _ops.add(op);

  @override
  Future<List<QueuedOp>> pendingOps() async => _ops.where((o) => o.status == 'pending').toList();

  @override
  Future<List<QueuedOp>> rejectedOps() async => _ops.where((o) => o.status == 'rejected').toList();

  @override
  Future<void> removeOp(String id) async => _ops.removeWhere((o) => o.clientOpId == id);

  @override
  Future<void> markRejected(String id, String reason) async {
    final i = _ops.indexWhere((o) => o.clientOpId == id);
    if (i >= 0) _ops[i] = _ops[i].rejected(reason);
  }

  @override
  Future<void> putCache(String key, String json) async => _cache[key] = json;

  @override
  Future<String?> getCache(String key) async => _cache[key];
}

import 'dart:async';
import 'dart:math';

import '../network/api_client.dart';
import '../network/api_exception.dart';
import '../network/http_transport.dart';
import '../util/json_util.dart';
import 'local_store.dart';
import 'queued_op.dart';

/// Input of a progress update (mirrors POST /tasks/{id}/progress).
class ProgressInput {
  const ProgressInput({
    this.completed = 0,
    this.rejected = 0,
    this.rework = 0,
    this.rejectionMode = 'remake', // remake: rejected pieces must be made again; subtract: removed from the target
    this.note = '',
    this.machineId,
    this.overrideOverproduction = false,
  });
  final int completed;
  final int rejected;
  final int rework;
  final String rejectionMode;
  final String note;
  final int? machineId;
  final bool overrideOverproduction;

  Map<String, dynamic> toJson() => {
    'completed': completed,
    'rejected': rejected,
    'rework': rework,
    'rejection_mode': rejectionMode,
    'note': note,
    if (machineId != null) 'machine_id': machineId,
    'override_overproduction': overrideOverproduction,
  };
}

class SubmitResult {
  SubmitResult.sent(this.task, this.xpAwarded, {this.undoLogId, this.undoSeconds = 0}) : queued = false;
  SubmitResult.queued() : queued = true, task = null, xpAwarded = 0, undoLogId = null, undoSeconds = 0;
  final bool queued; // true => saved locally, will sync automatically
  final Map<String, dynamic>? task;
  final int xpAwarded;
  /// v4.3: id of the production entry just saved, so the person can UNDO it for [undoSeconds] (server enforces the window).
  final int? undoLogId;
  final int undoSeconds;
}

class FlushResult {
  const FlushResult({
    this.applied = 0,
    this.duplicates = 0,
    this.rejected = 0,
    this.stillPending = 0,
    this.offline = false,
  });
  final int applied;
  final int duplicates;
  final int rejected;
  final int stillPending;
  final bool offline;
}

/// Offline-first writes for production work.
///
/// Rules (the server stays the single source of truth):
///  * online  -> send immediately; the server validates and answers.
///  * server unreachable -> store the op locally with a unique client_op_id and tell the user it is queued.
///  * server REFUSES an op while online (validation/permission) -> surface the error; never queue it.
///  * flush() replays queued ops through POST /sync/batch. Per op the server says applied / duplicate / rejected.
///    - applied & duplicate => removed (a lost response can never double-count: same id => "duplicate")
///    - rejected => kept as a conflict for the user to review (never silently dropped, never retried forever)
///  * Inventory changes are NOT queued: stock totals are only ever changed by a live, server-validated call.
class SyncEngine {
  SyncEngine({required this.api, required this.store, this.chunkSize = 100, String Function()? idGenerator})
    : _newId = idGenerator ?? _defaultId;

  final ApiClient api;
  final LocalStore store;
  final int chunkSize;
  final String Function() _newId;
  bool _flushing = false;
  final _changes = StreamController<void>.broadcast();

  /// Fires whenever the queue changes (UI uses it to refresh the "N pending" badge).
  Stream<void> get changes => _changes.stream;

  static final _rng = Random.secure();
  static int _seq = 0;
  static String _defaultId() {
    final r = List<int>.generate(6, (_) => _rng.nextInt(256)).map((b) => b.toRadixString(16).padLeft(2, '0')).join();
    return '$r-${DateTime.now().microsecondsSinceEpoch.toRadixString(36)}-${_seq++}';
  }

  /// A fresh idempotency key. Callers that send their own batch (bulk update) generate keys up front so that,
  /// if the response is lost, the SAME keys can be queued and replayed safely.
  String newOpId() => _newId();

  /// Queue a progress update directly (used when a multi-item call fails with NetworkException).
  Future<void> queueProgress(int taskId, ProgressInput input, {String? opId}) => _enqueue(
    QueuedOp(
      clientOpId: opId ?? _newId(),
      type: 'progress',
      taskId: taskId,
      data: input.toJson(),
      createdAt: DateTime.now(),
    ),
  );

  Future<int> pendingCount() async => (await store.pendingOps()).length;
  Future<List<QueuedOp>> conflicts() => store.rejectedOps();

  Future<void> dismissConflict(String clientOpId) async {
    await store.removeOp(clientOpId);
    _changes.add(null);
  }

  // ------------------------------------------------------------------ submit
  Future<SubmitResult> submitProgress(int taskId, ProgressInput input) async {
    final opId = _newId();
    final body = {...input.toJson(), 'client_op_id': opId};
    try {
      final j = await api.post('/tasks/$taskId/progress', body) as Map<String, dynamic>;
      final u = j['undo'] is Map ? Map<String, dynamic>.from(j['undo'] as Map) : const <String, dynamic>{};
      return SubmitResult.sent(Map<String, dynamic>.from(j['task'] as Map), asInt(j['xp_awarded']),
          undoLogId: u['log_id'] == null ? null : asInt(u['log_id']), undoSeconds: u['window_seconds'] == null ? 0 : asInt(u['window_seconds']));
    } on NetworkException {
      await _enqueue(
        QueuedOp(clientOpId: opId, type: 'progress', taskId: taskId, data: input.toJson(), createdAt: DateTime.now()),
      );
      return SubmitResult.queued();
    }
  }

  Future<SubmitResult> submitStart(int taskId) async {
    try {
      final j = await api.post('/tasks/$taskId/start') as Map<String, dynamic>;
      return SubmitResult.sent(j, 0);
    } on NetworkException {
      await _enqueue(
        QueuedOp(clientOpId: _newId(), type: 'start', taskId: taskId, data: const {}, createdAt: DateTime.now()),
      );
      return SubmitResult.queued();
    }
  }

  Future<SubmitResult> submitIssue(int taskId, String kind, String description) async {
    try {
      await api.post('/tasks/$taskId/report-issue', {'kind': kind, 'description': description});
      return SubmitResult.sent(null, 0);
    } on NetworkException {
      await _enqueue(
        QueuedOp(
          clientOpId: _newId(),
          type: 'issue',
          taskId: taskId,
          data: {'kind': kind, 'description': description},
          createdAt: DateTime.now(),
        ),
      );
      return SubmitResult.queued();
    }
  }

  Future<void> _enqueue(QueuedOp op) async {
    await store.addOp(op);
    _changes.add(null);
  }

  // ------------------------------------------------------------------ flush
  Future<FlushResult> flush() async {
    if (_flushing) return FlushResult(stillPending: await pendingCount());
    _flushing = true;
    var applied = 0, dups = 0, rejected = 0;
    try {
      final all = await store.pendingOps();
      for (var i = 0; i < all.length; i += chunkSize) {
        final chunk = all.sublist(i, min(i + chunkSize, all.length));
        dynamic resp;
        try {
          resp = await api.post('/sync/batch', {'ops': chunk.map((o) => o.toServerJson()).toList()});
        } on NetworkException {
          return FlushResult(
            applied: applied,
            duplicates: dups,
            rejected: rejected,
            stillPending: await pendingCount(),
            offline: true,
          );
        } on ApiException catch (e) {
          if (e.status == 422) {
            // The batch itself was malformed; park these ops as conflicts instead of retrying forever.
            for (final o in chunk) {
              await store.markRejected(o.clientOpId, e.message);
              rejected++;
            }
            continue;
          }
          // 401 (session ended), 5xx...: keep everything queued and try again later.
          return FlushResult(
            applied: applied,
            duplicates: dups,
            rejected: rejected,
            stillPending: await pendingCount(),
          );
        }
        for (final r in asMapList((resp as Map)['results'])) {
          final id = asStr(r['client_op_id']);
          switch (asStr(r['result'])) {
            case 'applied':
              await store.removeOp(id);
              applied++;
              break;
            case 'duplicate':
              await store.removeOp(id);
              dups++;
              break;
            default:
              await store.markRejected(id, asStr(r['reason'], 'Rejected by server'));
              rejected++;
          }
        }
      }
      return FlushResult(applied: applied, duplicates: dups, rejected: rejected, stillPending: await pendingCount());
    } finally {
      _flushing = false;
      _changes.add(null);
    }
  }

  void dispose() => _changes.close();
}

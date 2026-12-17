import 'dart:convert';

import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

import '../core/sync/local_store.dart';
import '../core/sync/queued_op.dart';

/// SQLite implementation of the offline queue + small JSON cache (so the task list still opens without network).
class SqliteLocalStore implements LocalStore {
  SqliteLocalStore._(this._db);
  final Database _db;

  static Future<SqliteLocalStore> open() async {
    final path = p.join(await getDatabasesPath(), 'tantra_local.db');
    final db = await openDatabase(
      path,
      version: 1,
      onCreate: (db, v) async {
        await db.execute('''
          CREATE TABLE queued_ops(
            client_op_id TEXT PRIMARY KEY,
            type TEXT NOT NULL,
            task_id INTEGER NOT NULL,
            data TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            reason TEXT NOT NULL DEFAULT ''
          )''');
        await db.execute('CREATE TABLE cache(k TEXT PRIMARY KEY, v TEXT NOT NULL)');
      },
    );
    return SqliteLocalStore._(db);
  }

  QueuedOp _row(Map<String, Object?> r) => QueuedOp(
    clientOpId: r['client_op_id'] as String,
    type: r['type'] as String,
    taskId: r['task_id'] as int,
    data: Map<String, dynamic>.from(jsonDecode(r['data'] as String) as Map),
    createdAt: DateTime.parse(r['created_at'] as String),
    status: r['status'] as String,
    reason: r['reason'] as String,
  );

  @override
  Future<void> addOp(QueuedOp op) => _db.insert('queued_ops', {
    'client_op_id': op.clientOpId,
    'type': op.type,
    'task_id': op.taskId,
    'data': op.encodeData(),
    'created_at': op.createdAt.toIso8601String(),
    'status': op.status,
    'reason': op.reason,
  }, conflictAlgorithm: ConflictAlgorithm.ignore);

  @override
  Future<List<QueuedOp>> pendingOps() async =>
      (await _db.query('queued_ops', where: "status = 'pending'", orderBy: 'created_at ASC')).map(_row).toList();

  @override
  Future<List<QueuedOp>> rejectedOps() async =>
      (await _db.query('queued_ops', where: "status = 'rejected'", orderBy: 'created_at ASC')).map(_row).toList();

  @override
  Future<void> removeOp(String id) => _db.delete('queued_ops', where: 'client_op_id = ?', whereArgs: [id]);

  @override
  Future<void> markRejected(String id, String reason) =>
      _db.update('queued_ops', {'status': 'rejected', 'reason': reason}, where: 'client_op_id = ?', whereArgs: [id]);

  @override
  Future<void> putCache(String key, String json) =>
      _db.insert('cache', {'k': key, 'v': json}, conflictAlgorithm: ConflictAlgorithm.replace);

  @override
  Future<String?> getCache(String key) async {
    final r = await _db.query('cache', where: 'k = ?', whereArgs: [key], limit: 1);
    return r.isEmpty ? null : r.first['v'] as String;
  }
}

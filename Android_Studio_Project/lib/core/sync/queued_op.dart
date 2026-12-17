import 'dart:convert';

/// One change made while offline (or while the server was unreachable), waiting to be replayed.
class QueuedOp {
  QueuedOp({
    required this.clientOpId,
    required this.type, // progress | start | issue  (inventory is intentionally never queued)
    required this.taskId,
    required this.data,
    required this.createdAt,
    this.status = 'pending', // pending | rejected
    this.reason = '',
  });

  final String clientOpId; // idempotency key: the server applies each id at most once
  final String type;
  final int taskId;
  final Map<String, dynamic> data;
  final DateTime createdAt;
  final String status;
  final String reason;

  QueuedOp rejected(String why) => QueuedOp(
    clientOpId: clientOpId,
    type: type,
    taskId: taskId,
    data: data,
    createdAt: createdAt,
    status: 'rejected',
    reason: why,
  );

  Map<String, dynamic> toServerJson() => {'client_op_id': clientOpId, 'type': type, 'task_id': taskId, 'data': data};

  String encodeData() => jsonEncode(data);
}

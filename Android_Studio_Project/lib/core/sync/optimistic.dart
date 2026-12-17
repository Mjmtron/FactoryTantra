import '../models/models.dart';
import '../util/json_util.dart';
import 'queued_op.dart';

/// Shows queued-but-not-yet-synced work on task cards immediately ("pending sync" badge), so a worker who is
/// offline sees their own entries. The server remains authoritative: once the queue flushes, the next fetch
/// replaces these numbers with the real ones.
List<TaskItem> overlayPending(List<TaskItem> tasks, List<QueuedOp> ops) {
  if (ops.isEmpty) return tasks;
  return tasks.map((t) {
    final mine = ops.where((o) => o.taskId == t.id && o.status == 'pending').toList();
    if (mine.isEmpty) return t;
    var completed = t.completedQty;
    var status = t.status;
    for (final o in mine) {
      if (o.type == 'progress') {
        completed += asInt(o.data['completed']);
        if (status == 'not_started' || status == 'assigned') status = 'in_progress';
      } else if (o.type == 'start' && (status == 'not_started' || status == 'assigned')) {
        status = 'in_progress';
      }
    }
    final pending = (t.effectiveRequired - completed).clamp(0, t.effectiveRequired);
    if (completed >= t.effectiveRequired && status != 'completed') status = 'partially_completed';
    return t.copyWith(completedQty: completed, pendingQty: pending, status: status, pendingSync: true);
  }).toList();
}

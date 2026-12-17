import 'package:factory_tantra/core/models/models.dart';
import 'package:factory_tantra/core/sync/optimistic.dart';
import 'package:factory_tantra/core/sync/queued_op.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final taskJson = {
    'task_id': 7,
    'company': 'Acme',
    'order_number': '1001',
    'component': 'Bracket',
    'drawing_number': 'D1',
    'stage': 'Laser Cutting',
    'required_qty': 20,
    'effective_required': 20,
    'completed_qty': 5,
    'pending_qty': 15,
    'rejected_qty': 0,
    'status': 'partially_completed',
    'priority': 1,
    'delivery_deadline': '2030-01-01',
    'can_start': true,
  };

  test('TaskItem parses a server task card', () {
    final t = TaskItem.fromJson(taskJson);
    expect(t.id, 7);
    expect(t.stage, 'Laser Cutting');
    expect(t.progress, 0.25);
  });

  test('numbers may arrive as strings', () {
    final t = TaskItem.fromJson({...taskJson, 'completed_qty': '5', 'pending_qty': '15'});
    expect(t.completedQty, 5);
  });

  test('optimistic overlay shows queued work immediately', () {
    final t = TaskItem.fromJson(taskJson);
    final op = QueuedOp(
      clientOpId: 'a',
      type: 'progress',
      taskId: 7,
      data: {'completed': 3},
      createdAt: DateTime.now(),
    );
    final out = overlayPending([t], [op]).single;
    expect(out.completedQty, 8);
    expect(out.pendingQty, 12);
    expect(out.pendingSync, isTrue);
  });

  test('TaskItem and AppUser carry the new job title / stage fields', () {
    final t = TaskItem.fromJson({...taskJson, 'process_id': 4});
    expect(t.processId, 4);
    final u = AppUser.fromJson({
      'id': 1,
      'username': 'a',
      'full_name': 'A',
      'role': 'employee',
      'job_title': 'Designer',
      'permissions': [],
    });
    expect(u.jobTitle, 'Designer');
  });

  test('AppUser permissions', () {
    final u = AppUser.fromJson({
      'id': 1,
      'username': 'a',
      'full_name': 'A',
      'role': 'employee',
      'permissions': ['orders.read'],
    });
    expect(u.can('orders.read'), isTrue);
    expect(u.can('inventory.write'), isFalse);
  });
}

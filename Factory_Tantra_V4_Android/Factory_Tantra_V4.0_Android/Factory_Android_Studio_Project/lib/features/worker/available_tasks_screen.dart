import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v21/v21_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

String workloadText(num minutes) {
  final m = minutes.round();
  if (m < 60) return '$m min';
  final h = m ~/ 60, r = m % 60;
  return r == 0 ? '$h h' : '$h h $r min';
}

/// AVAILABLE TASKS: unassigned tasks this employee is eligible for, most urgent first. Claiming is decided by the server
/// (two people can never get the same task); a task that was taken a moment ago shows a clear message.
class AvailableTasksScreen extends StatelessWidget {
  const AvailableTasksScreen({super.key});

  Future<void> _claim(BuildContext context, Map<String, dynamic> t, Future<void> Function() refresh) async {
    final app = context.read<AppState>();
    final ok = await confirmDialog(
      context,
      'Claim this task?',
      '${t['stage']} - ${t['component']}\nOrder ${t['order_number']}  |  ${asInt(t['pending_qty'])} pieces  |  about ${workloadText(asDouble(t['estimated_minutes']))}',
      ok: 'Claim',
    );
    if (!ok || !context.mounted) return;
    final done = await runGuarded(context, () async {
      await app.api.claimTask(asInt(t['task_id']));
    }, success: 'Task assigned to you');
    if (done) app.tick++;
    await refresh(); // also refreshes the list when someone else got there first
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<List<Map<String, dynamic>>>(
      load: () => app.api.availableTasks(),
      builder: (context, tasks, refresh) {
        if (tasks.isEmpty) {
          return RefreshIndicator(
            onRefresh: refresh,
            child: ListView(children: const [SizedBox(height: 120), EmptyState('No tasks are waiting for you right now.', icon: Icons.task_alt)]),
          );
        }
        return RefreshIndicator(
          onRefresh: refresh,
          child: ListView.builder(
            padding: const EdgeInsets.all(14),
            itemCount: tasks.length,
            itemBuilder: (context, i) {
              final t = tasks[i];
              final ready = asBool(t['ready']);
              final due = asDate(t['delivery_deadline']);
              return Card(
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(children: [
                        Expanded(
                          child: Text('${t['stage']} - ${t['component']}', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
                        ),
                        PriorityChip(asInt(t['priority'], 2)),
                      ]),
                      const SizedBox(height: 4),
                      Text('Order ${t['order_number']}  |  ${t['company']}', style: const TextStyle(color: Palette.muted)),
                      const SizedBox(height: 8),
                      Wrap(spacing: 14, runSpacing: 4, children: [
                        Text('${asInt(t['pending_qty'])} pieces'),
                        Text('~${workloadText(asDouble(t['estimated_minutes']))}'),
                        Text(due == null ? 'No deadline' : 'Due ${due.day}/${due.month}/${due.year}',
                            style: TextStyle(color: due != null && due.isBefore(DateTime.now()) ? Palette.red : null)),
                      ]),
                      if (!ready)
                        Padding(
                          padding: const EdgeInsets.only(top: 8),
                          child: Text('Not ready yet: ${asStr(t['waiting_for'], 'waiting for the previous stage')}',
                              style: const TextStyle(color: Palette.orange)),
                        ),
                      const SizedBox(height: 10),
                      SizedBox(
                        width: double.infinity,
                        child: FilledButton.icon(
                          onPressed: ready ? () => _claim(context, t, refresh) : null,
                          icon: const Icon(Icons.add_task),
                          label: const Text('CLAIM TASK'),
                        ),
                      ),
                    ],
                  ),
                ),
              );
            },
          ),
        );
      },
    );
  }
}

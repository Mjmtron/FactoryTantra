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

/// AVAILABLE TASKS: the department's open work this employee is eligible for, most urgent first. Since V4.1 work is SHARED:
/// a task someone already started stays here ("N working") and tapping JOIN adds you to it; nobody is ever locked out.
class AvailableTasksScreen extends StatelessWidget {
  const AvailableTasksScreen({super.key});

  Future<void> _claim(BuildContext context, Map<String, dynamic> t, Future<void> Function() refresh) async {
    final app = context.read<AppState>();
    final shared = asBool(t['shared']);
    final ok = await confirmDialog(
      context,
      shared ? 'Join this task?' : 'Take this task?',
      '${t['stage']} - ${t['component']}\nOrder ${t['order_number']}  |  ${asInt(t['pending_qty'])} pieces  |  about ${workloadText(asDouble(t['estimated_minutes']))}'
      '${shared ? '\n${asInt(t['participants'])} colleague(s) already working on it. You will share the work and the XP for what each person does.' : '\nOthers in your department can still join and continue it.'}',
      ok: shared ? 'Join' : 'Take',
    );
    if (!ok || !context.mounted) return;
    final done = await runGuarded(context, () async {
      await app.api.claimTask(asInt(t['task_id']));
    }, success: shared ? 'You joined this task' : 'Task is yours - colleagues can still join');
    if (done) app.tick++;
    await refresh();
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
                        if (asBool(t['shared']))
                          Padding(
                            padding: const EdgeInsets.only(right: 6),
                            child: Chip(label: Text('${asInt(t['participants'])} working'), visualDensity: VisualDensity.compact),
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
                          label: Text(asBool(t['shared']) ? 'JOIN TASK' : 'TAKE TASK'),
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

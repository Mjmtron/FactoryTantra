import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/models/models.dart';
import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Supervisors/admins: see every task, filter, and assign people + machines.
class TaskBoardScreen extends StatefulWidget {
  const TaskBoardScreen({super.key});
  @override
  State<TaskBoardScreen> createState() => _TaskBoardScreenState();
}

class _TaskBoardScreenState extends State<TaskBoardScreen> {
  String _filter = 'unassigned'; // unassigned | blocked | active | all

  Future<List<TaskItem>> _load(AppState app) async {
    final q = <String, dynamic>{'limit': 400};
    if (_filter == 'unassigned') q['unassigned'] = true;
    if (_filter == 'blocked') q['status'] = 'blocked';
    final list = mapList(await app.api.get('/tasks', query: q), TaskItem.fromJson);
    if (_filter == 'active') return list.where((t) => !t.isDone && t.assignedUserId != null).toList();
    return list;
  }

  Future<void> _assign(TaskItem t) async {
    final app = context.read<AppState>();
    try {
      final users = asMapList(await app.api.get('/users', query: {'active': true}));
      final machines = app.can('machines.read') ? asMapList(await app.api.get('/machines')) : <Map<String, dynamic>>[];
      if (!mounted) return;
      int? uid = t.assignedUserId;
      int? mid;
      final ok = await showDialog<bool>(
        context: context,
        builder: (c) => StatefulBuilder(
          builder: (c, set) => AlertDialog(
            title: Text('Assign ${t.stage}'),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text('${t.component} (${t.orderNumber})', style: const TextStyle(color: Palette.muted)),
                const SizedBox(height: 12),
                DropdownButtonFormField<int>(
                  initialValue: uid,
                  decoration: const InputDecoration(labelText: 'Employee'),
                  items: [
                    for (final u in users)
                      DropdownMenuItem(
                        value: asInt(u['id']),
                        child: Text('${asStr(u['full_name'])} (${asStr(u['role'])})'),
                      ),
                  ],
                  onChanged: (v) => set(() => uid = v),
                ),
                if (machines.isNotEmpty) ...[
                  const SizedBox(height: 10),
                  DropdownButtonFormField<int>(
                    initialValue: mid,
                    decoration: const InputDecoration(labelText: 'Machine (optional)'),
                    items: [
                      for (final m in machines) DropdownMenuItem(value: asInt(m['id']), child: Text(asStr(m['name']))),
                    ],
                    onChanged: (v) => set(() => mid = v),
                  ),
                ],
              ],
            ),
            actions: [
              TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
              FilledButton(onPressed: uid == null ? null : () => Navigator.pop(c, true), child: const Text('Assign')),
            ],
          ),
        ),
      );
      if (ok == true && mounted) {
        await runGuarded(context, () async {
          await app.api.post('/tasks/${t.id}/assign', {'assignee_id': uid, 'machine_id': mid});
          app.tick++;
        }, success: 'Assigned');
      }
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                for (final f in const ['unassigned', 'active', 'blocked', 'all'])
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(statusLabel(f)),
                      selected: _filter == f,
                      onSelected: (_) => setState(() => _filter = f),
                    ),
                  ),
              ],
            ),
          ),
        ),
        Expanded(
          child: AsyncView<List<TaskItem>>(
            key: ValueKey(_filter),
            load: () => _load(app),
            builder: (context, tasks, refresh) {
              if (tasks.isEmpty) return const EmptyState('No tasks match this filter.');
              return ListView.separated(
                padding: const EdgeInsets.all(12),
                itemCount: tasks.length,
                separatorBuilder: (_, __) => const SizedBox(height: 8),
                itemBuilder: (context, i) {
                  final t = tasks[i];
                  return Card(
                    child: ListTile(
                      onTap: () => _assign(t),
                      title: Text('${t.stage} - ${t.component}', maxLines: 1, overflow: TextOverflow.ellipsis),
                      subtitle: Text('${t.company} | ${t.orderNumber} | ${t.completedQty}/${t.effectiveRequired}'),
                      trailing: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          StatusChip(t.status),
                          const SizedBox(height: 4),
                          Icon(
                            t.assignedUserId == null ? Icons.person_add_alt : Icons.person,
                            size: 18,
                            color: t.assignedUserId == null ? Palette.amber : Palette.muted,
                          ),
                        ],
                      ),
                    ),
                  );
                },
              );
            },
          ),
        ),
      ],
    );
  }
}

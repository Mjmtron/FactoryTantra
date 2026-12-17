import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/models/models.dart';
import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Supervisors/admins: see every task, assign people + machines by hand, or let the server assign automatically
/// (least busy eligible employee first; lowest XP breaks ties so newer/weaker employees keep earning XP).
class TaskBoardScreen extends StatefulWidget {
  const TaskBoardScreen({super.key});
  @override
  State<TaskBoardScreen> createState() => _TaskBoardScreenState();
}

class _TaskBoardScreenState extends State<TaskBoardScreen> {
  String _filter = 'unassigned'; // unassigned | blocked | active | all
  bool? _autoOn;

  @override
  void initState() {
    super.initState();
    _loadSetting();
  }

  Future<void> _loadSetting() async {
    final app = context.read<AppState>();
    try {
      final j = await app.api.get('/settings/auto-assign') as Map<String, dynamic>;
      if (mounted) setState(() => _autoOn = asBool(j['enabled']));
    } catch (_) {}
  }

  Future<List<TaskItem>> _load(AppState app) async {
    final q = <String, dynamic>{'limit': 400};
    if (_filter == 'unassigned') q['unassigned'] = true;
    if (_filter == 'blocked') q['status'] = 'blocked';
    final list = mapList(await app.api.get('/tasks', query: q), TaskItem.fromJson);
    if (_filter == 'active') return list.where((t) => !t.isDone && t.assignedUserId != null).toList();
    return list;
  }

  /// Shows what automatic assignment WOULD do, then applies it on confirmation.
  Future<void> _autoAssign() async {
    final app = context.read<AppState>();
    try {
      final plan = await app.api.post('/tasks/auto-assign', {'dry_run': true}) as Map<String, dynamic>;
      final assigned = asMapList(plan['assigned']);
      final skipped = asMapList(plan['unassignable']);
      if (!mounted) return;
      if (assigned.isEmpty && skipped.isEmpty) {
        toast(context, 'Nothing to assign - every task already has an owner');
        return;
      }
      final go = await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
          title: Text('Auto-assign ${assigned.length} task(s)?'),
          content: SizedBox(
            width: double.maxFinite,
            child: ListView(shrinkWrap: true, children: [
              const Text('Least busy first; if equally free, the lower XP gets the job.', style: TextStyle(color: Palette.muted, fontSize: 12)),
              const SizedBox(height: 8),
              for (final a in assigned.take(60))
                ListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: Text('${asStr(a['stage'])} - ${asStr(a['component'])}', maxLines: 1, overflow: TextOverflow.ellipsis),
                  subtitle: Text('${asStr(a['assignee'])}  (${asInt(a['open_tasks_before'])} open, ${asInt(a['xp'])} XP)'),
                ),
              if (assigned.length > 60) Text('... and ${assigned.length - 60} more'),
              if (skipped.isNotEmpty) ...[
                const Divider(),
                Text('${skipped.length} cannot be assigned:', style: const TextStyle(color: Palette.orange, fontWeight: FontWeight.w800)),
                for (final s in skipped.take(5)) Text('${asStr(s['stage'])}: ${asStr(s['reason'])}', style: const TextStyle(fontSize: 12)),
              ],
            ]),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(onPressed: assigned.isEmpty ? null : () => Navigator.pop(c, true), child: const Text('ASSIGN')),
          ],
        ),
      );
      if (go == true && mounted) {
        await runGuarded(context, () async {
          await app.api.post('/tasks/auto-assign', {'dry_run': false});
          app.tick++;
        }, success: 'Assigned ${assigned.length} task(s)');
      }
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    }
  }

  Future<void> _toggleAuto(bool v) async {
    final app = context.read<AppState>();
    final ok = await runGuarded(context, () async {
      await app.api.put('/settings/auto-assign', {'enabled': v});
    }, success: v ? 'New tasks will be assigned automatically' : 'Automatic assignment is off');
    if (ok && mounted) setState(() => _autoOn = v);
  }

  Future<void> _assign(TaskItem t) async {
    final app = context.read<AppState>();
    try {
      // eligible employees for THIS stage, in the order automatic assignment would pick them
      final load = asMapList(await app.api.get('/employees/workload', query: {if (t.processId > 0) 'process_id': t.processId}));
      final users = asMapList(await app.api.get('/users', query: {'active': true}));
      final machines = app.can('machines.read') ? asMapList(await app.api.get('/machines')) : <Map<String, dynamic>>[];
      if (!mounted) return;
      final loadById = {for (final w in load) asInt(w['user_id']): w};
      final ordered = [
        ...load.map((w) => asInt(w['user_id'])),
        ...users.map((u) => asInt(u['id'])).where((id) => !loadById.containsKey(id)),
      ];
      final nameOf = {for (final u in users) asInt(u['id']): asStr(u['full_name'])};
      int? uid = t.assignedUserId;
      int? mid;
      final ok = await showDialog<bool>(
        context: context,
        builder: (c) => StatefulBuilder(
          builder: (c, set) => AlertDialog(
            title: Text('Assign ${t.stage}'),
            content: SingleChildScrollView(
              child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text('${t.component} (${t.orderNumber})', style: const TextStyle(color: Palette.muted)),
                const SizedBox(height: 12),
                DropdownButtonFormField<int>(
                  initialValue: ordered.contains(uid) ? uid : null,
                  isExpanded: true,
                  decoration: const InputDecoration(labelText: 'Employee (suggested first)'),
                  items: [
                    for (final id in ordered)
                      DropdownMenuItem(
                        value: id,
                        child: Text(
                          loadById.containsKey(id)
                              ? '${nameOf[id] ?? asStr(loadById[id]!['name'])} - ${asInt(loadById[id]!['open_tasks'])} open, ${asInt(loadById[id]!['xp'])} XP'
                              : '${nameOf[id] ?? 'User $id'} (not linked to this stage)',
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                  ],
                  onChanged: (v) => set(() => uid = v),
                ),
                if (machines.isNotEmpty) ...[
                  const SizedBox(height: 10),
                  DropdownButtonFormField<int>(
                    initialValue: mid,
                    decoration: const InputDecoration(labelText: 'Machine (optional)'),
                    items: [for (final m in machines) DropdownMenuItem(value: asInt(m['id']), child: Text(asStr(m['name'])))],
                    onChanged: (v) => set(() => mid = v),
                  ),
                ],
              ]),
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
    return Column(children: [
      if (app.can('tasks.auto_assign'))
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
          child: Card(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(14, 6, 8, 6),
              child: Row(children: [
                const Icon(Icons.auto_awesome, color: Palette.amber),
                const SizedBox(width: 10),
                const Expanded(child: Text('Assign new tasks automatically', style: TextStyle(fontWeight: FontWeight.w700))),
                Switch(value: _autoOn ?? false, onChanged: _autoOn == null ? null : _toggleAuto),
                FilledButton.tonal(onPressed: _autoAssign, child: const Text('AUTO-ASSIGN NOW')),
              ]),
            ),
          ),
        ),
      Padding(
        padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
        child: SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(children: [
            for (final f in const ['unassigned', 'active', 'blocked', 'all'])
              Padding(
                padding: const EdgeInsets.only(right: 8),
                child: ChoiceChip(label: Text(statusLabel(f)), selected: _filter == f, onSelected: (_) => setState(() => _filter = f)),
              ),
          ]),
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
                    trailing: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.end, children: [
                      StatusChip(t.status),
                      const SizedBox(height: 4),
                      Icon(t.assignedUserId == null ? Icons.person_add_alt : Icons.person, size: 18, color: t.assignedUserId == null ? Palette.amber : Palette.muted),
                    ]),
                  ),
                );
              },
            );
          },
        ),
      ),
    ]);
  }
}

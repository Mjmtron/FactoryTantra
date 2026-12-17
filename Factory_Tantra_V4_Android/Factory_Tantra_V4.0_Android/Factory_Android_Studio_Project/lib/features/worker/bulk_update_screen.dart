import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/models/models.dart';
import '../../core/network/api_exception.dart';
import '../../core/network/http_transport.dart';
import '../../core/sync/sync_engine.dart';
import '../../core/util/progress_math.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Update 50-100 tasks from ONE screen: editable quantity per row, quick +1/+5/+10, validation, summary, save all.
/// Online: one atomic server call. Offline (or connection lost mid-save): every row is queued with its own
/// idempotency key and synced later.
class BulkUpdateScreen extends StatefulWidget {
  const BulkUpdateScreen({super.key});
  @override
  State<BulkUpdateScreen> createState() => _BulkUpdateScreenState();
}

class _BulkUpdateScreenState extends State<BulkUpdateScreen> {
  final Map<int, TextEditingController> _c = {};
  bool _saving = false;

  TextEditingController _ctl(int id) => _c.putIfAbsent(id, () => TextEditingController());

  int _val(int id) => int.tryParse(_ctl(id).text.trim()) ?? 0;

  @override
  void dispose() {
    for (final c in _c.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _save(List<TaskItem> tasks) async {
    final rows = <TaskItem>[];
    String? firstError;
    for (final t in tasks) {
      final v = _val(t.id);
      if (v == 0) continue;
      final err = ProgressMath.validate(pending: t.pendingQty, delta: v, rejected: 0);
      if (err != null) {
        firstError ??= '${t.component} (${t.stage}): $err';
      }
      rows.add(t);
    }
    if (firstError != null) {
      toast(context, firstError, error: true);
      return;
    }
    if (rows.isEmpty) {
      toast(context, 'Enter at least one quantity', error: true);
      return;
    }
    final pieces = rows.fold<int>(0, (a, t) => a + _val(t.id));
    final ok = await confirmDialog(
      context,
      'Save ${rows.length} update${rows.length == 1 ? '' : 's'}?',
      '$pieces pieces in total will be recorded.',
      ok: 'SAVE ALL',
    );
    if (!ok || !mounted) return;

    final app = context.read<AppState>();
    final ids = {for (final t in rows) t.id: app.sync.newOpId()};
    setState(() => _saving = true);
    try {
      await app.api.post('/tasks/bulk-progress', {
        'atomic': true,
        'items': [
          for (final t in rows) {'step_id': t.id, 'completed': _val(t.id), 'client_op_id': ids[t.id]},
        ],
      });
      for (final t in rows) {
        _ctl(t.id).clear();
      }
      app.tick++;
      app.reloadProfile();
      if (mounted) toast(context, 'Saved ${rows.length} updates');
    } on NetworkException {
      // Connection lost: queue every row with the SAME keys. If the server actually applied the batch, the replay
      // is recognised as duplicate - nothing is counted twice.
      app.markOffline();
      for (final t in rows) {
        await app.sync.queueProgress(t.id, ProgressInput(completed: _val(t.id)), opId: ids[t.id]);
        _ctl(t.id).clear();
      }
      app.tick++;
      if (mounted) toast(context, 'Offline - ${rows.length} updates saved on this phone and will sync automatically');
    } on ApiException catch (e) {
      if (mounted) {
        await showDialog<void>(
          context: context,
          builder: (c) => AlertDialog(
            title: const Text('Nothing was saved'),
            content: SingleChildScrollView(child: Text(e.message)),
            actions: [TextButton(onPressed: () => Navigator.pop(c), child: const Text('OK'))],
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<List<TaskItem>>(
      load: app.loadMyTasks,
      builder: (context, all, refresh) {
        final tasks = all.where((t) => t.canStart && !t.isDone && t.pendingQty > 0).toList();
        if (tasks.isEmpty) return const EmptyState('Nothing to update right now.', icon: Icons.done_all);
        return Column(
          children: [
            Expanded(
              child: ListView.separated(
                padding: const EdgeInsets.all(12),
                itemCount: tasks.length,
                separatorBuilder: (_, __) => const SizedBox(height: 8),
                itemBuilder: (context, i) {
                  final t = tasks[i];
                  final c = _ctl(t.id);
                  final v = _val(t.id);
                  final bad = v > t.pendingQty;
                  return Card(
                    child: Padding(
                      padding: const EdgeInsets.all(10),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  t.component,
                                  style: const TextStyle(fontWeight: FontWeight.w800),
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ),
                              Text(
                                t.stage,
                                style: const TextStyle(color: Palette.amber, fontSize: 12, fontWeight: FontWeight.w800),
                              ),
                            ],
                          ),
                          Text(
                            '${t.orderNumber} | done ${t.completedQty}/${t.effectiveRequired} | pending ${t.pendingQty}',
                            style: const TextStyle(color: Palette.muted, fontSize: 12),
                          ),
                          const SizedBox(height: 6),
                          Row(
                            children: [
                              SizedBox(
                                width: 84,
                                child: TextField(
                                  controller: c,
                                  keyboardType: TextInputType.number,
                                  textAlign: TextAlign.center,
                                  onChanged: (_) => setState(() {}),
                                  decoration: InputDecoration(
                                    isDense: true,
                                    hintText: '0',
                                    errorText: bad ? 'max ${t.pendingQty}' : null,
                                  ),
                                ),
                              ),
                              const SizedBox(width: 6),
                              for (final b in const [1, 5, 10])
                                Padding(
                                  padding: const EdgeInsets.only(right: 4),
                                  child: OutlinedButton(
                                    style: OutlinedButton.styleFrom(
                                      minimumSize: const Size(44, 38),
                                      padding: const EdgeInsets.symmetric(horizontal: 8),
                                    ),
                                    onPressed: () => setState(() => c.text = '${(v + b).clamp(0, t.pendingQty)}'),
                                    child: Text('+$b'),
                                  ),
                                ),
                              TextButton(
                                onPressed: () => setState(() => c.text = '${t.pendingQty}'),
                                child: const Text('ALL'),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  );
                },
              ),
            ),
            SafeArea(
              top: false,
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: SizedBox(
                  width: double.infinity,
                  child: FilledButton.icon(
                    onPressed: _saving ? null : () => _save(tasks),
                    icon: const Icon(Icons.save),
                    label: Text(_saving ? 'SAVING...' : 'SAVE ALL'),
                  ),
                ),
              ),
            ),
          ],
        );
      },
    );
  }
}

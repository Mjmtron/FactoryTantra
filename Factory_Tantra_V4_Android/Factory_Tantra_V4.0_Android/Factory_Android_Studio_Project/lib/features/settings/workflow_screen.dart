import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Manufacturing stages are DATA. Add Welding/Painting/Assembly here - no app or server change needed.
class WorkflowScreen extends StatelessWidget {
  const WorkflowScreen({super.key});

  Future<void> _add(BuildContext context) async {
    final name = TextEditingController();
    var optional = true;
    var complexity = 2;
    var machine = false;
    var consumes = false;
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: const Text('New manufacturing stage'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Field('Name (e.g. Welding)', name),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Optional (not added automatically)'),
                  value: optional,
                  onChanged: (v) => set(() => optional = v),
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Needs a machine'),
                  value: machine,
                  onChanged: (v) => set(() => machine = v),
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Consumes sheet material'),
                  value: consumes,
                  onChanged: (v) => set(() => consumes = v),
                ),
                Row(
                  children: [
                    const Text('XP complexity'),
                    Expanded(
                      child: Slider(
                        min: 1,
                        max: 5,
                        divisions: 4,
                        value: complexity.toDouble(),
                        label: '$complexity',
                        onChanged: (v) => set(() => complexity = v.round()),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Add')),
          ],
        ),
      ),
    );
    if (ok == true && context.mounted && name.text.trim().isNotEmpty) {
      final app = context.read<AppState>();
      await runGuarded(context, () async {
        await app.api.post('/processes', {
          'name': name.text.trim(),
          'is_optional': optional,
          'is_default': !optional,
          'requires_machine': machine,
          'consumes_material': consumes,
          'complexity': complexity,
        });
        app.tick++;
      }, success: 'Stage added');
    }
  }

  Future<void> _rename(BuildContext context, Map<String, dynamic> p) async {
    final c = TextEditingController(text: asStr(p['name']));
    final ok = await showDialog<bool>(
      context: context,
      builder: (d) => AlertDialog(
        title: const Text('Rename stage'),
        content: Field('Name', c),
        actions: [
          TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(d, true), child: const Text('Save')),
        ],
      ),
    );
    if (ok == true && context.mounted && c.text.trim().isNotEmpty) {
      final app = context.read<AppState>();
      await runGuarded(context, () async {
        await app.api.patch('/processes/${p['id']}', {'name': c.text.trim()});
        app.tick++;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('Manufacturing stages')),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _add(context),
        icon: const Icon(Icons.add),
        label: const Text('NEW STAGE'),
      ),
      body: AsyncView<List<Map<String, dynamic>>>(
        load: () async => asMapList(await app.api.get('/processes')),
        builder: (context, rows, refresh) => Column(
          children: [
            const Padding(
              padding: EdgeInsets.fromLTRB(16, 4, 16, 8),
              child: Text(
                'Drag to reorder. The order is used for NEW components; existing components keep their own workflow.',
                style: TextStyle(color: Palette.muted, fontSize: 12),
              ),
            ),
            Expanded(
              child: ReorderableListView.builder(
                padding: const EdgeInsets.fromLTRB(12, 0, 12, 90),
                itemCount: rows.length,
                onReorder: (from, to) async {
                  if (to > from) to -= 1;
                  final ids = rows.map((r) => asInt(r['id'])).toList();
                  ids.insert(to, ids.removeAt(from));
                  await runGuarded(context, () async {
                    await app.api.put('/processes/order', {'process_ids': ids});
                    await refresh();
                  });
                },
                itemBuilder: (context, i) {
                  final p = rows[i];
                  final enabled = asBool(p['is_enabled'], true);
                  return Card(
                    key: ValueKey(p['id']),
                    child: ListTile(
                      leading: ReorderableDragStartListener(index: i, child: const Icon(Icons.drag_handle)),
                      title: Text(
                        asStr(p['name']),
                        style: TextStyle(decoration: enabled ? null : TextDecoration.lineThrough),
                      ),
                      subtitle: Text(
                        [
                          if (asBool(p['is_optional'])) 'optional',
                          if (asBool(p['requires_machine'])) 'machine',
                          if (asBool(p['consumes_material'])) 'uses material',
                          'XP x${asInt(p['complexity'], 1)}',
                        ].join(' | '),
                      ),
                      onLongPress: () => _rename(context, p),
                      trailing: Switch(
                        value: enabled,
                        onChanged: (v) async {
                          await runGuarded(context, () async {
                            await app.api.patch('/processes/${p['id']}', {'is_enabled': v});
                            await refresh();
                          });
                        },
                      ),
                    ),
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }
}

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/network/api_exception.dart';
import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Job titles (designations) and the manufacturing stages each one can perform. Automatic job assignment uses these
/// links: "Designer" linked to Designing means new Designing tasks go to active Designers (least busy first).
class JobTitlesScreen extends StatelessWidget {
  const JobTitlesScreen({super.key});

  Future<void> _edit(BuildContext context, Map<String, dynamic>? t) async {
    final app = context.read<AppState>();
    List<Map<String, dynamic>> procs;
    try {
      procs = asMapList(await app.api.get('/processes'));
    } catch (e) {
      if (context.mounted) toast(context, errText(e), error: true);
      return;
    }
    if (!context.mounted) return;
    final name = TextEditingController(text: t == null ? '' : asStr(t['name']));
    final chosen = <int>{if (t != null) ...((t['process_ids'] as List).map((e) => asInt(e)))};
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: Text(t == null ? 'New job title' : 'Edit job title'),
          content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
              Field('Name (e.g. Laser Operator)', name),
              const Text('Can work on these stages:', style: TextStyle(color: Palette.muted, fontSize: 12)),
              const SizedBox(height: 6),
              Wrap(spacing: 8, runSpacing: 4, children: [
                for (final p in procs)
                  FilterChip(
                    label: Text(asStr(p['name'])),
                    selected: chosen.contains(asInt(p['id'])),
                    onSelected: (v) => set(() => v ? chosen.add(asInt(p['id'])) : chosen.remove(asInt(p['id']))),
                  ),
              ]),
            ]),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Save')),
          ],
        ),
      ),
    );
    if (ok != true || !context.mounted || name.text.trim().length < 2) return;
    await runGuarded(context, () async {
      final body = {'name': name.text.trim(), 'process_ids': chosen.toList()};
      if (t == null) {
        await app.api.post('/job-titles', body);
      } else {
        await app.api.patch('/job-titles/${t['id']}', body);
      }
      app.tick++;
    }, success: 'Saved');
  }

  Future<void> _delete(BuildContext context, Map<String, dynamic> t) async {
    final app = context.read<AppState>();
    final go = await confirmDialog(context, 'Delete "${asStr(t['name'])}"?', 'Only possible when no employee holds this title.', ok: 'DELETE');
    if (!go || !context.mounted) return;
    try {
      await app.api.delete('/job-titles/${t['id']}');
      app.tick++;
    } on ApiException catch (e) {
      if (context.mounted) toast(context, e.message, error: true);
    } catch (e) {
      if (context.mounted) toast(context, errText(e), error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('Job titles')),
      floatingActionButton: FloatingActionButton.extended(onPressed: () => _edit(context, null), icon: const Icon(Icons.add), label: const Text('NEW TITLE')),
      body: AsyncView<List<Map<String, dynamic>>>(
        load: () async => asMapList(await app.api.get('/job-titles')),
        builder: (context, rows, refresh) {
          if (rows.isEmpty) return const EmptyState('No job titles yet. Create "Designer", "Laser Operator"... and link them to stages.', icon: Icons.badge_outlined);
          return ListView.separated(
            padding: const EdgeInsets.fromLTRB(12, 10, 12, 90),
            itemCount: rows.length,
            separatorBuilder: (_, __) => const SizedBox(height: 8),
            itemBuilder: (context, i) {
              final t = rows[i];
              final active = asBool(t['is_active'], true);
              return Card(
                child: ListTile(
                  onTap: () => _edit(context, t),
                  title: Text(asStr(t['name']), style: TextStyle(decoration: active ? null : TextDecoration.lineThrough)),
                  subtitle: Text('${asInt(t['employees'])} employee(s)\n${(t['processes'] as List).isEmpty ? 'No stages linked' : (t['processes'] as List).join(', ')}'),
                  isThreeLine: true,
                  trailing: Row(mainAxisSize: MainAxisSize.min, children: [
                    Switch(
                      value: active,
                      onChanged: (v) async {
                        await runGuarded(context, () async {
                          await app.api.patch('/job-titles/${t['id']}', {'is_active': v});
                          app.tick++;
                        });
                      },
                    ),
                    IconButton(icon: const Icon(Icons.delete_outline), onPressed: () => _delete(context, t)),
                  ]),
                ),
              );
            },
          );
        },
      ),
    );
  }
}

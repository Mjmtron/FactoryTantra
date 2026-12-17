import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../core/models/models.dart';
import '../../core/util/json_util.dart';
import '../../core/v21/v21_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// TEAM (V4.1): who is working on this task, what each person did (append-only history) and bringing a colleague on.
/// There is deliberately no "leave" or "remove": everybody who worked stays on record and keeps their XP.
Future<void> showTeamSheet(BuildContext context, TaskItem task) {
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    backgroundColor: Palette.surface,
    builder: (c) => FractionallySizedBox(heightFactor: 0.85, child: _TeamSheet(task: task)),
  );
}

class _TeamData {
  _TeamData(this.people, this.logs, this.colleagues);
  final List<Map<String, dynamic>> people;
  final List<Map<String, dynamic>> logs;
  final List<Map<String, dynamic>> colleagues;
}

class _TeamSheet extends StatefulWidget {
  const _TeamSheet({required this.task});
  final TaskItem task;

  @override
  State<_TeamSheet> createState() => _TeamSheetState();
}

class _TeamSheetState extends State<_TeamSheet> {
  late Future<_TeamData> _future;
  int? _pick;

  @override
  void initState() {
    super.initState();
    _future = _fetch();
  }

  Future<_TeamData> _fetch() async {
    final api = context.read<AppState>().api;
    final people = await api.taskParticipants(widget.task.id);
    List<Map<String, dynamic>> logs = <Map<String, dynamic>>[];
    List<Map<String, dynamic>> colleagues = <Map<String, dynamic>>[];
    try {
      logs = await api.taskLogs(widget.task.id);
    } catch (_) {}
    try {
      colleagues = await api.taskColleagues(widget.task.id);
    } catch (_) {}
    return _TeamData(people, logs, colleagues);
  }

  Future<void> _share() async {
    final id = _pick;
    if (id == null) return;
    final api = context.read<AppState>().api;
    final done = await runGuarded(context, () async {
      await api.shareTask(widget.task.id, id);
    }, success: 'Shared. They can now see and update this task');
    if (done && mounted) {
      setState(() {
        _pick = null;
        _future = _fetch();
      });
    }
  }

  String _when(dynamic v) {
    final d = asDate(v);
    return d == null ? '' : DateFormat('d MMM, HH:mm').format(d.toLocal());
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<_TeamData>(
      future: _future,
      builder: (context, snap) {
        if (snap.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snap.hasError) {
          return Padding(
            padding: const EdgeInsets.all(20),
            child: Text('Could not load the team: ${snap.error}', style: const TextStyle(color: Palette.muted)),
          );
        }
        final d = snap.data!;
        return ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Text('Team - ${widget.task.stage} / ${widget.task.component}', style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
            const SizedBox(height: 4),
            const Text(
              'Anyone in the department can continue this task. Joining cannot be undone, so everyone\'s work stays on record.',
              style: TextStyle(color: Palette.muted, fontSize: 12),
            ),
            const SizedBox(height: 12),
            const Text('WORKING ON THIS', style: TextStyle(color: Palette.amber, fontWeight: FontWeight.w900, letterSpacing: 1)),
            for (final p in d.people)
              ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text('${asStr(p['name'])}${asBool(p['is_lead']) ? '  (first)' : ''}'),
                subtitle: Text('Done ${asInt(p['completed'])}  |  Rejected ${asInt(p['rejected'])}  |  ${asStr(p['joined_via']).replaceAll('_', ' ')}'),
              ),
            const SizedBox(height: 10),
            const Text('ACTIVITY', style: TextStyle(color: Palette.amber, fontWeight: FontWeight.w900, letterSpacing: 1)),
            if (d.logs.isEmpty) const Padding(padding: EdgeInsets.symmetric(vertical: 8), child: Text('No updates yet.', style: TextStyle(color: Palette.muted))),
            for (final l in d.logs.reversed)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 3),
                child: Text(
                  '${asStr(l['employee'], '#${asInt(l['user_id'])}')}: '
                  '${asInt(l['completed']) > 0 ? '+${asInt(l['completed'])} done ' : ''}'
                  '${asInt(l['rejected']) > 0 ? '+${asInt(l['rejected'])} rejected ' : ''}'
                  '${asStr(l['status_after']).isNotEmpty && asStr(l['status_before']) != asStr(l['status_after']) ? '(${asStr(l['status_before'], 'assigned').replaceAll('_', ' ')} to ${asStr(l['status_after']).replaceAll('_', ' ')}) ' : ''}'
                  '${asStr(l['note']).isNotEmpty ? '"${asStr(l['note'])}" ' : ''}'
                  '- ${_when(l['at'])}',
                  style: const TextStyle(fontSize: 12),
                ),
              ),
            if (d.colleagues.isNotEmpty) ...[
              const SizedBox(height: 14),
              const Text('BRING A COLLEAGUE ONTO THIS TASK', style: TextStyle(color: Palette.amber, fontWeight: FontWeight.w900, letterSpacing: 1)),
              const SizedBox(height: 6),
              DropdownButtonFormField<int>(
                isExpanded: true,
                initialValue: _pick,
                hint: const Text('Choose a colleague'),
                items: [
                  for (final c in d.colleagues) DropdownMenuItem<int>(value: asInt(c['user_id']), child: Text(asStr(c['name']))),
                ],
                onChanged: (v) => setState(() => _pick = v),
              ),
              const SizedBox(height: 8),
              FilledButton.icon(onPressed: _pick == null ? null : _share, icon: const Icon(Icons.group_add), label: const Text('SHARE')),
            ],
          ],
        );
      },
    );
  }
}

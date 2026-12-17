import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// v4.3 Factory Team: everybody in the factory by department, with job title, role, availability and the operations they can do.
/// Shows no phone numbers, pay or other private data (the server does not send them). Your own department comes first.
class TeamDirectoryScreen extends StatefulWidget {
  const TeamDirectoryScreen({super.key});
  @override
  State<TeamDirectoryScreen> createState() => _TeamDirectoryScreenState();
}

class _TeamDirectoryScreenState extends State<TeamDirectoryScreen> {
  String _q = '';
  int _reload = 0;

  Color _status(String s) => s == 'available' ? Palette.teal : (s == 'busy' ? Palette.amber : Palette.muted);

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Column(children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(14, 12, 14, 4),
        child: TextField(
          decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Search name, department, job title or operation', isDense: true),
          onChanged: (v) => setState(() { _q = v.trim(); _reload++; }),
        ),
      ),
      Expanded(
        child: AsyncView<Map<String, dynamic>>(
          key: ValueKey('team-$_reload'),
          load: () async => Map<String, dynamic>.from(await app.api.get('/team/directory', query: {if (_q.isNotEmpty) 'q': _q}) as Map),
          builder: (context, d, refresh) {
            final groups = asMapList(d['departments']);
            if (groups.isEmpty) return const EmptyState('Nobody matches your search.', icon: Icons.groups_outlined);
            return RefreshIndicator(
              onRefresh: refresh,
              child: ListView(padding: const EdgeInsets.all(14), children: [
                for (final g in groups) ...[
                  Padding(
                    padding: const EdgeInsets.only(top: 6, bottom: 8),
                    child: Text('${asStr(g['department']).toUpperCase()}  -  ${asInt(g['available'])} of ${asMapList(g['members']).length} available',
                        style: const TextStyle(fontWeight: FontWeight.w900, letterSpacing: 1, fontSize: 12, color: Palette.muted)),
                  ),
                  for (final m in asMapList(g['members'])) _member(m),
                ],
              ]),
            );
          },
        ),
      ),
    ]);
  }

  Widget _member(Map<String, dynamic> m) {
    final ops = (m['operations'] is List) ? (m['operations'] as List).map((e) => e.toString()).toList() : <String>[];
    final status = asStr(m['status']);
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: SectionCard(
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          CircleAvatar(radius: 22, backgroundColor: Palette.surfaceHigh, child: Text(asStr(m['initials']), style: const TextStyle(fontWeight: FontWeight.w900))),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                Flexible(child: Text('${asStr(m['name'])}${m['is_me'] == true ? '  (you)' : ''}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15))),
                const SizedBox(width: 8),
                Container(width: 9, height: 9, decoration: BoxDecoration(color: _status(status), shape: BoxShape.circle)),
                const SizedBox(width: 4),
                Text(asStr(m['status_label']), style: TextStyle(color: _status(status), fontSize: 11, fontWeight: FontWeight.w700)),
              ]),
              Text([asStr(m['job_title']), asStr(m['role'])].where((e) => e.isNotEmpty).join('  -  '), style: const TextStyle(color: Palette.muted, fontSize: 12)),
              if (ops.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Wrap(spacing: 6, runSpacing: 4, children: [
                    for (final o in ops) Chip(label: Text(o, style: const TextStyle(fontSize: 11)), visualDensity: VisualDensity.compact, padding: EdgeInsets.zero),
                  ]),
                ),
              if (asInt(m['active_tasks']) > 0)
                Padding(padding: const EdgeInsets.only(top: 4), child: Text('${asInt(m['active_tasks'])} open task(s)', style: const TextStyle(color: Palette.muted, fontSize: 11))),
            ]),
          ),
        ]),
      ),
    );
  }
}

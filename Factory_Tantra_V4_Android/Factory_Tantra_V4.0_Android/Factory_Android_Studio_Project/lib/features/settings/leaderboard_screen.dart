import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

class LeaderboardScreen extends StatefulWidget {
  const LeaderboardScreen({super.key});
  @override
  State<LeaderboardScreen> createState() => _LeaderboardScreenState();
}

class _LeaderboardScreenState extends State<LeaderboardScreen> {
  String _period = 'week';
  String _scope = 'employee';

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('Leaderboard')),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              children: [
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'day', label: Text('Today')),
                    ButtonSegment(value: 'week', label: Text('Week')),
                    ButtonSegment(value: 'month', label: Text('Month')),
                    ButtonSegment(value: 'all', label: Text('All')),
                  ],
                  selected: {_period},
                  onSelectionChanged: (v) => setState(() => _period = v.first),
                ),
                const SizedBox(height: 8),
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'employee', label: Text('People'), icon: Icon(Icons.person)),
                    ButtonSegment(value: 'department', label: Text('Teams'), icon: Icon(Icons.groups)),
                  ],
                  selected: {_scope},
                  onSelectionChanged: (v) => setState(() => _scope = v.first),
                ),
              ],
            ),
          ),
          Expanded(
            child: AsyncView<List<Map<String, dynamic>>>(
              key: ValueKey('$_period$_scope'),
              load: () async =>
                  asMapList(await app.api.get('/leaderboard', query: {'period': _period, 'scope': _scope})),
              builder: (context, rows, _) {
                if (rows.isEmpty) {
                  return const EmptyState('No production recorded in this period.', icon: Icons.leaderboard);
                }
                return ListView.separated(
                  padding: const EdgeInsets.all(12),
                  itemCount: rows.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 8),
                  itemBuilder: (_, i) {
                    final r = rows[i];
                    final rank = asInt(r['rank']);
                    final medal = rank == 1
                        ? Palette.amber
                        : (rank == 2 ? const Color(0xFFB0BEC5) : (rank == 3 ? const Color(0xFFCD7F32) : Palette.muted));
                    return Card(
                      child: ListTile(
                        leading: CircleAvatar(
                          backgroundColor: medal.withOpacity(0.2),
                          child: Text(
                            '$rank',
                            style: TextStyle(color: medal, fontWeight: FontWeight.w900),
                          ),
                        ),
                        title: Text(asStr(r['name'] ?? r['department'])),
                        subtitle: Text('${asInt(r['pieces'])} pieces'),
                        trailing: Text(
                          '${asInt(r['xp'])} XP',
                          style: const TextStyle(color: Palette.amber, fontWeight: FontWeight.w900),
                        ),
                      ),
                    );
                  },
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}

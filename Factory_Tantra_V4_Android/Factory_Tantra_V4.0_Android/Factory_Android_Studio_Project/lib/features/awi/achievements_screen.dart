import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v23/v23_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// My badges, and separate leaderboards (quality, productivity, team, improvement, mentoring).
/// Boards list top entries only; nobody is ever shown as "last".
class AchievementsScreen extends StatelessWidget {
  const AchievementsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Achievements'),
          bottom: const TabBar(tabs: [Tab(text: 'My badges'), Tab(text: 'Leaderboards')]),
        ),
        body: const TabBarView(children: [_BadgesTab(), _BoardsTab()]),
      ),
    );
  }
}

class _BadgesTab extends StatelessWidget {
  const _BadgesTab();
  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<List<Map<String, dynamic>>>(
      load: () => app.api.myAchievements(),
      builder: (context, rows, refresh) {
        final earned = rows.where((r) => asBool(r['earned'])).length;
        return ListView(
          padding: const EdgeInsets.all(12),
          children: [
            Padding(
              padding: const EdgeInsets.all(4),
              child: Text('$earned of ${rows.length} badges earned', style: const TextStyle(color: Palette.muted)),
            ),
            if (app.can('xp.adjust'))
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: OutlinedButton.icon(
                  icon: const Icon(Icons.emoji_events_outlined),
                  label: const Text('Check who has earned new badges'),
                  onPressed: () async {
                    var n = 0;
                    final ok = await runGuarded(context, () async {
                      final r = await app.api.evaluateAchievements();
                      n = asMapList(r['awarded']).length;
                    });
                    if (ok && context.mounted) {
                      toast(context, n == 0 ? 'No new badges this time' : '$n badge(s) awarded');
                      await refresh();
                    }
                  },
                ),
              ),
            for (final r in rows)
              Card(
                child: ListTile(
                  leading: Icon(asBool(r['earned']) ? Icons.emoji_events : Icons.lock_outline,
                      color: asBool(r['earned']) ? Palette.amber : Palette.muted, size: 30),
                  title: Text(asStr(r['title']), style: TextStyle(fontWeight: FontWeight.w800, color: asBool(r['earned']) ? null : Palette.muted)),
                  subtitle: Text(asStr(r['description'])),
                  trailing: Text('+${asInt(r['xp_reward'])} XP', style: const TextStyle(color: Palette.amber, fontWeight: FontWeight.w800)),
                ),
              ),
          ],
        );
      },
    );
  }
}

class _BoardsTab extends StatelessWidget {
  const _BoardsTab();

  static const _titles = {
    'quality': ['Quality (first-pass)', 'first_pass_quality', Icons.verified],
    'productivity': ['Productivity vs standard', 'vs_standard', Icons.speed],
    'team': ['Team players (shared tasks)', 'shared_tasks', Icons.groups],
    'improvement': ['Skill growth', 'skill_points_gained', Icons.trending_up],
    'mentoring': ['Training mentors', 'sessions_delivered', Icons.school],
  };

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<Map<String, dynamic>>(
      load: () => app.api.leaderboards(),
      builder: (context, data, refresh) {
        final boards = Map<String, dynamic>.from(data['boards'] as Map? ?? {});
        return ListView(
          padding: const EdgeInsets.all(12),
          children: [
            const Padding(
              padding: EdgeInsets.all(4),
              child: Text('Last 30 days. Separate boards, top entries only, minimum activity required.',
                  style: TextStyle(color: Palette.muted, fontSize: 12)),
            ),
            for (final key in _titles.keys)
              SectionCard(
                title: _titles[key]![0] as String,
                child: Builder(builder: (_) {
                  final entries = asMapList(boards[key]);
                  if (entries.isEmpty) return const Text('Not enough activity yet.', style: TextStyle(color: Palette.muted));
                  final metric = _titles[key]![1] as String;
                  return Column(children: [
                    for (var i = 0; i < entries.length; i++)
                      ListTile(
                        dense: true,
                        contentPadding: EdgeInsets.zero,
                        leading: CircleAvatar(radius: 14, backgroundColor: Palette.surfaceHigh, child: Text('${i + 1}')),
                        title: Text(asStr(entries[i]['name'])),
                        trailing: Text(_fmt(key, entries[i][metric]), style: const TextStyle(fontWeight: FontWeight.w800, color: Palette.teal)),
                      ),
                  ]);
                }),
              ),
          ],
        );
      },
    );
  }

  static String _fmt(String key, dynamic v) {
    final d = asDouble(v);
    if (key == 'quality') return '${(d * 100).toStringAsFixed(1)}%';
    if (key == 'productivity') return '${d.toStringAsFixed(2)}x';
    return d.toStringAsFixed(d % 1 == 0 ? 0 : 1);
  }
}

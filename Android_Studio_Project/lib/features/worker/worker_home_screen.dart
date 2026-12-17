import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/models/models.dart';
import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import '../settings/leaderboard_screen.dart';
import '../team/worker_profile_screen.dart';
import 'availability_card.dart';
import 'task_card.dart';

class _Data {
  _Data(this.stats, this.tasks);
  final Map<String, dynamic>? stats; // null when offline
  final List<TaskItem> tasks;
}

/// Worker dashboard: level / XP / streak / daily goal / tasks / achievements.
class WorkerHomeScreen extends StatelessWidget {
  const WorkerHomeScreen({super.key});

  Future<_Data> _load(AppState app) async {
    final tasks = await app.loadMyTasks();
    Map<String, dynamic>? stats;
    try {
      stats = await app.api.get('/me/stats') as Map<String, dynamic>;
    } catch (_) {
      stats = null; // offline: tasks still work
    }
    return _Data(stats, tasks);
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<_Data>(
      load: () => _load(app),
      builder: (context, d, refresh) {
        final s = d.stats;
        // Highest priority first (1 urgent .. 4 low); the deadline only breaks ties inside one priority. Done on the phone too so
        // the order also holds for the offline cache. Never sorted by creation or delivery date alone.
        final sorted = sortByPriority(d.tasks);
        final current = sorted.where((t) => t.status != 'not_started' && t.status != 'assigned').toList();
        final pending = sorted.where((t) => t.status == 'not_started' || t.status == 'assigned').toList();
        return ListView(
          padding: const EdgeInsets.all(14),
          children: [
            const AvailabilityCard(),
            if (s != null)
              InkWell(
                borderRadius: BorderRadius.circular(16),
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute(builder: (_) => WorkerProfileScreen(userId: app.user!.id)),
                ),
                child: _Hero(stats: s),
              ),
            if (s == null)
              const SectionCard(
                child: Text('Offline - showing your last known tasks.', style: TextStyle(color: Palette.muted)),
              ),
            const SizedBox(height: 12),
            if (s != null) _TaskCounts(stats: s),
            const SizedBox(height: 14),
            if (d.tasks.isEmpty)
              const SizedBox(
                height: 240,
                child: EmptyState('No tasks assigned to you right now.', icon: Icons.task_alt),
              ),
            if (current.isNotEmpty) const _Heading('In progress'),
            for (final t in current)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: TaskCard(task: t),
              ),
            if (pending.isNotEmpty) const _Heading('Waiting to start'),
            for (final t in pending)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: TaskCard(task: t),
              ),
            if (s != null && (s['achievements'] as List).isNotEmpty) ...[
              const _Heading('Achievements'),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  for (final a in asMapList(s['achievements']))
                    Chip(
                      avatar: const Icon(Icons.emoji_events, color: Palette.amber, size: 18),
                      label: Text(asStr(a['title'])),
                    ),
                ],
              ),
            ],
            const SizedBox(height: 12),
            OutlinedButton.icon(
              onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const LeaderboardScreen())),
              icon: const Icon(Icons.leaderboard),
              label: const Text('TEAM LEADERBOARD'),
            ),
          ],
        );
      },
    );
  }
}

class _Heading extends StatelessWidget {
  const _Heading(this.text);
  final String text;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 6, bottom: 10),
    child: Text(
      text.toUpperCase(),
      style: const TextStyle(color: Palette.muted, fontSize: 12, fontWeight: FontWeight.w800, letterSpacing: 1.2),
    ),
  );
}

class _Hero extends StatelessWidget {
  const _Hero({required this.stats});
  final Map<String, dynamic> stats;
  @override
  Widget build(BuildContext context) {
    final xp = asInt(stats['xp']);
    final toNext = asInt(stats['xp_to_next_level']);
    final level = asInt(stats['level'], 1);
    final levelSpan = (level * level * 100) - ((level - 1) * (level - 1) * 100);
    final into = levelSpan - toNext;
    return SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              LevelBadge(level: level),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(asStr(stats['name']),
                        maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
                    Text(
                      '${asStr(stats['department'], 'No department')}  |  ${asStr(stats['workstation'], 'No workstation')}',
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(color: Palette.muted, fontSize: 12),
                    ),
                  ],
                ),
              ),
              Column(
                children: [
                  const Icon(Icons.local_fire_department, color: Palette.orange),
                  Text(
                    '${asInt(stats['streak_days'])} day${asInt(stats['streak_days']) == 1 ? '' : 's'}',
                    style: const TextStyle(fontSize: 11),
                  ),
                ],
              ),
            ],
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Text(
                '$xp XP',
                style: const TextStyle(color: Palette.amber, fontWeight: FontWeight.w900),
              ),
              const Spacer(),
              Flexible(
                child: Text('$toNext to level ${level + 1}',
                    maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Palette.muted, fontSize: 12)),
              ),
            ],
          ),
          const SizedBox(height: 6),
          GameBar(value: levelSpan == 0 ? 0 : into / levelSpan, color: Palette.amber),
          const SizedBox(height: 14),
          Row(
            children: [
              const Text(
                'DAILY GOAL',
                style: TextStyle(color: Palette.muted, fontSize: 11, fontWeight: FontWeight.w800, letterSpacing: 1),
              ),
              const Spacer(),
              Text(
                '${asInt(stats['today_completed'])} / ${asInt(stats['daily_goal'])} pcs',
                style: const TextStyle(fontSize: 12),
              ),
            ],
          ),
          const SizedBox(height: 6),
          GameBar(value: asDouble(stats['daily_progress_pct']) / 100, color: Palette.teal),
        ],
      ),
    );
  }
}

class _TaskCounts extends StatelessWidget {
  const _TaskCounts({required this.stats});
  final Map<String, dynamic> stats;
  @override
  Widget build(BuildContext context) {
    final t = Map<String, dynamic>.from(stats['tasks'] as Map);
    return Row(
      children: [
        Expanded(
          child: StatTile(label: 'Pending', value: '${asInt(t['pending'])}', color: Palette.muted),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: StatTile(label: 'Current', value: '${asInt(t['current'])}', color: Palette.teal),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: StatTile(label: 'Completed', value: '${asInt(t['completed'])}', color: Palette.green),
        ),
      ],
    );
  }
}

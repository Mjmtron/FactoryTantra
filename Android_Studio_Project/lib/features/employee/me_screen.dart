import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import '../awi/achievements_screen.dart';
import '../awi/my_entries_screen.dart';
import '../settings/leaderboard_screen.dart';
import '../team/preferences_screen.dart';
import '../team/worker_profile_screen.dart';

/// v4.3 "Me": my performance in one place - level, XP, streak, what I completed - with one-tap access to my full history,
/// achievements, the leaderboard and my task preferences. (Replaces the separate Home / Update / Profile pages that repeated each other.)
class MeScreen extends StatelessWidget {
  const MeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<Map<String, dynamic>?>(
      load: () async {
        try {
          return Map<String, dynamic>.from(await app.api.get('/me/stats') as Map);
        } catch (_) {
          return null; // offline
        }
      },
      builder: (context, s, refresh) {
        final u = app.user!;
        return RefreshIndicator(
          onRefresh: refresh,
          child: ListView(padding: const EdgeInsets.all(14), children: [
            SectionCard(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(u.fullName, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w900)),
                const SizedBox(height: 6),
                if (s == null)
                  const Text('Offline - connect to see your latest numbers.', style: TextStyle(color: Palette.muted))
                else
                  Wrap(spacing: 18, runSpacing: 8, children: [
                    _stat('LEVEL', '${asInt(s['level'], 1)}'),
                    _stat('XP', '${asInt(s['xp'])}'),
                    _stat('STREAK', '${asInt(s['streak_days'])} days'),
                    _stat('TODAY', '${asInt(s['today_completed'])} pcs'),
                  ]),
              ]),
            ),
            const SizedBox(height: 10),
            _link(context, Icons.history, 'My work history and contribution', () => WorkerProfileScreen(userId: u.id)),
            _link(context, Icons.fact_check_outlined, 'My entries', () => const MyEntriesScreen()),
            _link(context, Icons.emoji_events_outlined, 'Achievements', () => const AchievementsScreen()),
            _link(context, Icons.leaderboard_outlined, 'Leaderboard', () => const LeaderboardScreen()),
            _link(context, Icons.tune, 'My task preferences', () => PreferencesScreen(userId: u.id, name: u.fullName)),
          ]),
        );
      },
    );
  }

  Widget _stat(String label, String value) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(label, style: const TextStyle(color: Palette.muted, fontSize: 10, letterSpacing: 1, fontWeight: FontWeight.w800)),
        Text(value, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900, color: Palette.amber)),
      ]);

  Widget _link(BuildContext context, IconData icon, String label, Widget Function() page) => Card(
        child: ListTile(
          leading: Icon(icon, color: Palette.teal),
          title: Text(label),
          trailing: const Icon(Icons.chevron_right),
          onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => page())),
        ),
      );
}

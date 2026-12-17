import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../state/app_state.dart';
import '../auth/server_setup_screen.dart';
import '../reports/reports_screen.dart';
import 'leaderboard_screen.dart';
import 'sync_status_screen.dart';
import '../developer/developer_screen.dart';
import '../help/help_screen.dart';
import '../../core/v4/roles.dart';
import 'workflow_screen.dart';
import '../orders/scan_screen.dart';
import '../owner/system_health_screen.dart';
import 'job_titles_screen.dart';
import '../team/worker_profile_screen.dart';
import '../awi/achievements_screen.dart';
import '../awi/corrections_inbox_screen.dart';
import '../awi/intelligence_screen.dart';
import '../awi/my_entries_screen.dart';
import '../awi/performance_screen.dart';
import '../awi/skills_screen.dart';
import '../awi/xp_history_screen.dart';
import '../awi/xp_settings_screen.dart';

class MoreMenu extends StatelessWidget {
  const MoreMenu({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    void open(Widget w) => Navigator.of(context).push(MaterialPageRoute(builder: (_) => w));
    final devOnly = isDeveloperOnly(app.can);
    return PopupMenuButton<String>(
      onSelected: (v) async {
        switch (v) {
          case 'leaderboard':
            open(const LeaderboardScreen());
          case 'profile':
            open(WorkerProfileScreen(userId: app.user!.id));
          case 'myxp':
            open(const XpHistoryScreen());
          case 'myentries':
            open(const MyEntriesScreen());
          case 'myskills':
            open(const SkillsScreen());
          case 'myperf':
            open(const PerformanceScreen());
          case 'achievements':
            open(const AchievementsScreen());
          case 'corrections':
            open(const CorrectionsInboxScreen());
          case 'intelligence':
            open(const IntelligenceScreen());
          case 'xpsettings':
            open(const XpSettingsScreen());
          case 'jobtitles':
            open(const JobTitlesScreen());
          case 'workflow':
            open(const WorkflowScreen());
          case 'reports':
            open(const ReportsScreen());
          case 'scan':
            open(const ScanScreen());
          case 'health':
            open(const SystemHealthScreen());
          case 'help':
            open(const HelpScreen());
          case 'developer':
            open(Scaffold(appBar: AppBar(title: const Text('Developer Console')), body: const DeveloperScreen()));
          case 'sync':
            open(const SyncStatusScreen());
          case 'server':
            open(const ServerSetupScreen());
          case 'logout':
            if (app.pending > 0) {
              final ok = await showDialog<bool>(
                context: context,
                builder: (c) => AlertDialog(
                  title: const Text('Unsynced work'),
                  content: Text(
                    '${app.pending} update(s) have not reached the server yet. They stay on this phone and sync after you sign in again.',
                  ),
                  actions: [
                    TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
                    FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Sign out')),
                  ],
                ),
              );
              if (ok != true) return;
            }
            await app.logout();
        }
      },
      itemBuilder: (_) => [
        if (!devOnly) ...[
          const PopupMenuItem(
            value: 'leaderboard',
            child: ListTile(leading: Icon(Icons.leaderboard), title: Text('Leaderboard')),
          ),
          const PopupMenuItem(
            value: 'profile',
            child: ListTile(leading: Icon(Icons.badge), title: Text('My profile')),
          ),
        ],
        // V4.0: an account that holds developer permissions besides business ones reaches the console from here
        if (hasAnyDev(app.can) && !devOnly)
          const PopupMenuItem(value: 'developer', child: ListTile(leading: Icon(Icons.terminal), title: Text('Developer Console'))),
        if (!app.can('dashboard.owner') && !devOnly) ...[
          const PopupMenuItem(value: 'myxp', child: ListTile(leading: Icon(Icons.bolt), title: Text('My XP'))),
          const PopupMenuItem(value: 'myentries', child: ListTile(leading: Icon(Icons.edit_note), title: Text('My entries / corrections'))),
          const PopupMenuItem(value: 'myskills', child: ListTile(leading: Icon(Icons.build_circle_outlined), title: Text('My skills'))),
          const PopupMenuItem(value: 'myperf', child: ListTile(leading: Icon(Icons.insights), title: Text('My performance'))),
        ],
        if (!devOnly)
          const PopupMenuItem(value: 'achievements', child: ListTile(leading: Icon(Icons.emoji_events_outlined), title: Text('Achievements'))),
        if (app.can('production.correct'))
          const PopupMenuItem(value: 'corrections', child: ListTile(leading: Icon(Icons.rule), title: Text('Corrections & flags'))),
        if (app.can('dashboard.owner'))
          const PopupMenuItem(value: 'intelligence', child: ListTile(leading: Icon(Icons.analytics_outlined), title: Text('Factory intelligence'))),
        if (app.can('xp.configure'))
          const PopupMenuItem(value: 'xpsettings', child: ListTile(leading: Icon(Icons.tune), title: Text('XP settings'))),
        if (app.can('jobtitles.write'))
          const PopupMenuItem(
            value: 'jobtitles',
            child: ListTile(leading: Icon(Icons.work_outline), title: Text('Job titles')),
          ),
        if (app.can('workflow.configure'))
          const PopupMenuItem(
            value: 'workflow',
            child: ListTile(leading: Icon(Icons.account_tree_outlined), title: Text('Manufacturing stages')),
          ),
        if (app.can('reports.read'))
          const PopupMenuItem(
            value: 'reports',
            child: ListTile(leading: Icon(Icons.assessment_outlined), title: Text('Reports')),
          ),
        if (!devOnly)
          const PopupMenuItem(
            value: 'scan',
            child: ListTile(leading: Icon(Icons.qr_code_scanner), title: Text('Scan component QR')),
          ),
        if (app.can('system.configure'))
          const PopupMenuItem(
            value: 'health',
            child: ListTile(leading: Icon(Icons.monitor_heart_outlined), title: Text('System health')),
          ),
        const PopupMenuItem(
          value: 'help',
          child: ListTile(leading: Icon(Icons.help_outline), title: Text('Help')),
        ),
        const PopupMenuItem(
          value: 'sync',
          child: ListTile(leading: Icon(Icons.sync), title: Text('Sync status')),
        ),
        const PopupMenuItem(
          value: 'server',
          child: ListTile(leading: Icon(Icons.dns_outlined), title: Text('Server address')),
        ),
        const PopupMenuItem(
          value: 'logout',
          child: ListTile(leading: Icon(Icons.logout), title: Text('Sign out')),
        ),
      ],
    );
  }
}

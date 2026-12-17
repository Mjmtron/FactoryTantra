import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../state/app_state.dart';
import '../auth/server_setup_screen.dart';
import '../reports/reports_screen.dart';
import 'leaderboard_screen.dart';
import 'sync_status_screen.dart';
import 'workflow_screen.dart';
import '../orders/scan_screen.dart';
import '../owner/system_health_screen.dart';
import 'job_titles_screen.dart';
import '../team/worker_profile_screen.dart';

class MoreMenu extends StatelessWidget {
  const MoreMenu({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    void open(Widget w) => Navigator.of(context).push(MaterialPageRoute(builder: (_) => w));
    return PopupMenuButton<String>(
      onSelected: (v) async {
        switch (v) {
          case 'leaderboard':
            open(const LeaderboardScreen());
          case 'profile':
            open(WorkerProfileScreen(userId: app.user!.id));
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
        const PopupMenuItem(
          value: 'leaderboard',
          child: ListTile(leading: Icon(Icons.leaderboard), title: Text('Leaderboard')),
        ),
        const PopupMenuItem(
          value: 'profile',
          child: ListTile(leading: Icon(Icons.badge), title: Text('My profile')),
        ),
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

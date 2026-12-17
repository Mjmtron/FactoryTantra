import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../state/app_state.dart';
import '../auth/server_setup_screen.dart';
import '../reports/reports_screen.dart';
import 'leaderboard_screen.dart';
import 'sync_status_screen.dart';
import 'workflow_screen.dart';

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
          case 'workflow':
            open(const WorkflowScreen());
          case 'reports':
            open(const ReportsScreen());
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

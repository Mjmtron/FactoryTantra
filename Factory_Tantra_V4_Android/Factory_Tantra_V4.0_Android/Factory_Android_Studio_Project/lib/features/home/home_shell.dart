import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../orders/order_board_screen.dart';
import '../inventory/stock_home_screen.dart';
import '../worker/available_tasks_screen.dart';
import '../../state/app_state.dart';
import '../../ui/widgets.dart';
import '../alerts/notifications_screen.dart';
import '../inventory/inventory_screen.dart';
import '../orders/orders_screen.dart';
import '../owner/owner_dashboard_screen.dart';
import '../settings/more_menu.dart';
import '../team/team_screen.dart';
import '../worker/bulk_update_screen.dart';
import '../worker/task_board_screen.dart';
import '../worker/worker_home_screen.dart';
import '../developer/developer_screen.dart';
import '../help/help_screen.dart';
import '../help/tutorial_banner.dart';
import '../../core/v4/roles.dart';
import '../workspace/workspace_home_screen.dart';

class _Tab {
  const _Tab(this.label, this.icon, this.builder);
  final String label;
  final IconData icon;
  final Widget Function() builder;
}

/// Bottom navigation is built from the user's PERMISSIONS (not hard-coded roles), so custom roles
/// created by the owner automatically get the right screens.
class HomeShell extends StatefulWidget {
  const HomeShell({super.key});
  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _index = 0;

  List<_Tab> _tabs(AppState s) {
    final owner = s.can('dashboard.owner');
    // V4.0: a Developer account (technical permissions only) gets the Developer Console as Home and no production/XP screens.
    final devOnly = isDeveloperOnly(s.can);
    if (devOnly) {
      return [
        _Tab('Home', Icons.terminal, () => const DeveloperScreen()),
        _Tab('Alerts', Icons.notifications_outlined, () => const NotificationsScreen()),
      ];
    }
    return [
      _Tab('Home', Icons.dashboard_outlined, () => owner ? const OwnerDashboardScreen() : const WorkerHomeScreen()),
      // V3: role workspaces (CAD / Laser / Bender / Buffer / Packager) for floor staff; managers keep the Tasks board.
      if (!owner && !s.can('tasks.assign') && s.can('production.update_own'))
        _Tab('Work', Icons.precision_manufacturing_outlined, () => const WorkspaceHomeScreen()),
      if (s.can('tasks.assign')) _Tab('Tasks', Icons.assignment_ind_outlined, () => const TaskBoardScreen()),
      if (s.can('tasks.claim') && !s.can('tasks.assign')) _Tab('Available', Icons.add_task, () => const AvailableTasksScreen()),
      if (!owner && s.can('production.update_own')) _Tab('Update', Icons.edit_note, () => const BulkUpdateScreen()),
      if (s.can('orders.read')) _Tab('Board', Icons.view_agenda_outlined, () => const OrderBoardScreen()),
      if (s.can('orders.write')) _Tab('Orders', Icons.receipt_long_outlined, () => const OrdersScreen()),
      if (s.can('inventory.read')) _Tab('Stock', Icons.inventory_2_outlined, () => const StockHomeScreen()),
      if (s.can('employees.read') || s.can('machines.read'))
        _Tab('Team', Icons.groups_outlined, () => const TeamScreen()),
      _Tab('Alerts', Icons.notifications_outlined, () => const NotificationsScreen()),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final tabs = _tabs(s);
    if (_index >= tabs.length) _index = 0;
    final tab = tabs[_index];
    return Scaffold(
      appBar: AppBar(
        title: Text(tab.label),
        actions: [
          // V4.0 contextual help: opens the guide for the screen you are on
          IconButton(
            icon: const Icon(Icons.help_outline),
            tooltip: 'Help for this screen',
            onPressed: () => Navigator.of(context).push(MaterialPageRoute(
              builder: (_) => HelpScreen(guideId: contextHelpFor(tab.label, owner: s.can('dashboard.owner'), developerOnly: isDeveloperOnly(s.can))),
            )),
          ),
          Padding(
            padding: const EdgeInsets.only(right: 4),
            child: Center(
              child: Text(
                s.user!.fullName.split(' ').first,
                style: const TextStyle(fontSize: 12, color: Colors.white54),
              ),
            ),
          ),
          const MoreMenu(),
        ],
      ),
      body: Column(
        children: [
          const OfflineBanner(),
          TutorialBanner(
            key: ValueKey('tour-${s.user!.id}'),
            userId: s.user!.id,
            tutorialId: isDeveloperOnly(s.can)
                ? 'developer-first-look'
                : (!s.can('dashboard.owner') && !s.can('tasks.assign') && s.can('production.update_own') ? 'employee-first-task' : 'first-login'),
          ),
          Expanded(
            child: KeyedSubtree(key: ValueKey(tab.label), child: tab.builder()),
          ),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: [
          for (final t in tabs)
            NavigationDestination(
              icon: t.label == 'Alerts' && s.unread > 0
                  ? Badge(label: Text('${s.unread}'), child: Icon(t.icon))
                  : Icon(t.icon),
              label: t.label,
            ),
        ],
      ),
    );
  }
}

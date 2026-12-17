import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/models/models.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import '../orders/order_board_screen.dart';
import '../worker/availability_card.dart';
import '../worker/task_card.dart';

/// v4.3 "My Work": the ONE screen an employee needs during a shift.
/// Tasks are grouped by PRIORITY (urgent first, then high, normal, low); inside a priority the nearest delivery date comes first.
/// The first open task is shown as "Do this next" so nobody has to hunt. Every task card already has the big actions
/// (start / update / issue / complete); an update shows an UNDO bar for 60 seconds.
class MyWorkScreen extends StatelessWidget {
  const MyWorkScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<List<TaskItem>>(
      load: () => app.loadMyTasks(),
      builder: (context, tasks, refresh) {
        final sorted = sortByPriority(tasks);
        final open = sorted.where((t) => t.status != 'completed' && t.status != 'cancelled').toList();
        final next = open.where((t) => t.canStart || t.status == 'in_progress').firstOrNull;
        return RefreshIndicator(
          onRefresh: refresh,
          child: ListView(
            padding: const EdgeInsets.all(14),
            children: [
              const AvailabilityCard(),
              const SizedBox(height: 6),
              Row(children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const OrderBoardScreen())),
                    icon: const Icon(Icons.search),
                    label: const Text('Find an order or part'),
                  ),
                ),
              ]),
              const SizedBox(height: 12),
              if (open.isEmpty)
                const SizedBox(height: 260, child: EmptyState('Nothing assigned to you right now. Check Upcoming to reserve your next order.', icon: Icons.task_alt)),
              if (next != null) ...[
                const _Heading('DO THIS NEXT', Palette.amber),
                Padding(padding: const EdgeInsets.only(bottom: 14), child: TaskCard(task: next)),
              ],
              for (final p in const [1, 2, 3, 4]) ..._group(open.where((t) => t.priority == p && t.id != next?.id).toList(), p),
            ],
          ),
        );
      },
    );
  }

  List<Widget> _group(List<TaskItem> items, int priority) {
    if (items.isEmpty) return const [];
    return [
      _Heading('${priorityLabel(priority)} PRIORITY  (${items.length})', priorityColor(priority)),
      for (final t in items) Padding(padding: const EdgeInsets.only(bottom: 12), child: TaskCard(task: t)),
    ];
  }
}

class _Heading extends StatelessWidget {
  const _Heading(this.text, this.color);
  final String text;
  final Color color;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(top: 4, bottom: 8),
        child: Row(children: [
          Container(width: 6, height: 16, decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(3))),
          const SizedBox(width: 8),
          Text(text, style: TextStyle(color: color, fontWeight: FontWeight.w900, letterSpacing: 1, fontSize: 12)),
        ]),
      );
}

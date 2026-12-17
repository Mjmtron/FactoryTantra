import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../core/models/models.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

IconData _icon(String kind) {
  switch (kind) {
    case 'task_assigned':
    case 'task_ready':
      return Icons.assignment_ind;
    case 'task_completed':
    case 'order_completed':
      return Icons.check_circle;
    case 'task_blocked':
    case 'issue_reported':
      return Icons.block;
    case 'low_stock':
    case 'material_shortage':
      return Icons.inventory_2;
    case 'machine_fault':
      return Icons.build_circle;
    case 'deadline_near':
    case 'order_delayed':
    case 'delivery_changed':
      return Icons.alarm;
    case 'achievement':
    case 'bonus_xp':
      return Icons.emoji_events;
    case 'tasks_released':
      return Icons.assignment_return;
    default:
      return Icons.chat_bubble_outline;
  }
}

class NotificationsScreen extends StatelessWidget {
  const NotificationsScreen({super.key});

  Future<void> _compose(BuildContext context) async {
    final app = context.read<AppState>();
    final title = TextEditingController();
    final body = TextEditingController();
    String target = 'employee';
    String kind = 'message';
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: const Text('Send a message'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                DropdownButtonFormField<String>(
                  initialValue: target,
                  decoration: const InputDecoration(labelText: 'To'),
                  items: const [
                    DropdownMenuItem(value: 'employee', child: Text('All employees')),
                    DropdownMenuItem(value: 'admin', child: Text('All administrators')),
                  ],
                  onChanged: (v) => set(() => target = v ?? 'employee'),
                ),
                const SizedBox(height: 8),
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'message', label: Text('Message')),
                    ButtonSegment(value: 'update_request', label: Text('Request update')),
                  ],
                  selected: {kind},
                  onSelectionChanged: (v) => set(() => kind = v.first),
                ),
                const SizedBox(height: 10),
                Field('Title', title),
                Field('Details (optional)', body, lines: 3),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Send')),
          ],
        ),
      ),
    );
    if (ok == true && context.mounted && title.text.trim().isNotEmpty) {
      await runGuarded(context, () async {
        await app.api.post('/notifications/send', {
          'title': title.text.trim(),
          'body': body.text.trim(),
          'role': target,
          'kind': kind,
        });
      }, success: 'Sent');
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      backgroundColor: Colors.transparent,
      floatingActionButton: app.can('notifications.send')
          ? FloatingActionButton.extended(
              onPressed: () => _compose(context),
              icon: const Icon(Icons.send),
              label: const Text('MESSAGE'),
            )
          : null,
      body: AsyncView<List<NotificationItem>>(
        load: () async {
          final list = mapList(await app.api.get('/notifications', query: {'limit': 200}), NotificationItem.fromJson);
          if (list.isNotEmpty) {
            await app.settings.setLastNotificationId(list.map((e) => e.id).reduce((a, b) => a > b ? a : b));
          }
          return list;
        },
        builder: (context, items, refresh) {
          if (items.isEmpty) return const EmptyState('No notifications yet.', icon: Icons.notifications_none);
          return ListView.separated(
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 90),
            itemCount: items.length + 1,
            separatorBuilder: (_, __) => const SizedBox(height: 8),
            itemBuilder: (context, i) {
              if (i == 0) {
                return Align(
                  alignment: Alignment.centerRight,
                  child: TextButton.icon(
                    icon: const Icon(Icons.done_all),
                    label: const Text('Mark all read'),
                    onPressed: () async {
                      await runGuarded(context, () async {
                        await app.api.post('/notifications/read-all');
                        await app.refreshUnread();
                        await refresh();
                      });
                    },
                  ),
                );
              }
              final n = items[i - 1];
              return Card(
                child: ListTile(
                  leading: Icon(_icon(n.kind), color: n.isRead ? Palette.muted : Palette.amber),
                  title: Text(n.title, style: TextStyle(fontWeight: n.isRead ? FontWeight.w500 : FontWeight.w800)),
                  subtitle: Text(
                    [
                      if (n.body.isNotEmpty) n.body,
                      if (n.createdAt != null) DateFormat('d MMM HH:mm').format(n.createdAt!.toLocal()),
                    ].join('\n'),
                  ),
                  isThreeLine: n.body.isNotEmpty,
                  onTap: n.isRead
                      ? null
                      : () async {
                          await runGuarded(context, () async {
                            await app.api.post('/notifications/${n.id}/read');
                            await app.refreshUnread();
                            await refresh();
                          });
                        },
                ),
              );
            },
          );
        },
      ),
    );
  }
}

import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../core/models/models.dart';
import '../../core/util/json_util.dart';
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
                DropdownButtonFormField<String>(isExpanded: true, 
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
        builder: (context, items, refresh) => _NotificationList(items: items, refresh: refresh),
      ),
    );
  }
}


/// My notifications with multi-select (V4.2): long-press or press SELECT, tick several, then mark read / unread / delete in one go.
/// Only my own copies are touched on the server; deleting never touches the order, task or message the notification was about.
class _NotificationList extends StatefulWidget {
  const _NotificationList({required this.items, required this.refresh});
  final List<NotificationItem> items;
  final Future<void> Function() refresh;

  @override
  State<_NotificationList> createState() => _NotificationListState();
}

class _NotificationListState extends State<_NotificationList> {
  final Set<int> _selected = <int>{};
  bool _selecting = false;

  @override
  void didUpdateWidget(covariant _NotificationList oldWidget) {
    super.didUpdateWidget(oldWidget);
    final ids = widget.items.map((e) => e.id).toSet();
    _selected.removeWhere((id) => !ids.contains(id));
  }

  void _toggle(int id) {
    setState(() {
      if (!_selected.remove(id)) _selected.add(id);
    });
  }

  void _stopSelecting() {
    setState(() {
      _selecting = false;
      _selected.clear();
    });
  }

  Future<void> _bulk(String action) async {
    final app = context.read<AppState>();
    final ids = _selected.toList();
    if (ids.isEmpty) return;
    if (action == 'delete') {
      final sure = await confirmDialog(context, 'Delete ${ids.length} notification(s)?',
          'Only your own copies are deleted. Orders, tasks and messages are not touched.', ok: 'Delete');
      if (!sure || !mounted) return;
    }
    final ok = await runGuarded(context, () async {
      await app.api.post('/notifications/bulk', {'action': action, 'ids': ids});
      await app.refreshUnread();
      await widget.refresh();
    }, success: action == 'delete' ? 'Deleted' : (action == 'read' ? 'Marked read' : 'Marked unread'));
    if (ok && mounted) _stopSelecting();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    final items = widget.items;
    final refresh = widget.refresh;

    Widget header() {
      if (_selecting) {
        return Padding(
          padding: const EdgeInsets.only(bottom: 4),
          child: Wrap(
            alignment: WrapAlignment.end,
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: 4,
            children: [
              Text('${_selected.length} selected', style: const TextStyle(fontWeight: FontWeight.w700)),
              TextButton(
                onPressed: () => setState(() {
                  if (_selected.length == items.length) {
                    _selected.clear();
                  } else {
                    _selected.addAll(items.map((e) => e.id));
                  }
                }),
                child: Text(_selected.length == items.length ? 'None' : 'All'),
              ),
              TextButton.icon(icon: const Icon(Icons.done, size: 18), label: const Text('Read'), onPressed: _selected.isEmpty ? null : () => _bulk('read')),
              TextButton.icon(icon: const Icon(Icons.mark_email_unread_outlined, size: 18), label: const Text('Unread'), onPressed: _selected.isEmpty ? null : () => _bulk('unread')),
              TextButton.icon(icon: const Icon(Icons.delete_outline, size: 18), label: const Text('Delete'), onPressed: _selected.isEmpty ? null : () => _bulk('delete')),
              TextButton(onPressed: _stopSelecting, child: const Text('Cancel')),
            ],
          ),
        );
      }
      return Padding(
        padding: const EdgeInsets.only(bottom: 4),
        child: Wrap(
          alignment: WrapAlignment.end,
          spacing: 4,
          children: [
            if (app.can('notifications.send'))
              TextButton.icon(
                icon: const Icon(Icons.outbox),
                label: const Text('Sent'),
                onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const SentMessagesScreen())),
              ),
            if (items.isNotEmpty)
              TextButton.icon(
                icon: const Icon(Icons.checklist),
                label: const Text('Select'),
                onPressed: () => setState(() => _selecting = true),
              ),
            if (items.any((e) => e.isRead))
              TextButton.icon(
                icon: const Icon(Icons.delete_sweep_outlined),
                label: const Text('Clear read'),
                onPressed: () async {
                  if (!await confirmDialog(context, 'Clear read notifications?', 'Only your own read notifications are deleted.', ok: 'Clear')) return;
                  if (!context.mounted) return;
                  await runGuarded(context, () async {
                    await app.api.post('/notifications/clear', {'read_only': true});
                    await app.refreshUnread();
                    await refresh();
                  }, success: 'Cleared');
                },
              ),
            if (items.any((e) => !e.isRead))
              TextButton.icon(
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
          ],
        ),
      );
    }

    if (items.isEmpty) {
      return ListView(
        padding: const EdgeInsets.fromLTRB(12, 8, 12, 90),
        children: [header(), const SizedBox(height: 240, child: EmptyState('No notifications yet.', icon: Icons.notifications_none))],
      );
    }
    return ListView.separated(
      padding: const EdgeInsets.fromLTRB(12, 8, 12, 90),
      itemCount: items.length + 1,
      separatorBuilder: (_, __) => const SizedBox(height: 8),
      itemBuilder: (context, i) {
        if (i == 0) return header();
        final n = items[i - 1];
        final picked = _selected.contains(n.id);
        return Card(
          shape: picked ? RoundedRectangleBorder(borderRadius: BorderRadius.circular(12), side: const BorderSide(color: Palette.amber, width: 2)) : null,
          child: ListTile(
            leading: _selecting
                ? Checkbox(value: picked, onChanged: (_) => _toggle(n.id))
                : Icon(_icon(n.kind), color: n.isRead ? Palette.muted : Palette.amber),
            title: Text(n.title, maxLines: 2, overflow: TextOverflow.ellipsis,
                style: TextStyle(fontWeight: n.isRead ? FontWeight.w500 : FontWeight.w800)),
            subtitle: Text(
              [
                if (n.body.isNotEmpty) n.body,
                if (n.createdAt != null) DateFormat('d MMM HH:mm').format(n.createdAt!.toLocal()) + (n.edited ? '  (edited)' : ''),
              ].join('\n'),
            ),
            trailing: _selecting
                ? null
                : IconButton(
                    tooltip: 'Delete',
                    icon: const Icon(Icons.delete_outline, size: 20),
                    onPressed: () async {
                      await runGuarded(context, () async {
                        await app.api.delete('/notifications/${n.id}');
                        await app.refreshUnread();
                        await refresh();
                      });
                    },
                  ),
            isThreeLine: n.body.isNotEmpty,
            onLongPress: _selecting
                ? null
                : () => setState(() {
                      _selecting = true;
                      _selected.add(n.id);
                    }),
            onTap: _selecting
                ? () => _toggle(n.id)
                : (n.isRead
                    ? null
                    : () async {
                        await runGuarded(context, () async {
                          await app.api.post('/notifications/${n.id}/read');
                          await app.refreshUnread();
                          await refresh();
                        });
                      }),
          ),
        );
      },
    );
  }
}


/// Messages I sent: edit the text for everybody, or unsend (removes it from every inbox).
class SentMessagesScreen extends StatelessWidget {
  const SentMessagesScreen({super.key});

  Future<void> _edit(BuildContext context, Map<String, dynamic> m, Future<void> Function() refresh) async {
    final app = context.read<AppState>();
    final title = TextEditingController(text: asStr(m['title']));
    final body = TextEditingController(text: asStr(m['body']));
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Edit message'),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            const Text('Everyone who received it sees the new text and an "edited" mark.', style: TextStyle(fontSize: 12)),
            const SizedBox(height: 10),
            Field('Title', title),
            Field('Details', body, lines: 3),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Save')),
        ],
      ),
    );
    if (ok != true || !context.mounted || title.text.trim().isEmpty) return;
    await runGuarded(context, () async {
      await app.api.patch('/notifications/sent/${m['message_id']}', {'title': title.text.trim(), 'body': body.text.trim()});
      await refresh();
    }, success: 'Message updated');
  }

  Future<void> _unsend(BuildContext context, Map<String, dynamic> m, Future<void> Function() refresh) async {
    final app = context.read<AppState>();
    if (!await confirmDialog(context, 'Unsend message?', 'It disappears from the inbox of all ${asInt(m['recipients'])} recipients.', ok: 'Unsend')) return;
    if (!context.mounted) return;
    await runGuarded(context, () async {
      await app.api.delete('/notifications/sent/${m['message_id']}');
      await refresh();
    }, success: 'Message unsent');
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('Sent messages')),
      body: AsyncView<List<Map<String, dynamic>>>(
        load: () async => asMapList(await app.api.get('/notifications/sent')),
        builder: (context, items, refresh) {
          if (items.isEmpty) return const EmptyState('You have not sent any messages yet.', icon: Icons.outbox);
          return ListView.separated(
            padding: const EdgeInsets.all(12),
            itemCount: items.length,
            separatorBuilder: (_, __) => const SizedBox(height: 8),
            itemBuilder: (context, i) {
              final m = items[i];
              final when = asDate(m['created_at']);
              return Card(
                child: ListTile(
                  title: Text(asStr(m['title']), maxLines: 2, overflow: TextOverflow.ellipsis),
                  subtitle: Text(
                    [
                      if (asStr(m['body']).isNotEmpty) asStr(m['body']),
                      '${asInt(m['recipients'])} recipients | ${asInt(m['read_by'])} read'
                          '${when != null ? ' | ${DateFormat('d MMM HH:mm').format(when.toLocal())}' : ''}'
                          '${m['edited_at'] != null ? ' | edited' : ''}',
                    ].join('\n'),
                    maxLines: 4,
                    overflow: TextOverflow.ellipsis,
                  ),
                  isThreeLine: asStr(m['body']).isNotEmpty,
                  trailing: PopupMenuButton<String>(
                    onSelected: (v) => v == 'edit' ? _edit(context, m, refresh) : _unsend(context, m, refresh),
                    itemBuilder: (_) => const [
                      PopupMenuItem(value: 'edit', child: Text('Edit')),
                      PopupMenuItem(value: 'unsend', child: Text('Unsend')),
                    ],
                  ),
                ),
              );
            },
          );
        },
      ),
    );
  }
}

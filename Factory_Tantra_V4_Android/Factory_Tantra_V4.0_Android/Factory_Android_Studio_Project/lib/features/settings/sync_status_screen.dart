import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/connection_state.dart';
import '../../core/sync/queued_op.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Offline queue transparency: what is waiting, what the server refused (conflicts), and a manual Sync now.
class SyncStatusScreen extends StatefulWidget {
  const SyncStatusScreen({super.key});
  @override
  State<SyncStatusScreen> createState() => _SyncStatusScreenState();
}

class _SyncStatusScreenState extends State<SyncStatusScreen> {
  Future<(List<QueuedOp>, List<QueuedOp>)> _load(AppState a) async =>
      (await a.store.pendingOps(), await a.sync.conflicts());

  String _describe(QueuedOp o) {
    switch (o.type) {
      case 'progress':
        return 'Progress: ${o.data['completed']} done, ${o.data['rejected'] ?? 0} rejected';
      case 'start':
        return 'Start task';
      default:
        return 'Issue report: ${o.data['description'] ?? ''}';
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('Sync status')),
      body: FutureBuilder<(List<QueuedOp>, List<QueuedOp>)>(
        key: ValueKey('${app.pending}-${app.conflicts}-${app.tick}'),
        future: _load(app),
        builder: (context, snap) {
          if (!snap.hasData) return const Center(child: CircularProgressIndicator());
          final (pending, conflicts) = snap.data!;
          return ListView(
            padding: const EdgeInsets.all(14),
            children: [
              SectionCard(
                child: Row(
                  children: [
                    Icon(
                      switch (app.connState) {
                        ConnState.connected => Icons.wifi,
                        ConnState.reconnecting => Icons.sync_problem,
                        ConnState.deviceOffline => Icons.wifi_off,
                        ConnState.serverUnavailable => Icons.cloud_off,
                      },
                      color: app.connState == ConnState.connected
                          ? Palette.green
                          : app.connState == ConnState.reconnecting
                              ? Palette.amber
                              : Palette.red,
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(connStateLabel(app.connState), style: const TextStyle(fontWeight: FontWeight.w800)),
                          Text(connStateExplain(app.connState), style: const TextStyle(fontSize: 12, color: Palette.muted)),
                          const SizedBox(height: 4),
                          Text(
                            'Last connection to the factory server: ${sinceText(app.lastServerOk, DateTime.now())}\n'
                            'Waiting to sync: ${pending.length}   |   Failed: ${conflicts.length}',
                            style: const TextStyle(fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                    FilledButton(
                      onPressed: () async {
                        final r = await app.flushNow();
                        if (context.mounted) {
                          toast(
                            context,
                            r.offline ? 'Still offline' : 'Synced ${r.applied + r.duplicates}, rejected ${r.rejected}',
                          );
                        }
                      },
                      child: const Text('SYNC NOW'),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 14),
              SectionCard(
                title: 'Waiting to sync (${pending.length})',
                child: pending.isEmpty
                    ? const Text('Everything is synced.', style: TextStyle(color: Palette.muted))
                    : Column(
                        children: [
                          for (final o in pending)
                            ListTile(
                              dense: true,
                              contentPadding: EdgeInsets.zero,
                              leading: const Icon(Icons.cloud_upload_outlined, color: Palette.amber),
                              title: Text(_describe(o)),
                              subtitle: Text(
                                'Task #${o.taskId} | ${o.createdAt.toLocal().toString().substring(0, 16)}',
                              ),
                            ),
                        ],
                      ),
              ),
              const SizedBox(height: 14),
              SectionCard(
                title: 'Rejected by the server (${conflicts.length})',
                child: conflicts.isEmpty
                    ? const Text('No conflicts.', style: TextStyle(color: Palette.muted))
                    : Column(
                        children: [
                          for (final o in conflicts)
                            ListTile(
                              dense: true,
                              contentPadding: EdgeInsets.zero,
                              leading: const Icon(Icons.error_outline, color: Palette.red),
                              title: Text(_describe(o)),
                              subtitle: Text(o.reason, style: const TextStyle(color: Palette.orange)),
                              trailing: IconButton(
                                icon: const Icon(Icons.close),
                                tooltip: 'Dismiss',
                                onPressed: () async {
                                  await app.sync.dismissConflict(o.clientOpId);
                                  await app.refreshUnread();
                                  if (mounted) setState(() {});
                                },
                              ),
                            ),
                          const Padding(
                            padding: EdgeInsets.only(top: 8),
                            child: Text(
                              'These changes conflict with what happened on the server meanwhile (for example the task was reassigned or already complete). Check the task and enter it again if needed.',
                              style: TextStyle(fontSize: 12, color: Palette.muted),
                            ),
                          ),
                        ],
                      ),
              ),
            ],
          );
        },
      ),
    );
  }
}

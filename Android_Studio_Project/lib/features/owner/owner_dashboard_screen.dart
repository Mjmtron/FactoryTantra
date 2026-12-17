import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Remote factory monitoring for the owner. Reloads automatically when the server pushes a change.
class OwnerDashboardScreen extends StatefulWidget {
  const OwnerDashboardScreen({super.key});
  @override
  State<OwnerDashboardScreen> createState() => _OwnerDashboardScreenState();
}

class _OwnerDashboardScreenState extends State<OwnerDashboardScreen> {
  String _by = 'stage';
  static const _views = {
    'stage': 'Stages',
    'order': 'Orders',
    'company': 'Companies',
    'suborder': 'Suborders',
    'component': 'Components',
    'employee': 'Employees',
    'department': 'Departments',
  };

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<Map<String, dynamic>>(
      load: () async => (await app.api.get('/dashboard/owner')) as Map<String, dynamic>,
      builder: (context, d, refresh) {
        final inv = Map<String, dynamic>.from(d['inventory'] as Map);
        final delayed = asMapList(d['delayed_orders']);
        final machines = Map<String, dynamic>.from(d['machines'] as Map);
        return ListView(
          padding: const EdgeInsets.all(14),
          children: [
            GridView.count(
              crossAxisCount: 2,
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              mainAxisSpacing: 10,
              crossAxisSpacing: 10,
              childAspectRatio: 2.1,
              children: [
                StatTile(label: 'Active orders', value: '${asInt(d['active_orders'])}', icon: Icons.receipt_long),
                StatTile(
                  label: 'Total components',
                  value: '${asInt(d['total_components'])}',
                  color: Colors.white,
                  icon: Icons.category,
                ),
                StatTile(
                  label: 'In production',
                  value: '${asInt(d['components_in_production'])}',
                  color: Palette.teal,
                  icon: Icons.precision_manufacturing,
                ),
                StatTile(
                  label: 'Completed',
                  value: '${asInt(d['completed_components'])}',
                  color: Palette.green,
                  icon: Icons.check_circle,
                ),
                StatTile(
                  label: 'Pending',
                  value: '${asInt(d['pending_components'])}',
                  color: Palette.muted,
                  icon: Icons.hourglass_empty,
                ),
                StatTile(
                  label: 'Delayed orders',
                  value: '${delayed.length}',
                  color: delayed.isEmpty ? Palette.green : Palette.red,
                  icon: Icons.warning_amber,
                ),
              ],
            ),
            const SizedBox(height: 14),
            if (delayed.isNotEmpty)
              SectionCard(
                title: 'Delayed orders',
                child: Column(
                  children: [
                    for (final o in delayed)
                      ListTile(
                        dense: true,
                        contentPadding: EdgeInsets.zero,
                        leading: const Icon(Icons.alarm, color: Palette.red),
                        title: Text('${asStr(o['order_number'])} - ${asStr(o['company'])}'),
                        subtitle: Text('${asInt(o['days_late'])} day(s) late'),
                      ),
                  ],
                ),
              ),
            const SizedBox(height: 14),
            SectionCard(
              title: 'Production progress',
              trailing: DropdownButton<String>(
                value: _by,
                underline: const SizedBox.shrink(),
                items: [for (final e in _views.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
                onChanged: (v) => setState(() => _by = v ?? 'stage'),
              ),
              child: _Breakdown(by: _by),
            ),
            const SizedBox(height: 14),
            SectionCard(
              title: 'Inventory',
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '${asInt(inv['items'])} items tracked  |  ${asInt(inv['low_stock_count'])} below minimum',
                    style: TextStyle(color: asInt(inv['low_stock_count']) > 0 ? Palette.orange : Palette.green),
                  ),
                  for (final s in asMapList(inv['shortages']))
                    ListTile(
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      leading: const Icon(Icons.inventory, color: Palette.orange),
                      title: Text(asStr(s['name'])),
                      subtitle: Text(
                        'Available ${asNum(s['available'])} ${asStr(s['unit'])} (minimum ${asNum(s['min_stock'])})',
                      ),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 14),
            SectionCard(
              title: 'Machines',
              child: Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  for (final e in machines.entries) Chip(label: Text('${statusLabel(e.key)}: ${e.value}')),
                  if (machines.isEmpty) const Text('No machines registered', style: TextStyle(color: Palette.muted)),
                ],
              ),
            ),
            const SizedBox(height: 14),
            SectionCard(
              title: 'Employee activity today',
              child: Column(
                children: [
                  for (final e in asMapList(d['employee_activity_today']))
                    ListTile(
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      leading: const CircleAvatar(radius: 14, child: Icon(Icons.person, size: 16)),
                      title: Text(asStr(e['name'])),
                      subtitle: Text('Completed ${asInt(e['completed'])}  |  Rejected ${asInt(e['rejected'])}'),
                      trailing: Text(
                        e['last_update'] == null
                            ? ''
                            : DateFormat('HH:mm').format(DateTime.parse(e['last_update'].toString()).toLocal()),
                      ),
                    ),
                  if (asMapList(d['employee_activity_today']).isEmpty)
                    const Text('No production recorded yet today', style: TextStyle(color: Palette.muted)),
                ],
              ),
            ),
            const SizedBox(height: 14),
            SectionCard(
              title: 'Department performance today',
              child: Column(
                children: [
                  for (final p in asMapList(d['department_performance_today']))
                    ListTile(
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      title: Text(asStr(p['department'])),
                      trailing: Text('${asInt(p['completed'])} done / ${asInt(p['rejected'])} rej'),
                    ),
                  if (asMapList(d['department_performance_today']).isEmpty)
                    const Text('No data yet today', style: TextStyle(color: Palette.muted)),
                ],
              ),
            ),
          ],
        );
      },
    );
  }
}

class _Breakdown extends StatelessWidget {
  const _Breakdown({required this.by});
  final String by;

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<List<Map<String, dynamic>>>(
      key: ValueKey(by),
      load: () async => asMapList(await app.api.get('/dashboard/progress', query: {'by': by})),
      builder: (context, rows, _) {
        if (rows.isEmpty) return const Text('Nothing to show yet', style: TextStyle(color: Palette.muted));
        return Column(
          children: [
            for (final r in rows.take(30))
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            asStr(r['label'] ?? r['stage'] ?? r['name'] ?? r['department']),
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                        Text('${asNum(r['progress_pct'])}%', style: const TextStyle(fontWeight: FontWeight.w800)),
                      ],
                    ),
                    const SizedBox(height: 4),
                    GameBar(value: asDouble(r['progress_pct']) / 100, height: 8),
                  ],
                ),
              ),
          ],
        );
      },
    );
  }
}

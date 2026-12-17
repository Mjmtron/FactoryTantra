import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/network/api_exception.dart';
import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// v4.3 Upcoming orders: reserve a whole ORDER (a stage of it) before the previous stage hands it over. Claims are per order, never
/// per part; they do not start or lock anything, they tell the team and the assignment who is ready. Several people of a department
/// may claim the same order; everybody sees who did. Shows only stages that match your job title / department and your preferences.
class UpcomingOrdersScreen extends StatelessWidget {
  const UpcomingOrdersScreen({super.key});

  Future<void> _claim(BuildContext context, Map<String, dynamic> o, Future<void> Function() refresh) async {
    final app = context.read<AppState>();
    final messenger = ScaffoldMessenger.of(context);
    try {
      await app.api.post('/orders/${asInt(o['order_id'])}/claim', {'process_id': asInt(o['process_id'])});
      messenger.showSnackBar(SnackBar(content: Text('You reserved ${asStr(o['stage'])} for order ${asStr(o['order_number'])}'), behavior: SnackBarBehavior.floating));
      await refresh();
    } on ApiException catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(e.message), backgroundColor: Palette.red, behavior: SnackBarBehavior.floating));
    }
  }

  Future<void> _release(BuildContext context, Map<String, dynamic> o, Future<void> Function() refresh) async {
    final app = context.read<AppState>();
    final messenger = ScaffoldMessenger.of(context);
    final mine = asMapList(o['claimed_by']).where((c) => asInt(c['user_id']) == app.user!.id).firstOrNull;
    if (mine == null) return;
    try {
      await app.api.delete('/order-claims/${asInt(mine['claim_id'])}');
      messenger.showSnackBar(const SnackBar(content: Text('Reservation released'), behavior: SnackBarBehavior.floating));
      await refresh();
    } on ApiException catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(e.message), backgroundColor: Palette.red, behavior: SnackBarBehavior.floating));
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<List<Map<String, dynamic>>>(
      load: () async => asMapList(await app.api.get('/orders/upcoming')),
      builder: (context, rows, refresh) => RefreshIndicator(
        onRefresh: refresh,
        child: rows.isEmpty
            ? ListView(children: const [SizedBox(height: 260, child: EmptyState('No upcoming orders for your stages right now.', icon: Icons.event_available))])
            : ListView(
                padding: const EdgeInsets.all(14),
                children: [
                  const Padding(
                    padding: EdgeInsets.only(bottom: 10),
                    child: Text('Reserve the next order for your stage. Nothing starts until the previous stage hands it over.', style: TextStyle(color: Palette.muted, fontSize: 12)),
                  ),
                  for (final o in rows) _card(context, o, refresh),
                ],
              ),
      ),
    );
  }

  Widget _card(BuildContext context, Map<String, dynamic> o, Future<void> Function() refresh) {
    final mine = o['claimed_by_me'] == true;
    final claimers = asMapList(o['claimed_by']);
    final depts = (o['departments'] is List) ? (o['departments'] as List).map((e) => e.toString()).join(', ') : '';
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: SectionCard(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(child: Text('Order ${asStr(o['order_number'])}', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900))),
            PriorityChip(asInt(o['priority'], 4)),
          ]),
          Text(asStr(o['company']), style: const TextStyle(color: Palette.muted)),
          const SizedBox(height: 8),
          Text('${asStr(o['stage']).toUpperCase()}${depts.isEmpty ? '' : '  -  $depts'}', style: const TextStyle(fontWeight: FontWeight.w800, color: Palette.teal)),
          const SizedBox(height: 4),
          Text('Delivery: ${asStr(o['delivery_date'], 'not set')}    ${asInt(o['parts'])} parts    ${asInt(o['pending_pieces'])} pieces', style: const TextStyle(fontSize: 13)),
          if (asStr(o['waiting_for']).isNotEmpty)
            Padding(padding: const EdgeInsets.only(top: 4), child: Text('Waiting for: ${asStr(o['waiting_for'])}', style: const TextStyle(color: Palette.muted, fontSize: 12))),
          const SizedBox(height: 8),
          Text(claimers.isEmpty ? 'Nobody has reserved this yet' : 'Reserved by: ${claimers.map((c) => asStr(c['name'])).join(', ')}',
              style: TextStyle(color: claimers.isEmpty ? Palette.muted : Palette.amber, fontSize: 12, fontWeight: FontWeight.w700)),
          const SizedBox(height: 10),
          SizedBox(
            width: double.infinity,
            child: mine
                ? OutlinedButton.icon(onPressed: () => _release(context, o, refresh), icon: const Icon(Icons.undo), label: const Text('RELEASE MY RESERVATION'))
                : FilledButton.icon(onPressed: () => _claim(context, o, refresh), icon: const Icon(Icons.bookmark_add_outlined), label: const Text('RESERVE THIS ORDER')),
          ),
        ]),
      ),
    );
  }
}

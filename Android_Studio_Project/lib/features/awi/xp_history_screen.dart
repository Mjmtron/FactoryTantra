import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v23/awi_rules.dart';
import '../../core/v23/v23_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import 'pending_order_xp_card.dart';

/// Where XP came from and why. Shows Earned / Pending / Bonus and every ledger movement with its reason.
/// [userId] null = my own history; managers can open someone else's.
class XpHistoryScreen extends StatelessWidget {
  const XpHistoryScreen({super.key, this.userId});
  final int? userId;

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: Text(userId == null ? 'My XP' : 'XP history')),
      body: AsyncView<Map<String, dynamic>>(
        load: () => userId == null ? app.api.myXp() : app.api.userXp(userId!),
        builder: (context, data, refresh) {
          if (data['enabled'] == false) {
            return const EmptyState('The owner account does not earn XP.', icon: Icons.bolt);
          }
          final b = Map<String, dynamic>.from(data['balances'] as Map? ?? {});
          final history = asMapList(data['history']);
          return ListView(
            padding: const EdgeInsets.all(12),
            children: [
              StatGrid(children: [
                StatTile(label: 'Earned XP', value: '${asInt(b['earned'])}', color: Palette.green, icon: Icons.verified),
                StatTile(label: 'Pending XP', value: '${asInt(b['pending'])}', color: Palette.orange, icon: Icons.hourglass_top),
                StatTile(label: 'Bonus XP', value: '${asInt(b['bonus'])}', color: Palette.amber, icon: Icons.card_giftcard),
                StatTile(label: 'Counts toward level', value: '${asInt(b['total'])}', color: Palette.teal, icon: Icons.trending_up),
              ]),
              const SizedBox(height: 8),
              if (userId == null) const PendingOrderXpCard(),
              const Padding(
                padding: EdgeInsets.symmetric(horizontal: 4, vertical: 6),
                child: Text(
                  'Pending XP is waiting for a quality check and moves to Earned once it is verified. '
                  'Corrections never hide earlier entries: every change is listed below with its reason.',
                  style: TextStyle(color: Palette.muted, fontSize: 12),
                ),
              ),
              if (history.isEmpty) const SizedBox(height: 200, child: EmptyState('No XP movements yet.', icon: Icons.bolt)),
              for (final h in history) _row(h),
            ],
          );
        },
      ),
    );
  }

  Widget _row(Map<String, dynamic> h) {
    final amount = asInt(h['amount']);
    final color = amount < 0 ? Palette.red : (asStr(h['bucket']) == 'pending' ? Palette.orange : Palette.green);
    final reason = asStr(h['reason']);
    final when = asDate(h['created_at'])?.toLocal();
    return Card(
      child: ListTile(
        leading: CircleAvatar(
          backgroundColor: color.withOpacity(0.16),
          child: Text(signed(amount), style: TextStyle(color: color, fontWeight: FontWeight.w900, fontSize: 12)),
        ),
        title: Text('${xpKindLabel(asStr(h['kind']))} - ${xpBucketLabel(asStr(h['bucket']))}'),
        subtitle: Text([
          if (reason.isNotEmpty) reason,
          if (when != null) '${when.day}/${when.month}/${when.year} ${when.hour.toString().padLeft(2, '0')}:${when.minute.toString().padLeft(2, '0')}',
        ].join('\n')),
        isThreeLine: reason.isNotEmpty,
      ),
    );
  }
}

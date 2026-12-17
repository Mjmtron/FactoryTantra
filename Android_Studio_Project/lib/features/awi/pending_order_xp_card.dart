import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';

/// V4.2: what I have coming from orders that are not finished yet (GET /xp/pending): XP carried over from an earlier order
/// state, plus an ESTIMATE per stage I worked on. Stage XP is paid once, when every part has finished that stage, and it is split
/// between everybody who worked on it. It never blocks the screen: if the server cannot answer, nothing is shown.
class PendingOrderXpCard extends StatefulWidget {
  const PendingOrderXpCard({super.key});

  @override
  State<PendingOrderXpCard> createState() => _PendingOrderXpCardState();
}

class _PendingOrderXpCardState extends State<PendingOrderXpCard> {
  late final Future<Map<String, dynamic>?> _future;

  @override
  void initState() {
    super.initState();
    final app = context.read<AppState>();
    _future = _load(app);
  }

  Future<Map<String, dynamic>?> _load(AppState app) async {
    try {
      final r = await app.api.get('/xp/pending');
      if (r is Map) return Map<String, dynamic>.from(r);
    } catch (_) {
      // Optional card: ignore failures (offline, older server).
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<Map<String, dynamic>?>(
      future: _future,
      builder: (context, snap) {
        final d = snap.data;
        if (d == null || d['enabled'] == false) return const SizedBox.shrink();
        final carried = asInt(d['carried_over_total']);
        final stages = asMapList(d['open_stages']);
        if (carried <= 0 && stages.isEmpty) return const SizedBox.shrink();
        return Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Row(children: [
                  Icon(Icons.hourglass_empty, size: 18, color: Palette.orange),
                  SizedBox(width: 6),
                  Text('Coming from open orders', style: TextStyle(fontWeight: FontWeight.w800)),
                ]),
                if (carried > 0)
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Text('Carried over: $carried XP (paid when the order allows it)'),
                  ),
                for (final s in stages)
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Expanded(
                          child: Text('Order ${asStr(s['order_number'])} - ${asStr(s['process'])}\n'
                              '${asInt(s['my_pieces'])} pcs by me, paid ${asStr(s['paid_when'])}',
                              style: const TextStyle(fontSize: 13)),
                        ),
                        Text('~${asInt(s['estimated_xp'])} XP', style: const TextStyle(fontWeight: FontWeight.w800, color: Palette.orange)),
                      ],
                    ),
                  ),
                const SizedBox(height: 6),
                Text(asStr(d['note']), style: const TextStyle(color: Palette.muted, fontSize: 12)),
              ],
            ),
          ),
        );
      },
    );
  }
}

import 'package:flutter/material.dart';
import 'orders_screen.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v31/v31_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import 'order_stage_screen.dart';

Color stageColor(String state) => switch (state) {
      'completed' => Palette.green,
      'in_progress' => Palette.amber,
      'on_hold' => Palette.red,
      'not_required' => Palette.muted,
      _ => Palette.teal,
    };

/// v3.1 dashboard: ONE card per company order (not hundreds of part cards). Expand a card to inspect its parts.
/// Employees can switch between everything, orders assigned to them, orders ready for their next operation and their department.
class OrderBoardScreen extends StatefulWidget {
  const OrderBoardScreen({super.key});
  @override
  State<OrderBoardScreen> createState() => _OrderBoardScreenState();
}

class _OrderBoardScreenState extends State<OrderBoardScreen> {
  String _mode = 'all';
  bool _loading = true;
  Object? _error;
  List<Map<String, dynamic>> _cards = [];
  Map<String, dynamic> _workspace = {};
  final _search = TextEditingController();

  static const _modes = {
    'all': 'All orders',
    'assigned_to_me': 'Assigned to me',
    'ready_for_my_next_operation': 'Ready for me',
    'my_department': 'My department',
  };

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final app = context.read<AppState>();
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      if (_mode == 'all') {
        final c = await app.api.orderBoard(q: _search.text.trim());
        if (!mounted) return;
        setState(() => _cards = c);
      } else {
        if (_workspace.isEmpty || _workspace['_mode'] != _mode) _workspace = await app.api.myWorkspaceOrders();
        if (!mounted) return;
        setState(() => _cards = asMapList(_workspace[_mode]));
      }
    } catch (e) {
      if (mounted) setState(() => _error = e);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(children: [
      SizedBox(
        height: 52,
        child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8), children: [
          for (final e in _modes.entries)
            Padding(
              padding: const EdgeInsets.only(right: 8),
              child: ChoiceChip(
                label: Text(e.value),
                selected: _mode == e.key,
                onSelected: (_) {
                  _workspace = {};
                  setState(() => _mode = e.key);
                  _load();
                },
              ),
            ),
        ]),
      ),
      // v4.3: the Board is the ONLY door to creating / changing orders. People with orders.write see this button; everybody else
      // can look at orders here but the server refuses any edit anyway.
      if (context.read<AppState>().can('orders.write'))
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 0, 12, 4),
          child: Align(
            alignment: Alignment.centerLeft,
            child: FilledButton.tonalIcon(
              onPressed: () => Navigator.of(context).push(MaterialPageRoute(
                builder: (_) => Scaffold(appBar: AppBar(title: const Text('Manage orders')), body: const OrdersScreen()),
              )),
              icon: const Icon(Icons.edit_note),
              label: const Text('Create or change orders'),
            ),
          ),
        ),
      if (_mode == 'all')
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 0, 12, 4),
          child: TextField(
            controller: _search,
            decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Company or order number', isDense: true),
            textInputAction: TextInputAction.search,
            onSubmitted: (_) => _load(),
          ),
        ),
      Expanded(
        child: _loading
            ? const Center(child: CircularProgressIndicator())
            : _error != null
                ? ErrorView(_error!, onRetry: _load)
                : RefreshIndicator(
                    onRefresh: _load,
                    child: _cards.isEmpty
                        ? ListView(children: const [SizedBox(height: 120), Center(child: Text('No orders here', style: TextStyle(color: Palette.muted)))])
                        : ListView.builder(
                            padding: const EdgeInsets.all(12),
                            itemCount: _cards.length,
                            itemBuilder: (_, i) => OrderCard(card: _cards[i], onChanged: _load),
                          ),
                  ),
      ),
    ]);
  }
}

class OrderCard extends StatefulWidget {
  const OrderCard({super.key, required this.card, this.onChanged});
  final Map<String, dynamic> card;
  final VoidCallback? onChanged;
  @override
  State<OrderCard> createState() => _OrderCardState();
}

class _OrderCardState extends State<OrderCard> {
  List<Map<String, dynamic>>? _parts;
  bool _loadingParts = false;

  Future<void> _loadParts() async {
    if (_parts != null || _loadingParts) return;
    setState(() => _loadingParts = true);
    try {
      final o = await context.read<AppState>().api.orderOverview(asInt(widget.card['order_id']));
      if (mounted) setState(() => _parts = asMapList(o['parts']));
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    } finally {
      if (mounted) setState(() => _loadingParts = false);
    }
  }

  Future<void> _open({int? processId}) async {
    await Navigator.of(context).push(MaterialPageRoute(
        builder: (_) => OrderStageScreen(orderId: asInt(widget.card['order_id']), initialProcessId: processId)));
    widget.onChanged?.call();
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.card;
    final stages = asMapList(c['stages']);
    final delayed = asBool(c['delayed']);
    final pct = asDouble(c['progress_pct']) / 100;
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: Theme(
        data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
        child: ExpansionTile(
          tilePadding: const EdgeInsets.fromLTRB(14, 6, 10, 6),
          onExpansionChanged: (open) {
            if (open) _loadParts();
          },
          title: Row(children: [
            Expanded(child: Text(asStr(c['company']).toUpperCase(), style: const TextStyle(fontWeight: FontWeight.w900, letterSpacing: .6))),
            if (asBool(c['urgent'])) const Icon(Icons.priority_high, color: Palette.red, size: 18),
          ]),
          subtitle: Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('Order ${asStr(c['order_number'])}  |  ${asInt(c['total_parts'])} parts',
                  style: const TextStyle(color: Palette.muted, fontSize: 12)),
              Text('Delivery: ${asStr(c['delivery_date'], 'not set')}${delayed ? '  (LATE)' : ''}',
                  style: TextStyle(fontSize: 12, color: delayed ? Palette.red : Palette.muted, fontWeight: delayed ? FontWeight.w800 : FontWeight.w400)),
              const SizedBox(height: 6),
              LinearProgressIndicator(value: pct.clamp(0, 1).toDouble(), minHeight: 6, color: Palette.green, backgroundColor: Palette.surfaceHigh),
              const SizedBox(height: 8),
              for (final s in stages)
                InkWell(
                  onTap: () => _open(processId: asInt(s['process_id'])),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(vertical: 2),
                    child: Row(children: [
                      Icon(Icons.circle, size: 9, color: stageColor(asStr(s['state']))),
                      const SizedBox(width: 8),
                      Expanded(child: Text(asStr(s['name']), style: const TextStyle(fontSize: 13))),
                      Text(asStr(s['label']), style: TextStyle(fontSize: 12, color: stageColor(asStr(s['state'])), fontWeight: FontWeight.w700)),
                    ]),
                  ),
                ),
            ]),
          ),
          children: [
            if (_loadingParts) const Padding(padding: EdgeInsets.all(12), child: CircularProgressIndicator()),
            if (_parts != null)
              for (final p in _parts!)
                ListTile(
                  dense: true,
                  title: Text('${asStr(p['part'])}  -  ${asStr(p['name'])}'),
                  subtitle: Text('Qty ${asInt(p['quantity'])}  |  ${asStr(p['inspection_status']).replaceAll('_', ' ')}',
                      style: const TextStyle(fontSize: 11, color: Palette.muted)),
                ),
            Padding(
              padding: const EdgeInsets.all(10),
              child: FilledButton.icon(onPressed: () => _open(), icon: const Icon(Icons.edit_note), label: const Text('OPEN ORDER')),
            ),
          ],
        ),
      ),
    );
  }
}

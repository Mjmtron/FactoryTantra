import 'excel_sync_screen.dart';
import 'order_structure_screen.dart';
import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../core/models/models.dart';
import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import 'component_sheet.dart';

class OrderDetailScreen extends StatelessWidget {
  const OrderDetailScreen({super.key, required this.orderId});
  final int orderId;

  Future<void> _addSuborder(BuildContext context, Map<String, dynamic> order) async {
    final c = TextEditingController(
      text: '${order['order_number']}-${String.fromCharCode(65 + (order['suborders'] as List).length)}',
    );
    final ok = await showDialog<bool>(
      context: context,
      builder: (d) => AlertDialog(
        title: const Text('New suborder'),
        content: Field('Suborder number', c),
        actions: [
          TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(d, true), child: const Text('Create')),
        ],
      ),
    );
    if (ok == true && context.mounted) {
      final app = context.read<AppState>();
      await runGuarded(context, () async {
        await app.api.post('/orders/$orderId/suborders', {'suborder_number': c.text.trim()});
        app.tick++;
      });
    }
  }

  Future<void> _reserve(BuildContext context) async {
    final app = context.read<AppState>();
    await runGuarded(context, () async {
      final dry = await app.api.post('/orders/$orderId/reserve-material', {'dry_run': true}) as Map<String, dynamic>;
      final results = asMapList(dry['results']);
      final short = results.where((r) => r['status'] == 'shortage' || r['status'] == 'no_stock_item').length;
      final ok = context.mounted
          ? await confirmDialog(
              context,
              short > 0 ? 'Material shortage' : 'Reserve material?',
              short > 0
                  ? '$short component(s) cannot be fully covered by current stock. Reserve what is available anyway?'
                  : 'Stock is sufficient for all components. Reserve it now?',
              ok: 'RESERVE',
            )
          : false;
      if (!ok) return;
      await app.api.post('/orders/$orderId/reserve-material', {'dry_run': false});
      app.tick++;
      if (context.mounted) {
        toast(
          context,
          short > 0 ? 'Reserved available stock - shortages flagged to administrators' : 'Material reserved',
        );
      }
    });
  }

  Future<void> _duplicate(BuildContext context, Map<String, dynamic> order) async {
    final number = TextEditingController();
    final mult = TextEditingController(text: '1');
    DateTime? due;
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: const Text('Duplicate order'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text(
                  'Copies suborders, components, materials and workflows with new IDs. Progress is NOT copied.',
                  style: TextStyle(color: Palette.muted, fontSize: 12),
                ),
                const SizedBox(height: 10),
                Field('New order number', number),
                Field(
                  'Quantity multiplier (1 = same)',
                  mult,
                  keyboard: const TextInputType.numberWithOptions(decimal: true),
                ),
                OutlinedButton.icon(
                  icon: const Icon(Icons.event),
                  label: Text(
                    due == null ? 'New delivery date (dates shift with it)' : DateFormat('d MMM y').format(due!),
                  ),
                  onPressed: () async {
                    final d = await showDatePicker(
                      context: c,
                      firstDate: DateTime.now(),
                      lastDate: DateTime.now().add(const Duration(days: 900)),
                      initialDate: DateTime.now().add(const Duration(days: 14)),
                    );
                    if (d != null) set(() => due = d);
                  },
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Duplicate')),
          ],
        ),
      ),
    );
    if (ok == true && context.mounted && number.text.trim().isNotEmpty) {
      final app = context.read<AppState>();
      await runGuarded(context, () async {
        final m = double.tryParse(mult.text.trim()) ?? 1;
        final r = await app.api.post('/orders/$orderId/duplicate', {
          'new_order_number': number.text.trim(),
          if (m != 1) 'quantity_multiplier': m,
          if (due != null) 'expected_delivery': due!.toIso8601String().substring(0, 10),
        }) as Map<String, dynamic>;
        app.tick++;
        if (context.mounted) {
          Navigator.of(context)
              .pushReplacement(MaterialPageRoute(builder: (_) => OrderDetailScreen(orderId: asInt(r['id']))));
        }
      }, success: 'Order duplicated');
    }
  }

  Future<void> _changeDate(BuildContext context, Map<String, dynamic> order) async {
    final d = await showDatePicker(
      context: context,
      firstDate: DateTime.now().subtract(const Duration(days: 365)),
      lastDate: DateTime.now().add(const Duration(days: 900)),
      initialDate: DateTime.tryParse(asStr(order['expected_delivery'])) ?? DateTime.now(),
    );
    if (d != null && context.mounted) {
      final app = context.read<AppState>();
      await runGuarded(context, () async {
        await app.api.patch('/orders/$orderId', {'expected_delivery': d.toIso8601String().substring(0, 10)});
        app.tick++;
      }, success: 'Delivery date changed - assigned workers notified');
    }
  }

  Future<void> _remove(BuildContext context, Map<String, dynamic> o) async {
    final app = context.read<AppState>();
    final reason = TextEditingController();
    final status = asStr(o['status']);
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text('Remove order ${o['order_number']}?'),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Text(
              status == 'completed' || status == 'cancelled'
                  ? 'The order disappears from every list. Production history is kept, so it can be restored later.'
                  : 'Use this for an order entered by mistake. A running order that already has production must be cancelled first.',
              style: const TextStyle(fontSize: 12),
            ),
            const SizedBox(height: 10),
            Field('Reason (optional)', reason),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Remove')),
        ],
      ),
    );
    if (ok != true || !context.mounted) return;
    await runGuarded(context, () async {
      await app.api.delete('/orders/$orderId?reason=${Uri.encodeQueryComponent(reason.text.trim())}');
      app.tick++;
      if (context.mounted) Navigator.of(context).pop();
    }, success: 'Order removed');
  }

  Future<void> _restore(BuildContext context) async {
    final app = context.read<AppState>();
    await runGuarded(context, () async {
      await app.api.post('/orders/$orderId/restore');
      app.tick++;
    }, success: 'Order restored');
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<Map<String, dynamic>>(
      load: () async => (await app.api.get('/orders/$orderId')) as Map<String, dynamic>,
      builder: (context, o, refresh) {
        final subs = asMapList(o['suborders']);
        return Scaffold(
          appBar: AppBar(
            title: Text('Order ${o['order_number']}'),
            actions: [
              IconButton(
                tooltip: 'Structure and progress',
                icon: const Icon(Icons.account_tree_outlined),
                onPressed: () => Navigator.of(context).push(MaterialPageRoute(
                  builder: (_) => OrderStructureScreen(orderId: orderId, orderNumber: asStr(o['order_number'])),
                )),
              ),
              if (app.can('orders.import'))
                IconButton(
                  tooltip: 'Revise from Excel',
                  icon: const Icon(Icons.sync_alt),
                  onPressed: () => Navigator.of(context).push(MaterialPageRoute(
                    builder: (_) => ExcelSyncScreen(orderId: orderId, orderNumber: asStr(o['order_number'])),
                  )),
                ),
              if (app.can('orders.write'))
                IconButton(
                  tooltip: 'Change delivery date',
                  icon: const Icon(Icons.event),
                  onPressed: () => _changeDate(context, o),
                ),
              if (app.can('orders.write'))
                IconButton(
                  tooltip: 'Duplicate',
                  icon: const Icon(Icons.copy_all),
                  onPressed: () => _duplicate(context, o),
                ),
              if (app.can('orders.write'))
                PopupMenuButton<String>(
                  onSelected: (v) => v == 'restore' ? _restore(context) : _remove(context, o),
                  itemBuilder: (_) => [
                    if (asStr(o['status']) == 'removed')
                      const PopupMenuItem(value: 'restore', child: Text('Restore order'))
                    else
                      const PopupMenuItem(value: 'remove', child: Text('Remove order')),
                  ],
                ),
            ],
          ),
          floatingActionButton: app.can('orders.write')
              ? FloatingActionButton.extended(
                  onPressed: () => _addSuborder(context, o),
                  icon: const Icon(Icons.add),
                  label: const Text('SUBORDER'),
                )
              : null,
          body: ListView(
            padding: const EdgeInsets.fromLTRB(14, 10, 14, 90),
            children: [
              SectionCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            asStr(o['company']),
                            style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
                          ),
                        ),
                        StatusChip(asStr(o['status'])),
                      ],
                    ),
                    const SizedBox(height: 10),
                    GameBar(value: asDouble(o['progress_pct']) / 100),
                    const SizedBox(height: 6),
                    Text(
                      '${asNum(o['progress_pct'])}%  |  ${asInt(o['completed'])}/${asInt(o['required'])} pieces  |  ${asInt(o['components'])} components',
                    ),
                    Text(
                      '${asInt(o['parts_total'])} parts  |  ${asInt(o['bending_parts'])} with bending',
                      style: const TextStyle(color: Palette.muted),
                    ),
                    if (o['received_date'] != null)
                      Text('Ordered ${asStr(o['received_date'])}', style: const TextStyle(color: Palette.muted)),
                    if (o['expected_delivery'] != null)
                      Text('Due ${asStr(o['expected_delivery'])}', style: const TextStyle(color: Palette.muted)),
                    if (app.can('inventory.write'))
                      Padding(
                        padding: const EdgeInsets.only(top: 10),
                        child: OutlinedButton.icon(
                          onPressed: () => _reserve(context),
                          icon: const Icon(Icons.lock_outline),
                          label: const Text('CHECK STOCK & RESERVE MATERIAL'),
                        ),
                      ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              if (subs.isEmpty)
                const SizedBox(height: 200, child: EmptyState('No suborders yet.', icon: Icons.folder_open)),
              for (final s in subs) _SuborderCard(sub: s, orderId: orderId),
            ],
          ),
        );
      },
    );
  }
}

class _SuborderCard extends StatelessWidget {
  const _SuborderCard({required this.sub, required this.orderId});
  final Map<String, dynamic> sub;
  final int orderId;

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    final sid = asInt(sub['id']);
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: SectionCard(
        title: 'Suborder ${sub['suborder_number']}',
        trailing: app.can('orders.write')
            ? IconButton(
                visualDensity: VisualDensity.compact,
                tooltip: 'Add component',
                icon: const Icon(Icons.add_circle_outline, color: Palette.amber),
                onPressed: () => showAddComponentSheet(context, sid),
              )
            : null,
        child: AsyncView<List<ComponentItem>>(
          key: ValueKey('comps$sid'),
          load: () async =>
              mapList(await app.api.get('/components', query: {'suborder_id': sid}), ComponentItem.fromJson),
          builder: (context, comps, _) {
            if (comps.isEmpty) return const Text('No components yet', style: TextStyle(color: Palette.muted));
            return Column(
              children: [
                for (final c in comps)
                  InkWell(
                    onTap: () => showComponentSheet(context, c.id),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(vertical: 8),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  c.name,
                                  style: const TextStyle(fontWeight: FontWeight.w700),
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ),
                              if (c.bendingRequired)
                                const Padding(
                                  padding: EdgeInsets.only(right: 8),
                                  child: Text('BEND', style: TextStyle(color: Palette.amber, fontSize: 10, fontWeight: FontWeight.w900)),
                                ),
                              Text('${c.completedQty}/${c.requiredQty}', style: const TextStyle(fontSize: 12)),
                            ],
                          ),
                          Text(
                            '${c.drawingNumber}${c.material != null ? '  |  ${c.material} ${c.thicknessMm ?? ''}mm' : ''}',
                            style: const TextStyle(color: Palette.muted, fontSize: 11),
                          ),
                          const SizedBox(height: 4),
                          GameBar(
                            value: c.progressPct / 100,
                            height: 6,
                            color: c.progressPct >= 100 ? Palette.green : Palette.teal,
                          ),
                        ],
                      ),
                    ),
                  ),
              ],
            );
          },
        ),
      ),
    );
  }
}

import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../core/models/models.dart';
import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

String _n(num v) => v == v.roundToDouble() ? v.toStringAsFixed(0) : v.toStringAsFixed(2);

/// Inventory. NOTE: every stock change is a live, server-validated transaction (never queued offline), so phones
/// can never drift from the factory computer's totals.
class InventoryScreen extends StatefulWidget {
  const InventoryScreen({super.key});
  @override
  State<InventoryScreen> createState() => _InventoryScreenState();
}

class _InventoryScreenState extends State<InventoryScreen> {
  bool _lowOnly = false;
  String _search = '';

  Future<void> _create() async {
    final app = context.read<AppState>();
    final cats = asMapList(await app.api.get('/inventory-categories'));
    final mats = asMapList(await app.api.get('/materials'));
    if (!mounted) return;
    final name = TextEditingController();
    final thick = TextEditingController();
    final len = TextEditingController(text: '2500');
    final wid = TextEditingController(text: '1250');
    final loc = TextEditingController();
    final minS = TextEditingController(text: '0');
    final open = TextEditingController(text: '0');
    final unit = TextEditingController(text: 'sheet');
    int? cat = cats.isEmpty ? null : asInt(cats.first['id']);
    int? mat;
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) {
          final sheets = cats.any((k) => asInt(k['id']) == cat && asBool(k['tracks_sheets']));
          return AlertDialog(
            title: const Text('New inventory item'),
            content: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  DropdownButtonFormField<int>(isExpanded: true, 
                    initialValue: cat,
                    decoration: const InputDecoration(labelText: 'Category'),
                    items: [
                      for (final k in cats) DropdownMenuItem(value: asInt(k['id']), child: Text(asStr(k['name']))),
                    ],
                    onChanged: (v) => set(() => cat = v),
                  ),
                  const SizedBox(height: 10),
                  Field('Name', name),
                  if (sheets) ...[
                    DropdownButtonFormField<int>(isExpanded: true, 
                      initialValue: mat,
                      decoration: const InputDecoration(labelText: 'Material'),
                      items: [
                        for (final m in mats) DropdownMenuItem(value: asInt(m['id']), child: Text(asStr(m['name']))),
                      ],
                      onChanged: (v) => set(() => mat = v),
                    ),
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        Expanded(child: Field('Thickness mm', thick, keyboard: TextInputType.number)),
                        const SizedBox(width: 8),
                        Expanded(child: Field('Length mm', len, keyboard: TextInputType.number)),
                        const SizedBox(width: 8),
                        Expanded(child: Field('Width mm', wid, keyboard: TextInputType.number)),
                      ],
                    ),
                  ],
                  Row(
                    children: [
                      Expanded(child: Field('Unit', unit)),
                      const SizedBox(width: 8),
                      Expanded(child: Field('Opening qty', open, keyboard: TextInputType.number)),
                    ],
                  ),
                  Row(
                    children: [
                      Expanded(child: Field('Location', loc)),
                      const SizedBox(width: 8),
                      Expanded(child: Field('Min stock', minS, keyboard: TextInputType.number)),
                    ],
                  ),
                ],
              ),
            ),
            actions: [
              TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
              FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Create')),
            ],
          );
        },
      ),
    );
    if (ok != true || !mounted || name.text.trim().isEmpty || cat == null) return;
    final sheets = cats.any((k) => asInt(k['id']) == cat && asBool(k['tracks_sheets']));
    await runGuarded(context, () async {
      num? p(TextEditingController c) => num.tryParse(c.text.trim());
      await app.api.post('/inventory', {
        'category_id': cat,
        'name': name.text.trim(),
        'unit': unit.text.trim().isEmpty ? 'unit' : unit.text.trim(),
        'storage_location': loc.text.trim(),
        'min_stock': p(minS) ?? 0,
        'opening_quantity': p(open) ?? 0,
        if (sheets && mat != null) 'material_id': mat,
        if (sheets && p(thick) != null) 'thickness_mm': p(thick),
        if (sheets && p(len) != null) 'length_mm': p(len),
        if (sheets && p(wid) != null) 'width_mm': p(wid),
      });
      app.tick++;
    }, success: 'Item created');
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      backgroundColor: Colors.transparent,
      floatingActionButton: app.can('inventory.write')
          ? FloatingActionButton.extended(
              onPressed: _create,
              icon: const Icon(Icons.add),
              label: const Text('NEW ITEM'),
            )
          : null,
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    decoration: const InputDecoration(
                      hintText: 'Search stock',
                      prefixIcon: Icon(Icons.search),
                      isDense: true,
                    ),
                    onChanged: (v) => setState(() => _search = v.toLowerCase()),
                  ),
                ),
                const SizedBox(width: 8),
                FilterChip(
                  label: const Text('Low stock'),
                  selected: _lowOnly,
                  onSelected: (v) => setState(() => _lowOnly = v),
                ),
              ],
            ),
          ),
          Expanded(
            child: AsyncView<List<InventoryItemModel>>(
              load: () async => mapList(await app.api.get('/inventory'), InventoryItemModel.fromJson),
              builder: (context, all, refresh) {
                final items = all
                    .where(
                      (i) => (!_lowOnly || i.lowStock) && (_search.isEmpty || i.name.toLowerCase().contains(_search)),
                    )
                    .toList();
                if (items.isEmpty) return const EmptyState('No stock items match.', icon: Icons.inventory_2_outlined);
                return ListView.separated(
                  padding: const EdgeInsets.fromLTRB(12, 10, 12, 90),
                  itemCount: items.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 8),
                  itemBuilder: (context, i) {
                    final it = items[i];
                    return Card(
                      child: ListTile(
                        onTap: () => _openItem(context, it.id),
                        title: Text(it.name, maxLines: 1, overflow: TextOverflow.ellipsis),
                        subtitle: Text(
                          '${it.category}${it.location.isNotEmpty ? ' | ${it.location}' : ''}\n${_n(it.weightKg)} kg',
                        ),
                        isThreeLine: true,
                        trailing: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          crossAxisAlignment: CrossAxisAlignment.end,
                          children: [
                            Text(
                              '${_n(it.available)} ${it.unit}',
                              style: TextStyle(
                                fontSize: 18,
                                fontWeight: FontWeight.w900,
                                color: it.lowStock ? Palette.red : Palette.green,
                              ),
                            ),
                            if (it.reserved > 0)
                              Text(
                                '${_n(it.reserved)} reserved',
                                style: const TextStyle(fontSize: 11, color: Palette.amber),
                              ),
                            if (it.lowStock)
                              const Text(
                                'LOW',
                                style: TextStyle(fontSize: 10, color: Palette.red, fontWeight: FontWeight.w900),
                              ),
                          ],
                        ),
                      ),
                    );
                  },
                );
              },
            ),
          ),
        ],
      ),
    );
  }

  void _openItem(BuildContext context, int id) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Palette.surface,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(22))),
      builder: (_) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.8,
        maxChildSize: 0.95,
        builder: (c, sc) => _ItemSheet(itemId: id, controller: sc),
      ),
    );
  }
}

class _ItemSheet extends StatelessWidget {
  const _ItemSheet({required this.itemId, required this.controller});
  final int itemId;
  final ScrollController controller;

  Future<void> _op(BuildContext context, String kind) async {
    final app = context.read<AppState>();
    final qty = TextEditingController();
    final note = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text('${statusLabel(kind)} stock'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Field('Quantity', qty, keyboard: const TextInputType.numberWithOptions(decimal: true)),
            Field('Note (optional)', note),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Confirm')),
        ],
      ),
    );
    final q = num.tryParse(qty.text.trim());
    if (ok == true && context.mounted && q != null && q > 0) {
      await runGuarded(context, () async {
        await app.api.post('/inventory/$itemId/transactions', {'kind': kind, 'quantity': q, 'note': note.text.trim()});
        app.tick++;
      }, success: 'Recorded');
    }
  }

  Future<void> _transfer(BuildContext context) async {
    final app = context.read<AppState>();
    final qty = TextEditingController();
    final loc = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Transfer to another location'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Field('To location', loc),
            Field('Quantity', qty, keyboard: const TextInputType.numberWithOptions(decimal: true)),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Transfer')),
        ],
      ),
    );
    final q = num.tryParse(qty.text.trim());
    if (ok == true && context.mounted && q != null && q > 0 && loc.text.trim().isNotEmpty) {
      await runGuarded(context, () async {
        await app.api.post('/inventory/$itemId/transfer', {'to_location': loc.text.trim(), 'quantity': q});
        app.tick++;
      }, success: 'Transferred');
    }
  }

  Future<void> _removeItem(BuildContext context, InventoryItemModel it) async {
    final app = context.read<AppState>();
    if (it.reserved > 0) {
      toast(context, '${_n(it.reserved)} ${it.unit} are reserved for orders. Release the reservation first.', error: true);
      return;
    }
    final writeOff = it.quantity > 0;
    final ok = await confirmDialog(
      context,
      'Remove ${it.name}?',
      writeOff
          ? '${_n(it.quantity)} ${it.unit} are still in stock. They will be written off (recorded in the history) and the item removed from the list.'
          : 'The item is removed from the list. Its history is kept for reports.',
      ok: writeOff ? 'Write off and remove' : 'Remove',
    );
    if (!ok || !context.mounted) return;
    await runGuarded(context, () async {
      await app.api.delete('/inventory/$itemId?write_off=$writeOff&note=${Uri.encodeQueryComponent('Removed from stock list')}');
      app.tick++;
      if (context.mounted) Navigator.of(context).pop();
    }, success: 'Stock item removed');
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<(InventoryItemModel, List<Map<String, dynamic>>)>(
      load: () async {
        final it = InventoryItemModel.fromJson((await app.api.get('/inventory/$itemId')) as Map<String, dynamic>);
        final hist = asMapList(await app.api.get('/inventory/$itemId/history', query: {'limit': 100}));
        return (it, hist);
      },
      builder: (context, data, refresh) {
        final (it, hist) = data;
        final canWrite = app.can('inventory.write');
        return ListView(
          controller: controller,
          padding: const EdgeInsets.all(18),
          children: [
            Text(it.name, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w900)),
            Text(
              '${it.category}${it.location.isNotEmpty ? ' | ${it.location}' : ''}',
              style: const TextStyle(color: Palette.muted),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: StatTile(label: 'On hand', value: '${_n(it.quantity)} ${it.unit}', color: Colors.white),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: StatTile(label: 'Reserved', value: _n(it.reserved), color: Palette.amber),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: StatTile(
                    label: 'Available',
                    value: _n(it.available),
                    color: it.lowStock ? Palette.red : Palette.green,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 4),
            Text(
              '${_n(it.weightKg)} kg  |  minimum ${_n(it.minStock)}',
              style: const TextStyle(color: Palette.muted, fontSize: 12),
            ),
            if (canWrite) ...[
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  for (final k in const ['add', 'remove', 'reserve', 'release', 'damage', 'scrap'])
                    OutlinedButton(onPressed: () => _op(context, k), child: Text(statusLabel(k))),
                  OutlinedButton.icon(
                    onPressed: () => _transfer(context),
                    icon: const Icon(Icons.swap_horiz),
                    label: const Text('Transfer'),
                  ),
                  OutlinedButton.icon(
                    onPressed: () => _removeItem(context, it),
                    style: OutlinedButton.styleFrom(foregroundColor: Palette.red),
                    icon: const Icon(Icons.delete_outline),
                    label: const Text('Remove item'),
                  ),
                ],
              ),
            ],
            const SizedBox(height: 18),
            const Text(
              'HISTORY (cannot be edited)',
              style: TextStyle(color: Palette.muted, fontWeight: FontWeight.w800, letterSpacing: 1.1, fontSize: 12),
            ),
            for (final h in hist)
              ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                leading: Icon(
                  asNum(h['qty_delta']) > 0
                      ? Icons.add_circle_outline
                      : (asNum(h['qty_delta']) < 0 ? Icons.remove_circle_outline : Icons.lock_outline),
                  color: asNum(h['qty_delta']) > 0 ? Palette.green : Palette.orange,
                ),
                title: Text(
                  '${statusLabel(asStr(h['kind']))}  ${asNum(h['qty_delta']) != 0 ? _n(asNum(h['qty_delta'])) : _n(asNum(h['reserved_delta']))}',
                ),
                subtitle: Text(
                  '${asStr(h['note'])}  ${DateFormat('d MMM HH:mm').format(DateTime.parse(asStr(h['created_at'])).toLocal())}',
                ),
                trailing: Text('= ${_n(asNum(h['qty_after']))}'),
              ),
          ],
        );
      },
    );
  }
}

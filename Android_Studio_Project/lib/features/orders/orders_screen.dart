import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:path_provider/path_provider.dart';
import 'package:provider/provider.dart';
import 'package:share_plus/share_plus.dart';

import '../../core/models/models.dart';
import '../../core/network/api_exception.dart';
import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import 'company_screen.dart';
import 'excel_sync_screen.dart';
import 'order_detail_screen.dart';

class OrdersScreen extends StatefulWidget {
  const OrdersScreen({super.key, this.startNew = false});
  /// Opens the New Order form at once (Home > PLACE ORDER).
  final bool startNew;
  @override
  State<OrdersScreen> createState() => _OrdersScreenState();
}

class _OrdersScreenState extends State<OrdersScreen> {
  String _search = '';
  String _status = '';

  @override
  void initState() {
    super.initState();
    if (widget.startNew) WidgetsBinding.instance.addPostFrameCallback((_) => _newOrder());
  }

  Future<void> _newOrder() async {
    final app = context.read<AppState>();
    final number = TextEditingController();
    Map<String, dynamic>? company;
    DateTime? due;
    int priority = 4; // lowest by default; higher priority is a deliberate choice
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: const Text('New order'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Field('Order number', number),
                OutlinedButton.icon(
                  icon: const Icon(Icons.business),
                  label: Text(company == null ? 'Choose company' : asStr(company!['name'])),
                  onPressed: () async {
                    final co = await Navigator.of(c).push<Map<String, dynamic>>(
                        MaterialPageRoute(builder: (_) => const CompanyScreen(pick: true)));
                    if (co != null) set(() => company = co);
                  },
                ),
                const SizedBox(height: 10),
                OutlinedButton.icon(
                  icon: const Icon(Icons.event),
                  label: Text(due == null ? 'Expected delivery' : DateFormat('d MMM y').format(due!)),
                  onPressed: () async {
                    final d = await showDatePicker(
                      context: c,
                      firstDate: DateTime.now().subtract(const Duration(days: 30)),
                      lastDate: DateTime.now().add(const Duration(days: 900)),
                      initialDate: due ?? DateTime.now().add(const Duration(days: 14)),
                    );
                    if (d != null) set(() => due = d);
                  },
                ),
                const SizedBox(height: 10),
                SegmentedButton<int>(
                  segments: const [
                    ButtonSegment(value: 1, label: Text('Urgent')),
                    ButtonSegment(value: 2, label: Text('High')),
                    ButtonSegment(value: 3, label: Text('Normal')),
                    ButtonSegment(value: 4, label: Text('Low')),
                  ],
                  selected: {priority},
                  onSelectionChanged: (v) => set(() => priority = v.first),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(
              // stays open until the required fields are filled, so nothing typed is lost
              onPressed: () {
                if (company != null && number.text.trim().isNotEmpty) {
                  Navigator.pop(c, true);
                } else {
                  ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(content: Text('Enter the order number and choose a company')));
                }
              },
              child: const Text('Create'),
            ),
          ],
        ),
      ),
    );
    if (ok != true || !mounted || number.text.trim().isEmpty) return;
    await runGuarded(context, () async {
      final o = await app.api.post('/orders', {
        'order_number': number.text.trim(),
        'company_id': asInt(company!['id']),
        'priority': priority,
        if (due != null) 'expected_delivery': due!.toIso8601String().substring(0, 10),
      }) as Map<String, dynamic>;
      app.tick++;
      if (mounted) {
        Navigator.of(context).push(MaterialPageRoute(builder: (_) => OrderDetailScreen(orderId: asInt(o['id']))));
      }
    });
  }

  /// Download current orders (all components, with component_id) as Excel so they can be edited and re-uploaded.
  Future<void> _exportExcel() async {
    final app = context.read<AppState>();
    await runGuarded(context, () async {
      final bytes = await app.api.requestBytes('/import/export');
      final dir = await getTemporaryDirectory();
      final file = File('${dir.path}/orders_export.xlsx');
      await file.writeAsBytes(bytes);
      await Share.shareXFiles([XFile(file.path)], subject: 'Factory Tantra orders');
    });
  }

  /// Bulk UPDATE of existing orders/components (and adding components) from an edited export / Excel / CSV.
  /// The server validates the whole file first; a dry run shows exactly what would change.
  Future<void> _bulkUpdate() async {
    final app = context.read<AppState>();
    final pick = await FilePicker.platform.pickFiles(type: FileType.custom, allowedExtensions: ['xlsx', 'csv'], withData: true);
    if (pick == null || pick.files.isEmpty || pick.files.first.bytes == null) return;
    final f = pick.files.first;
    Future<Map<String, dynamic>> send(bool dry) async {
      try {
        return (await app.api.upload('/import/orders/update', fileField: 'file', filename: f.name, bytes: f.bytes!, fields: {'dry_run': '$dry'})) as Map<String, dynamic>;
      } on ApiException catch (e) {
        if (e.status == 422 && e.details is Map) return Map<String, dynamic>.from(e.details as Map);
        rethrow;
      }
    }

    try {
      final check = await send(true);
      if (!mounted) return;
      if (check['ok'] != true) {
        final errs = asMapList(check['errors']);
        await showDialog<void>(
          context: context,
          builder: (c) => AlertDialog(
            title: Text('${errs.length} problem(s) - nothing was changed'),
            content: SizedBox(
              width: double.maxFinite,
              child: ListView(shrinkWrap: true, children: [
                for (final e in errs.take(60)) Text(asInt(e['row']) > 0 ? 'Row ${e['row']}: ${e['error']}' : '${e['error']}'),
              ]),
            ),
            actions: [TextButton(onPressed: () => Navigator.pop(c), child: const Text('OK'))],
          ),
        );
        return;
      }
      final sm = Map<String, dynamic>.from(check['summary'] as Map);
      final preview = asMapList(check['preview']);
      final go = await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
          title: const Text('Apply these changes?'),
          content: SizedBox(
            width: double.maxFinite,
            child: ListView(shrinkWrap: true, children: [
              Text('${sm['components_updated']} updated, ${sm['components_created']} new, ${sm['components_unchanged']} unchanged, ${sm['orders_updated']} order(s) changed.'),
              const SizedBox(height: 8),
              for (final p in preview.take(40))
                Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Text('${asStr(p['action']) == 'create' ? 'NEW' : 'EDIT'}  ${asStr(p['component'])}: ${(p['changes'] as Map).entries.map((e) => '${e.key}=${e.value}').join(', ')}',
                      style: const TextStyle(fontSize: 12)),
                ),
              if (preview.length > 40) Text('... and ${preview.length - 40} more'),
            ]),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('APPLY')),
          ],
        ),
      );
      if (go != true || !mounted) return;
      await send(false);
      app.tick++;
      if (mounted) toast(context, 'Orders updated');
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    }
  }

  Future<void> _import() async {
    final app = context.read<AppState>();
    final pick = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['xlsx', 'csv'],
      withData: true,
    );
    if (pick == null || pick.files.isEmpty || pick.files.first.bytes == null) return;
    final f = pick.files.first;
    Future<Map<String, dynamic>> send(bool dry) async {
      try {
        return (await app.api.upload(
          '/import/orders',
          fileField: 'file',
          filename: f.name,
          bytes: f.bytes!,
          fields: {'dry_run': '$dry', 'create_missing_companies': 'true'},
        )) as Map<String, dynamic>;
      } on ApiException catch (e) {
        if (e.status == 422 && e.details is Map) return Map<String, dynamic>.from(e.details as Map);
        rethrow;
      }
    }

    try {
      final check = await send(true);
      if (!mounted) return;
      if (check['ok'] != true) {
        final errs = asMapList(check['errors']);
        await showDialog<void>(
          context: context,
          builder: (c) => AlertDialog(
            title: Text('${errs.length} problem(s) found - nothing imported'),
            content: SizedBox(
              width: double.maxFinite,
              child: ListView(
                shrinkWrap: true,
                children: [
                  for (final e in errs.take(60))
                    Text(asInt(e['row']) > 0 ? 'Row ${e['row']}: ${e['error']}' : '${e['error']}'),
                ],
              ),
            ),
            actions: [TextButton(onPressed: () => Navigator.pop(c), child: const Text('OK'))],
          ),
        );
        return;
      }
      final im = Map<String, dynamic>.from(check['imported'] as Map);
      final go = await confirmDialog(
        context,
        'File is valid',
        'Import ${im['orders']} order(s), ${im['suborders']} suborder(s), ${im['components']} component(s)?',
        ok: 'IMPORT',
      );
      if (!go || !mounted) return;
      await send(false);
      app.tick++;
      if (mounted) toast(context, 'Import complete');
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      backgroundColor: Colors.transparent,
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _newOrder,
        icon: const Icon(Icons.add),
        label: const Text('PLACE ORDER'),
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    decoration: const InputDecoration(
                      hintText: 'Search order number',
                      prefixIcon: Icon(Icons.search),
                      isDense: true,
                    ),
                    onChanged: (v) => setState(() => _search = v),
                  ),
                ),
                PopupMenuButton<String>(
                  icon: const Icon(Icons.filter_list),
                  onSelected: (v) => setState(() => _status = v),
                  itemBuilder: (_) => [
                    for (final s in [
                      '', 'open', 'in_progress', 'completed', 'cancelled',
                      if (app.can('orders.write')) 'removed',
                    ])
                      PopupMenuItem(value: s, child: Text(s.isEmpty ? 'All' : statusLabel(s))),
                  ],
                ),
                if (app.can('orders.write'))
                  IconButton(
                    tooltip: 'Companies',
                    icon: const Icon(Icons.business),
                    onPressed: () => Navigator.of(context)
                        .push(MaterialPageRoute(builder: (_) => const CompanyScreen()))
                        .then((_) => setState(() => app.tick++)),
                  ),
                if (app.can('orders.write'))
                  IconButton(
                    tooltip: 'Order bin',
                    icon: const Icon(Icons.delete_outline),
                    onPressed: () => Navigator.of(context)
                        .push(MaterialPageRoute(builder: (_) => const OrderBinScreen()))
                        .then((_) => setState(() => app.tick++)),
                  ),
                if (app.can('orders.import'))
                  PopupMenuButton<String>(
                    tooltip: 'Excel / CSV',
                    icon: const Icon(Icons.table_view),
                    onSelected: (v) {
                      if (v == 'sync') {
                        Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ExcelSyncScreen())).then((_) => app.tick++);
                      }
                      if (v == 'new') _import();
                      if (v == 'update') _bulkUpdate();
                      if (v == 'export') _exportExcel();
                    },
                    itemBuilder: (_) => const [
                      PopupMenuItem(value: 'sync', child: ListTile(leading: Icon(Icons.sync_alt), title: Text('Excel sync (preview & approve)'))),
                      PopupMenuItem(value: 'export', child: ListTile(leading: Icon(Icons.download), title: Text('Download orders as Excel'))),
                      PopupMenuItem(value: 'update', child: ListTile(leading: Icon(Icons.edit_document), title: Text('Update orders from Excel'))),
                      PopupMenuItem(value: 'new', child: ListTile(leading: Icon(Icons.upload_file), title: Text('Import NEW orders'))),
                    ],
                  ),
              ],
            ),
          ),
          Expanded(
            child: AsyncView<List<OrderSummary>>(
              key: ValueKey('$_search$_status'),
              load: () async => mapList(
                await app.api.get(
                  '/orders',
                  query: {if (_search.isNotEmpty) 'search': _search, if (_status.isNotEmpty) 'status': _status},
                ),
                OrderSummary.fromJson,
              ),
              builder: (context, orders, refresh) {
                if (orders.isEmpty) {
                  return const EmptyState('No orders yet. Tap PLACE ORDER to create one.', icon: Icons.receipt_long);
                }
                return ListView.separated(
                  padding: const EdgeInsets.fromLTRB(12, 10, 12, 90),
                  itemCount: orders.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 10),
                  itemBuilder: (context, i) {
                    final o = orders[i];
                    return Card(
                      child: InkWell(
                        borderRadius: BorderRadius.circular(16),
                        onTap: () =>
                            Navigator.of(context)
                                .push(MaterialPageRoute(builder: (_) => OrderDetailScreen(orderId: o.id))),
                        child: Padding(
                          padding: const EdgeInsets.all(14),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Text(
                                    o.orderNumber,
                                    style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900),
                                  ),
                                  const SizedBox(width: 8),
                                  StatusChip(o.status),
                                  const Spacer(),
                                  PriorityChip(o.priority),
                                ],
                              ),
                              Text(o.company, style: const TextStyle(color: Palette.muted)),
                              const SizedBox(height: 8),
                              GameBar(
                                value: o.progressPct / 100,
                                color: o.progressPct >= 100 ? Palette.green : Palette.teal,
                              ),
                              const SizedBox(height: 6),
                              Row(
                                children: [
                                  Text(
                                    '${o.progressPct.toStringAsFixed(0)}%  |  ${o.components} components',
                                    style: const TextStyle(fontSize: 12),
                                  ),
                                  const Spacer(),
                                  if (o.expectedDelivery != null)
                                    Text(
                                      'Due ${DateFormat('d MMM').format(o.expectedDelivery!)}',
                                      style: TextStyle(
                                        fontSize: 12,
                                        color: o.isLate ? Palette.red : Palette.muted,
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                                ],
                              ),
                            ],
                          ),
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
}

class OrderBinScreen extends StatefulWidget {
  const OrderBinScreen({super.key});
  @override
  State<OrderBinScreen> createState() => _OrderBinScreenState();
}

class _OrderBinScreenState extends State<OrderBinScreen> {
  int _reload = 0;

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('Order bin')),
      body: AsyncView<List<Map<String, dynamic>>>(
        key: ValueKey(_reload),
        load: () async => asMapList(await app.api.get('/orders', query: {'status': 'removed', 'archived': 'all'})),
        builder: (context, orders, refresh) {
          if (orders.isEmpty) return const EmptyState('The bin is empty.', icon: Icons.delete_outline);
          return ListView(
            children: [
              for (final o in orders)
                ListTile(
                  // removed orders carry a "~removed-<id>" suffix so the number can be reused
                  title: Text(asStr(o['order_number']).split('~removed-').first),
                  trailing: TextButton(
                    child: const Text('RESTORE'),
                    onPressed: () async {
                      await runGuarded(context, () async {
                        await app.api.post('/orders/${asInt(o['id'])}/restore');
                        app.tick++;
                      }, success: 'Order restored');
                      if (mounted) setState(() => _reload++);
                    },
                  ),
                ),
            ],
          );
        },
      ),
    );
  }
}

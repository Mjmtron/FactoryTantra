import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v21/v21_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import 'drawing_viewer_screen.dart';
import 'scan_screen.dart';

/// ORDER -> PRODUCTS -> SUB-PRODUCTS (components) -> PROCESSES. Everything is collapsed by default; processes are only
/// fetched when a sub-product is opened, so orders with hundreds of components stay fast.
class OrderStructureScreen extends StatefulWidget {
  const OrderStructureScreen({super.key, required this.orderId, required this.orderNumber});
  final int orderId;
  final String orderNumber;
  @override
  State<OrderStructureScreen> createState() => _OrderStructureScreenState();
}

class _OrderStructureScreenState extends State<OrderStructureScreen> {
  final _search = TextEditingController();
  String _q = '', _status = '';
  int _version = 0;
  final Map<int, Map<String, dynamic>> _detail = {}; // component id -> its processes (loaded on expand)

  static const _statuses = ['', 'pending', 'in_progress', 'completed', 'delayed', 'cancelled'];

  Future<Map<String, dynamic>> _load() async {
    final app = context.read<AppState>();
    final r = await Future.wait([
      app.api.orderTree(widget.orderId, q: _q, status: _status),
      app.api.orderDashboard(widget.orderId),
    ]);
    return {'tree': r[0], 'dash': r[1]};
  }

  Future<void> _expand(int componentId) async {
    if (_detail.containsKey(componentId)) return;
    final app = context.read<AppState>();
    try {
      final t = await app.api.orderTree(widget.orderId, expand: [componentId]);
      for (final p in asMapList(t['products'])) {
        for (final c in asMapList(p['components'])) {
          if (asInt(c['id']) == componentId && mounted) setState(() => _detail[componentId] = c);
        }
      }
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    }
  }

  Color _statusColor(String s) => switch (s) {
    'completed' => Palette.green,
    'in_progress' || 'partially_completed' => Palette.amber,
    'cancelled' => Palette.muted,
    _ => Palette.teal,
  };

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text('Order ${widget.orderNumber}'), actions: [
        IconButton(tooltip: 'Scan a component QR', icon: const Icon(Icons.qr_code_scanner), onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ScanScreen()))),
      ]),
      body: Column(children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
          child: TextField(
            controller: _search,
            decoration: InputDecoration(
              hintText: 'Search name, part number, drawing',
              prefixIcon: const Icon(Icons.search),
              suffixIcon: _q.isEmpty ? null : IconButton(icon: const Icon(Icons.clear), onPressed: () => setState(() {
                _search.clear();
                _q = '';
                _version++;
              })),
            ),
            onSubmitted: (v) => setState(() {
              _q = v.trim();
              _version++;
            }),
          ),
        ),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
          child: Row(children: [
            for (final s in _statuses)
              Padding(
                padding: const EdgeInsets.only(right: 6),
                child: ChoiceChip(
                  label: Text(s.isEmpty ? 'All' : s.replaceAll('_', ' ')),
                  selected: _status == s,
                  onSelected: (_) => setState(() {
                    _status = s;
                    _version++;
                  }),
                ),
              ),
          ]),
        ),
        Expanded(
          child: AsyncView<Map<String, dynamic>>(
            key: ValueKey('$_version$_q$_status'),
            load: _load,
            builder: (context, d, refresh) {
              final tree = d['tree'] as Map<String, dynamic>;
              final dash = d['dash'] as Map<String, dynamic>;
              final products = asMapList(tree['products']);
              return RefreshIndicator(
                onRefresh: () async {
                  _detail.clear();
                  await refresh();
                },
                child: ListView(padding: const EdgeInsets.fromLTRB(12, 0, 12, 24), children: [
                  _dashboard(dash, tree),
                  if (products.isEmpty) const Padding(padding: EdgeInsets.only(top: 40), child: EmptyState('Nothing matches.')),
                  for (final p in products) _product(p),
                ]),
              );
            },
          ),
        ),
      ]),
    );
  }

  Widget _dashboard(Map<String, dynamic> dash, Map<String, dynamic> tree) {
    final pct = asDouble(tree['progress_pct']);
    final short = asMapList(dash['material_shortages']);
    return SectionCard(
      title: 'Order progress',
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        GameBar(value: pct / 100, color: Palette.teal),
        const SizedBox(height: 6),
        Text('${pct.toStringAsFixed(0)}%   |   ${asInt(dash['completed_pieces'])} of ${asInt(dash['required_pieces'])} pieces'),
        const SizedBox(height: 10),
        Wrap(spacing: 8, runSpacing: 8, children: [
          _stat('Products', dash['total_products'], Palette.teal),
          _stat('Components', dash['total_components'], Palette.teal),
          _stat('Completed', dash['completed'], Palette.green),
          _stat('In progress', dash['in_progress'], Palette.amber),
          _stat('Pending', dash['pending'], Palette.muted),
          _stat('Delayed', dash['delayed'], Palette.red),
        ]),
        if (short.isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 10),
            child: Text('Material shortage: ${short.map((s) => '${s['component']} (${s['material']})').join(', ')}', style: const TextStyle(color: Palette.orange, fontSize: 12)),
          ),
      ]),
    );
  }

  Widget _stat(String label, dynamic v, Color c) => Container(
    width: 100,
    padding: const EdgeInsets.all(8),
    decoration: BoxDecoration(color: Palette.surfaceHigh, borderRadius: BorderRadius.circular(10)),
    child: Column(children: [Text('${asInt(v)}', style: TextStyle(color: c, fontSize: 20, fontWeight: FontWeight.w800)), Text(label, style: const TextStyle(fontSize: 11, color: Palette.muted))]),
  );

  Widget _product(Map<String, dynamic> p) {
    final comps = asMapList(p['components']);
    return Card(
      child: ExpansionTile(
        initiallyExpanded: false,
        title: Text('Product ${asStr(p['product_number'])}', style: const TextStyle(fontWeight: FontWeight.w800)),
        subtitle: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('${asInt(p['component_count'])} sub-products  |  ${asDouble(p['progress_pct']).toStringAsFixed(0)}%'),
          const SizedBox(height: 4),
          GameBar(value: asDouble(p['progress_pct']) / 100, color: Palette.teal, height: 6),
        ]),
        children: [for (final c in comps) _component(c)],
      ),
    );
  }

  Widget _component(Map<String, dynamic> c) {
    final id = asInt(c['id']);
    final st = asStr(c['status']);
    final detail = _detail[id];
    final procs = asMapList(detail?['processes']);
    final done = asMapList(detail?['completed_processes']);
    final req = asInt(c['required_qty']);
    return ExpansionTile(
      tilePadding: const EdgeInsets.only(left: 24, right: 12),
      onExpansionChanged: (open) {
        if (open) _expand(id);
      },
      title: Text('${asStr(c['name'])}   x $req', style: const TextStyle(fontSize: 14)),
      subtitle: Row(children: [
        Text(st.replaceAll('_', ' '), style: TextStyle(color: _statusColor(st), fontSize: 12, fontWeight: FontWeight.w700)),
        if (asBool(c['delayed'])) const Text('   DELAYED', style: TextStyle(color: Palette.red, fontSize: 12, fontWeight: FontWeight.w800)),
        const Spacer(),
        Text('${asInt(c['completed_qty'])}/$req', style: const TextStyle(fontSize: 12)),
      ]),
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(28, 0, 16, 4),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('${asStr(c['material'])} ${asStr(c['thickness_mm'])} mm  |  ${asStr(c['part_number']).isEmpty ? '' : 'Part ${asStr(c['part_number'])}  |  '}Drawing ${asStr(c['drawing_number'])} ${asStr(c['drawing_revision'])}',
                style: const TextStyle(color: Palette.muted, fontSize: 12)),
            Row(children: [
              TextButton.icon(onPressed: () => showComponentQr(context, id, asStr(c['name'])), icon: const Icon(Icons.qr_code_2, size: 18), label: const Text('QR')),
              TextButton.icon(onPressed: () => openComponentDrawings(context, id), icon: const Icon(Icons.draw_outlined, size: 18), label: const Text('Drawings')),
              TextButton.icon(onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => ComponentInfoScreen(componentId: id))), icon: const Icon(Icons.info_outline, size: 18), label: const Text('Details')),
            ]),
          ]),
        ),
        if (detail == null) const Padding(padding: EdgeInsets.all(12), child: SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2))),
        for (final s in procs) _process(s),
        if (done.isNotEmpty)
          ExpansionTile(
            tilePadding: const EdgeInsets.only(left: 40, right: 12),
            title: Text('Completed processes (${done.length})', style: const TextStyle(fontSize: 13, color: Palette.muted)),
            children: [for (final s in done) _process(s)],
          ),
      ],
    );
  }

  Widget _process(Map<String, dynamic> s) {
    final st = asStr(s['status']);
    String d(dynamic v) {
      final t = asDate(v);
      return t == null ? '-' : '${t.day}/${t.month} ${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';
    }
    return Padding(
      padding: const EdgeInsets.fromLTRB(44, 6, 16, 6),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Expanded(child: Text('${asInt(s['sequence']) ~/ 10}. ${asStr(s['process'])}', style: const TextStyle(fontWeight: FontWeight.w700))),
          Text(st.replaceAll('_', ' '), style: TextStyle(color: _statusColor(st), fontSize: 12)),
        ]),
        Text('${asStr(s['assigned_to']).isEmpty ? 'Unassigned' : asStr(s['assigned_to'])}  |  required ${asInt(s['required_qty'])}  done ${asInt(s['completed_qty'])}  rejected ${asInt(s['rejected_qty'])}  pending ${asInt(s['pending_qty'])}',
            style: const TextStyle(fontSize: 12, color: Palette.muted)),
        Text('Start ${d(s['started_at'])}   |   Finish ${d(s['completed_at'])}', style: const TextStyle(fontSize: 12, color: Palette.muted)),
        if (asStr(s['notes']).isNotEmpty) Text('Notes: ${asStr(s['notes'])}', style: const TextStyle(fontSize: 12)),
      ]),
    );
  }
}

/// QR code of a component (print it, or stick it on the drawing). The code carries the permanent Component ID.
Future<void> showComponentQr(BuildContext context, int componentId, String name) async {
  final app = context.read<AppState>();
  Uint8List? bytes;
  try {
    bytes = Uint8List.fromList(await app.api.componentQrPng(componentId));
  } catch (e) {
    if (context.mounted) toast(context, errText(e), error: true);
    return;
  }
  if (!context.mounted) return;
  await showDialog<void>(
    context: context,
    builder: (_) => AlertDialog(
      title: Text(name),
      content: Column(mainAxisSize: MainAxisSize.min, children: [
        Container(color: Colors.white, padding: const EdgeInsets.all(8), child: Image.memory(bytes!, width: 240, height: 240, filterQuality: FilterQuality.none)),
        const SizedBox(height: 8),
        Text('TANTRA:C:$componentId', style: const TextStyle(color: Palette.muted, fontSize: 12)),
      ]),
      actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('Close'))],
    ),
  );
}

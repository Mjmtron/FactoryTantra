import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v21/v21_api.dart';
import '../../core/v31/v31_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import 'drawing_viewer_screen.dart';

/// What a scanned cutout label (or a tapped part) shows: company, order, delivery date, drawing, part, quantity, material,
/// manufacturing status, previous history and the inspection record, plus the inspection form for authorised inspectors.
class PartScanScreen extends StatefulWidget {
  const PartScanScreen({super.key, this.code, this.componentId});
  const PartScanScreen.byComponent({super.key, required this.componentId}) : code = null;
  const PartScanScreen.byCode({super.key, required this.code}) : componentId = null;
  final String? code;
  final int? componentId;
  @override
  State<PartScanScreen> createState() => _PartScanScreenState();
}

class _PartScanScreenState extends State<PartScanScreen> {
  Map<String, dynamic>? _d;
  Object? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final app = context.read<AppState>();
    try {
      final code = widget.code ?? 'TANTRA:C:${widget.componentId}';
      final d = await app.api.scanCode(code);
      if (mounted) setState(() {
        _d = d;
        _error = null;
        _loading = false;
      });
    } catch (e) {
      if (mounted) setState(() {
        _error = e;
        _loading = false;
      });
    }
  }

  int get _cid => asInt(((_d?['component']) as Map?)?['id']);

  Future<void> _inspect() async {
    final remarks = TextEditingController();
    final rework = TextEditingController();
    String result = 'passed';
    final go = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: const Text('Record inspection'),
          content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              RadioListTile<String>(dense: true, value: 'passed', groupValue: result, onChanged: (v) => set(() => result = v!), title: const Text('Inspection passed')),
              RadioListTile<String>(dense: true, value: 'failed', groupValue: result, onChanged: (v) => set(() => result = v!), title: const Text('Inspection failed')),
              RadioListTile<String>(dense: true, value: 'rework_required', groupValue: result, onChanged: (v) => set(() => result = v!), title: const Text('Rework required')),
              TextField(controller: remarks, decoration: InputDecoration(labelText: result == 'passed' ? 'Remarks (optional)' : 'Remarks (required)'), maxLines: 2),
              if (result == 'rework_required') TextField(controller: rework, decoration: const InputDecoration(labelText: 'Rework instructions (required)'), maxLines: 2),
            ]),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('SAVE')),
          ],
        ),
      ),
    );
    if (go != true || !mounted) return;
    final app = context.read<AppState>();
    final ok = await runGuarded(context, () async {
      await app.api.recordInspection(_cid, result, remarks: remarks.text.trim(), reworkInstructions: rework.text.trim());
    }, success: 'Inspection recorded');
    if (ok) _load();
  }

  Widget _row(String k, String v) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          SizedBox(width: 110, child: Text(k, style: const TextStyle(color: Palette.muted, fontSize: 12))),
          Expanded(child: Text(v, style: const TextStyle(fontWeight: FontWeight.w600))),
        ]),
      );

  @override
  Widget build(BuildContext context) {
    final d = _d;
    return Scaffold(
      appBar: AppBar(title: const Text('Part')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null || d == null
              ? ErrorView(_error ?? 'Not found', onRetry: () {
                  setState(() {
                    _loading = true;
                    _error = null;
                  });
                  _load();
                })
              : _content(d),
    );
  }

  Widget _content(Map<String, dynamic> d) {
    final order = Map<String, dynamic>.from(d['order'] as Map);
    final comp = Map<String, dynamic>.from(d['component'] as Map);
    final part = Map<String, dynamic>.from((d['part'] ?? {}) as Map);
    final insp = Map<String, dynamic>.from((d['inspection'] ?? {'status': 'pending_inspection', 'history': []}) as Map);
    final procs = asMapList(d['processes']);
    final hist = asMapList(d['history']);
    final drawing = Map<String, dynamic>.from(d['drawing'] as Map);
    return ListView(padding: const EdgeInsets.all(14), children: [
      SectionCard(
        title: asStr(order['company']).toUpperCase(),
        child: Column(children: [
          _row('Order', asStr(order['order_number'])),
          _row('Delivery', asStr(order['delivery_date'], 'not set')),
          _row('Drawing no.', asStr(drawing['number'], asStr(comp['drawing_number']))),
          _row('Part', asStr(part['name'], asStr(comp['name']))),
          _row('Quantity', '${asInt(part['quantity'], asInt(comp['required_qty']))}'),
          _row('Material', '${asStr(part['material'], '-')}  ${asStr(part['thickness_mm'])}${asStr(part['thickness_mm']).isEmpty ? '' : ' mm'}'),
          _row('Status', asStr(comp['status']).replaceAll('_', ' ')),
          _row('Inspection', asStr(insp['status']).replaceAll('_', ' ')),
        ]),
      ),
      Row(children: [
        Expanded(child: OutlinedButton.icon(onPressed: () => openComponentDrawings(context, _cid), icon: const Icon(Icons.architecture), label: const Text('VIEW DRAWING'))),
        const SizedBox(width: 8),
        Expanded(child: FilledButton.icon(onPressed: _inspect, icon: const Icon(Icons.fact_check_outlined), label: const Text('INSPECT'))),
      ]),
      const SizedBox(height: 10),
      SectionCard(title: 'Manufacturing', child: Column(children: [
        for (final p in procs) _row(asStr(p['process']), asStr(p['status']).replaceAll('_', ' ')),
      ])),
      if (asMapList(insp['history']).isNotEmpty)
        SectionCard(title: 'Inspection history', child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          for (final h in asMapList(insp['history']).reversed)
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Text('${asStr(h['result']).replaceAll('_', ' ')} - ${asStr(h['inspector'])} - ${asStr(h['at']).split('T').first}'
                  '${asStr(h['remarks']).isEmpty ? '' : '\n${asStr(h['remarks'])}'}${asStr(h['rework_instructions']).isEmpty ? '' : '\nRework: ${asStr(h['rework_instructions'])}'}',
                  style: const TextStyle(fontSize: 12)),
            ),
        ])),
      if (hist.isNotEmpty)
        SectionCard(title: 'Order history', child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          for (final e in hist.reversed.take(15)) Padding(padding: const EdgeInsets.only(bottom: 4), child: Text(asStr(e['text']), style: const TextStyle(fontSize: 12))),
        ])),
    ]);
  }
}

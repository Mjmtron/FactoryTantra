import 'package:flutter/material.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v21/v21_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import 'drawing_viewer_screen.dart';
import 'part_scan_screen.dart';

/// Scan a component QR with the camera (or type the code). Opens the component with order, drawing, quantity,
/// material, thickness, processes and status.
class ScanScreen extends StatefulWidget {
  const ScanScreen({super.key});
  @override
  State<ScanScreen> createState() => _ScanScreenState();
}

class _ScanScreenState extends State<ScanScreen> {
  final _manual = TextEditingController();
  bool _handling = false;

  Future<void> _open(String code) async {
    if (_handling) return;
    _handling = true;
    final app = context.read<AppState>();
    try {
      final c = code.trim();
      if (RegExp(r'^TANTRA:L:[A-Za-z2-7]{20}$').hasMatch(c)) {
        // v3.1 cutout label: unguessable code, the server resolves it to the order's part
        await app.api.scanCode(c);
        if (!mounted) return;
        await Navigator.of(context).push(MaterialPageRoute(builder: (_) => PartScanScreen.byCode(code: c)));
        return;
      }
      final m = RegExp(r'^TANTRA:C:(\d+)$').firstMatch(c);
      if (m == null) {
        toast(context, 'That is not a Factory Tantra component or label code', error: true);
        return;
      }
      await app.api.scanCode(c); // validates the code and the permission before opening
      if (!mounted) return;
      await Navigator.of(context).push(MaterialPageRoute(builder: (_) => PartScanScreen.byCode(code: c)));
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    } finally {
      _handling = false;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Scan component QR')),
      body: Column(children: [
        Expanded(
          child: MobileScanner(
            onDetect: (capture) {
              for (final b in capture.barcodes) {
                final v = b.rawValue;
                if (v != null && v.startsWith('TANTRA:C:')) {
                  _open(v);
                  break;
                }
              }
            },
            errorBuilder: (context, error, child) => const Center(child: Text('The camera is not available. Type the code below instead.')),
          ),
        ),
        Padding(
          padding: const EdgeInsets.all(12),
          child: Row(children: [
            Expanded(child: TextField(controller: _manual, decoration: const InputDecoration(labelText: 'Or type the code (TANTRA:C:123)'))),
            const SizedBox(width: 8),
            FilledButton(onPressed: () => _open(_manual.text), child: const Text('OPEN')),
          ]),
        ),
      ]),
    );
  }
}

/// Everything about one component on a single page (what a scan opens).
class ComponentInfoScreen extends StatelessWidget {
  const ComponentInfoScreen({super.key, required this.componentId});
  final int componentId;

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('Component')),
      body: AsyncView<Map<String, dynamic>>(
        load: () async => (await app.api.get('/components/$componentId/scan')) as Map<String, dynamic>,
        builder: (context, d, refresh) {
          final c = d['component'] as Map<String, dynamic>;
          final o = d['order'] as Map<String, dynamic>;
          final dr = d['drawing'] as Map<String, dynamic>;
          final procs = asMapList(d['processes']);
          Widget kv(String k, String v) => Padding(
            padding: const EdgeInsets.symmetric(vertical: 3),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [SizedBox(width: 120, child: Text(k, style: const TextStyle(color: Palette.muted))), Expanded(child: Text(v))]),
          );
          return ListView(padding: const EdgeInsets.all(14), children: [
            SectionCard(title: asStr(c['name']), child: Column(children: [
              kv('Order', '${asStr(o['order_number'])}  (${asStr(o['company'])})'),
              kv('Product', asStr((d['product'] as Map)['number'])),
              kv('Part number', asStr(c['part_number'])),
              kv('Quantity', '${asInt(c['required_qty'])}  (done ${asInt(c['completed_qty'])}, rejected ${asInt(c['rejected_qty'])})'),
              kv('Material', '${asStr(c['material'])}  ${asStr(c['thickness_mm'])} mm'),
              kv('Status', asStr(c['status']).replaceAll('_', ' ') + (asBool(c['delayed']) ? '  - DELAYED' : '')),
              kv('Drawing', '${asStr(dr['number'])}  rev ${asStr(dr['revision'])}'),
            ])),
            const SizedBox(height: 8),
            FilledButton.icon(onPressed: () => openComponentDrawings(context, componentId), icon: const Icon(Icons.draw_outlined), label: const Text('OPEN DRAWING')),
            const SizedBox(height: 8),
            SectionCard(title: 'Manufacturing processes', child: Column(children: [
              for (final p in procs)
                ListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: Text('${asInt(p['sequence']) ~/ 10}. ${asStr(p['process'])}'),
                  subtitle: Text('${asStr(p['assigned_to']).isEmpty ? 'Unassigned' : asStr(p['assigned_to'])}  |  ${asInt(p['completed_qty'])}/${asInt(p['required_qty'])}'),
                  trailing: StatusChip(asStr(p['status'])),
                ),
            ])),
          ]);
        },
      ),
    );
  }
}

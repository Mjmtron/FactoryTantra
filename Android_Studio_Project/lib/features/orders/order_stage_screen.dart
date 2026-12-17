import 'dart:async';
import 'dart:io';
import 'dart:math';

import 'package:flutter/material.dart';
import 'package:path_provider/path_provider.dart';
import 'package:provider/provider.dart';
import 'package:share_plus/share_plus.dart';

import '../../core/util/json_util.dart';
import '../../core/v21/v21_api.dart';
import '../../core/v31/v31_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import 'order_board_screen.dart' show stageColor;
import 'part_scan_screen.dart';
import 'scan_screen.dart';

/// v3.1 order screen. Pick a stage, then update the WHOLE ORDER with one tap, or tick some parts and update just those, or open one
/// part. Both modes are always available; the stage's default mode (nesting / laser / transport = whole order, bending / buffing /
/// packaging = individual) only decides which is shown first. The server applies every rule and reports updated / skipped / failed.
class OrderStageScreen extends StatefulWidget {
  const OrderStageScreen({super.key, required this.orderId, this.initialProcessId});
  final int orderId;
  final int? initialProcessId;
  @override
  State<OrderStageScreen> createState() => _OrderStageScreenState();
}

class _OrderStageScreenState extends State<OrderStageScreen> {
  Map<String, dynamic>? _o;
  Object? _error;
  bool _loading = true, _busy = false;
  int? _pid;
  final Set<int> _selected = {};
  final _search = TextEditingController();
  Timer? _debounce;
  String _q = '';

  List<Map<String, dynamic>> get _stages => asMapList(_o?['stages']);
  Map<String, dynamic>? get _stage => _stages.where((s) => asInt(s['process_id']) == _pid).firstOrNull;
  bool get _wholeFirst => asStr(_stage?['update_mode']) == 'whole_order';

  void _onSearch(String v) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 300), () {
      if (!mounted) return;
      setState(() => _q = v.trim());
      _load();
    });
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _search.dispose();
    super.dispose();
  }

  @override
  void initState() {
    super.initState();
    _pid = widget.initialProcessId;
    _load();
  }

  Future<void> _load() async {
    final app = context.read<AppState>();
    try {
      final o = await app.api.orderOverview(widget.orderId, processId: _pid, q: _q);
      if (!mounted) return;
      setState(() {
        _o = o;
        _error = null;
        _loading = false;
        final stages = asMapList(o['stages']);
        if (_pid == null || !stages.any((s) => asInt(s['process_id']) == _pid)) {
          final cur = stages.where((s) => const ['in_progress', 'pending', 'on_hold'].contains(asStr(s['state']))).firstOrNull;
          _pid = asInt((cur ?? (stages.isEmpty ? null : stages.first))?['process_id'], 0);
          if (_pid == 0) _pid = null;
        }
        _selected.clear();
      });
      if (_pid != null && widget.initialProcessId == null && (o['parts'] as List).isNotEmpty && asMapList(o['parts']).first['stage_status'] == null) {
        _reloadStage();
      }
    } catch (e) {
      if (mounted) setState(() {
        _error = e;
        _loading = false;
      });
    }
  }

  Future<void> _reloadStage() async {
    final app = context.read<AppState>();
    try {
      final o = await app.api.orderOverview(widget.orderId, processId: _pid);
      if (mounted) setState(() => _o = o);
    } catch (_) {}
  }

  String _opId() => '${DateTime.now().microsecondsSinceEpoch}-${Random().nextInt(1 << 32)}';

  /// Dry run first (shows exactly what the server WILL do), then the real call with a client_op_id so a retry can never double-apply.
  Future<void> _run(String action, {List<int>? parts}) async {
    final app = context.read<AppState>();
    final st = _stage;
    if (st == null) return;
    final name = asStr(st['name']);
    final scope = parts == null ? 'the ENTIRE ORDER' : '${parts.length} selected part(s)';
    final note = TextEditingController();
    setState(() => _busy = true);
    Map<String, dynamic> dry;
    try {
      dry = await app.api.stageUpdate(widget.orderId, asInt(st['process_id']), action, partIds: parts, note: note.text, dryRun: true);
    } catch (e) {
      if (mounted) {
        setState(() => _busy = false);
        toast(context, errText(e), error: true);
      }
      return;
    }
    if (!mounted) return;
    setState(() => _busy = false);
    final will = asInt(dry['updated']);
    final skipped = asMapList(dry['items']).where((i) => asStr(i['outcome']) == 'skipped').toList();
    final reasons = <String, int>{};
    for (final s in skipped) {
      reasons[asStr(s['reason'])] = (reasons[asStr(s['reason'])] ?? 0) + 1;
    }
    if (will == 0 && action != 'hold') {
      await showDialog<void>(
          context: context,
          builder: (c) => AlertDialog(
                title: Text('Nothing to ${action == 'start' ? 'start' : action}'),
                content: Text(reasons.isEmpty ? 'No eligible parts.' : reasons.entries.map((e) => '${e.value} x ${e.key}').join('\n')),
                actions: [TextButton(onPressed: () => Navigator.pop(c), child: const Text('OK'))],
              ));
      return;
    }
    final go = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text('${action.toUpperCase()} $name'),
        content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('For $scope: $will part(s) will be updated.', style: const TextStyle(fontWeight: FontWeight.w700)),
          if (reasons.isNotEmpty) ...[
            const SizedBox(height: 8),
            const Text('Skipped:', style: TextStyle(color: Palette.muted)),
            for (final e in reasons.entries) Text('  ${e.value} x ${e.key}', style: const TextStyle(fontSize: 12)),
          ],
          const SizedBox(height: 10),
          TextField(controller: note, decoration: InputDecoration(labelText: action == 'hold' ? 'Reason (required)' : 'Remarks for the next stage (optional)'), maxLines: 2),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: Text(action.toUpperCase())),
        ],
      ),
    );
    if (go != true || !mounted) return;
    setState(() => _busy = true);
    try {
      final r = await app.api.stageUpdate(widget.orderId, asInt(st['process_id']), action, partIds: parts, note: note.text.trim(), clientOpId: _opId());
      if (!mounted) return;
      await _report(r);
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
    await _load();
  }

  Future<void> _report(Map<String, dynamic> r) async {
    final items = asMapList(r['items']);
    final failed = items.where((i) => asStr(i['outcome']) == 'failed').toList();
    final skipped = items.where((i) => asStr(i['outcome']) == 'skipped').toList();
    final ho = asMapList(r['handover']);
    await showDialog<void>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Update result'),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Updated: ${asInt(r['updated'])}    Skipped: ${asInt(r['skipped'])}    Failed: ${asInt(r['failed'])}',
                style: const TextStyle(fontWeight: FontWeight.w800)),
            if (asBool(r['stage_completed'])) const Padding(padding: EdgeInsets.only(top: 8), child: Text('Stage completed for the whole order.', style: TextStyle(color: Palette.green))),
            for (final h in ho) Text('Handed over to ${asStr(h['to'])} (${asInt(h['parts'])} parts)', style: const TextStyle(fontSize: 12, color: Palette.teal)),
            if (failed.isNotEmpty) const Padding(padding: EdgeInsets.only(top: 8), child: Text('Failed (not changed):', style: TextStyle(color: Palette.red))),
            for (final f in failed) Text('  ${asStr(f['part'])}: ${asStr(f['reason'])}', style: const TextStyle(fontSize: 12)),
            if (skipped.isNotEmpty) const Padding(padding: EdgeInsets.only(top: 8), child: Text('Skipped:', style: TextStyle(color: Palette.muted))),
            for (final s in skipped.take(30)) Text('  ${asStr(s['part'])}: ${asStr(s['reason'])}', style: const TextStyle(fontSize: 12)),
            if (skipped.length > 30) Text('  ... and ${skipped.length - 30} more', style: const TextStyle(fontSize: 12)),
          ]),
        ),
        actions: [TextButton(onPressed: () => Navigator.pop(c), child: const Text('OK'))],
      ),
    );
  }

  Future<void> _labels() async {
    final app = context.read<AppState>();
    setState(() => _busy = true);
    try {
      List<int> bytes;
      try {
        bytes = await app.api.labelsPdf(widget.orderId);
      } catch (e) {
        final t = errText(e);
        if (!t.toLowerCase().contains('same drawing number')) rethrow;
        // the server never merges parts silently: ask which it is
        if (!mounted) return;
        final separate = await confirmDialog(context, 'Same drawing number twice', '$t\n\nTap "Separate" if they are different parts (one label each).', ok: 'Separate');
        if (!separate) return;
        bytes = await app.api.labelsPdf(widget.orderId, duplicatePolicy: 'separate');
      }
      final dir = await getTemporaryDirectory();
      final f = File('${dir.path}/labels_${asStr(_o?['order_number'])}.pdf');
      await f.writeAsBytes(bytes, flush: true);
      await Share.shareXFiles([XFile(f.path, mimeType: 'application/pdf')], text: 'Cutout labels - order ${asStr(_o?['order_number'])}');
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _history() async {
    final app = context.read<AppState>();
    try {
      final tl = await app.api.orderTimeline(widget.orderId);
      if (!mounted) return;
      await showModalBottomSheet<void>(
        context: context,
        isScrollControlled: true,
        builder: (c) => DraggableScrollableSheet(
          expand: false,
          initialChildSize: .8,
          builder: (_, sc) => ListView(controller: sc, padding: const EdgeInsets.all(16), children: [
            const Text('ORDER HISTORY', style: TextStyle(fontWeight: FontWeight.w900, letterSpacing: 1.2, color: Palette.muted)),
            const SizedBox(height: 8),
            if (tl.isEmpty) const Text('Nothing recorded yet.'),
            for (final e in tl)
              ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                leading: Text(_hhmm(asStr(e['at'])), style: const TextStyle(color: Palette.muted, fontSize: 12)),
                title: Text(asStr(e['text'])),
                subtitle: asStr(e['remarks']).isEmpty ? null : Text(asStr(e['remarks']), style: const TextStyle(fontSize: 11)),
              ),
          ]),
        ),
      );
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    }
  }

  String _hhmm(String iso) {
    final d = DateTime.tryParse(iso)?.toLocal();
    if (d == null) return '';
    final h = d.hour % 12 == 0 ? 12 : d.hour % 12;
    return '${d.day}/${d.month} $h:${d.minute.toString().padLeft(2, '0')} ${d.hour >= 12 ? 'PM' : 'AM'}';
  }

  Future<void> _drawings() async {
    final app = context.read<AppState>();
    try {
      final a = await app.api.orderDrawingAvailability(widget.orderId);
      if (!mounted) return;
      final warnings = (a['warnings'] as List? ?? []).map((e) => '$e').toList();
      await showDialog<void>(
        context: context,
        builder: (c) => AlertDialog(
          title: const Text('Drawings'),
          content: SingleChildScrollView(
              child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('${asInt(a['ok'])} of ${asInt(a['total'])} parts have a linked drawing', style: const TextStyle(fontWeight: FontWeight.w800)),
            if (warnings.isEmpty) const Text('No drawing problems.', style: TextStyle(color: Palette.green)),
            for (final w in warnings) Padding(padding: const EdgeInsets.only(top: 4), child: Text(w, style: const TextStyle(fontSize: 12, color: Palette.orange))),
          ])),
          actions: [TextButton(onPressed: () => Navigator.pop(c), child: const Text('OK'))],
        ),
      );
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final o = _o;
    return Scaffold(
      appBar: AppBar(
        title: Text(o == null ? 'Order' : '${asStr(o['order_number'])}'),
        actions: [
          IconButton(tooltip: 'Order history', icon: const Icon(Icons.history), onPressed: _history),
          IconButton(tooltip: 'Drawings', icon: const Icon(Icons.architecture), onPressed: _drawings),
          IconButton(tooltip: 'Scan QR', icon: const Icon(Icons.qr_code_scanner), onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ScanScreen()))),
          if (app.can('orders.write') || app.can('labels.print'))
            IconButton(tooltip: 'GENERATE CUTOUT LABELS', icon: const Icon(Icons.print_outlined), onPressed: _busy ? null : _labels),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null || o == null
              ? ErrorView(_error ?? 'Not found', onRetry: () {
                  setState(() {
                    _loading = true;
                    _error = null;
                  });
                  _load();
                })
              : RefreshIndicator(onRefresh: _load, child: _body(o)),
    );
  }

  Widget _body(Map<String, dynamic> o) {
    final parts = asMapList(o['parts']);
    final st = _stage;
    final stageName = asStr(st?['name']);
    final actionable = parts.where((p) => !const ['completed', 'not_required', 'cancelled'].contains(asStr(p['stage_status']))).toList();
    final whole = Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      FilledButton.icon(
        onPressed: _busy ? null : () => _run('start'),
        icon: const Icon(Icons.play_arrow),
        label: Text('START ${stageName.toUpperCase()} FOR ENTIRE ORDER'),
      ),
      const SizedBox(height: 8),
      FilledButton.icon(
        style: FilledButton.styleFrom(backgroundColor: Palette.green, foregroundColor: Colors.black),
        onPressed: _busy ? null : () => _run('complete'),
        icon: const Icon(Icons.check_circle_outline),
        label: Text('COMPLETE ${stageName.toUpperCase()} FOR ENTIRE ORDER'),
      ),
    ]);
    final selectedBar = Wrap(spacing: 8, runSpacing: 4, children: [
      OutlinedButton(onPressed: _busy || _selected.isEmpty ? null : () => _run('start', parts: _selected.toList()), child: Text('START SELECTED (${_selected.length})')),
      OutlinedButton(onPressed: _busy || _selected.isEmpty ? null : () => _run('complete', parts: _selected.toList()), child: Text('COMPLETE SELECTED (${_selected.length})')),
      OutlinedButton(onPressed: _busy || _selected.isEmpty ? null : () => _run('hold', parts: _selected.toList()), child: const Text('REPORT ISSUE / HOLD')),
      OutlinedButton(onPressed: _busy || _selected.isEmpty ? null : () => _run('resume', parts: _selected.toList()), child: const Text('RESUME')),
    ]);
    return ListView(padding: const EdgeInsets.all(14), children: [
      Text(asStr(o['company']).toUpperCase(), style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900, letterSpacing: .6)),
      Text('Delivery: ${asStr(o['delivery_date'], 'not set')}    |    ${asInt(o['total_parts'])} parts    |    ${asDouble(o['progress_pct']).toStringAsFixed(0)}% done',
          style: const TextStyle(color: Palette.muted, fontSize: 12)),
      const SizedBox(height: 8),
      LinearProgressIndicator(value: (asDouble(o['progress_pct']) / 100).clamp(0, 1).toDouble(), minHeight: 6, color: Palette.green, backgroundColor: Palette.surfaceHigh),
      const SizedBox(height: 12),
      Wrap(spacing: 8, runSpacing: 4, children: [
        for (final s in _stages)
          ChoiceChip(
            selected: asInt(s['process_id']) == _pid,
            avatar: Icon(Icons.circle, size: 10, color: stageColor(asStr(s['state']))),
            label: Text('${asStr(s['name'])}  ${asStr(s['label'])}'),
            onSelected: (_) {
              setState(() {
                _pid = asInt(s['process_id']);
                _selected.clear();
              });
              _reloadStage();
            },
          ),
      ]),
      const SizedBox(height: 14),
      if (st != null) ...[
        Text(_wholeFirst ? 'Usually updated for the whole order.' : 'Usually updated part by part - you can still update the whole order.',
            style: const TextStyle(color: Palette.muted, fontSize: 12)),
        const SizedBox(height: 8),
        if (_wholeFirst) ...[whole, const SizedBox(height: 12), selectedBar] else ...[selectedBar, const SizedBox(height: 12), ExpansionTile(title: const Text('Update the entire order'), children: [whole])],
        const SizedBox(height: 14),
        TextField(
          controller: _search,
          textInputAction: TextInputAction.search,
          decoration: InputDecoration(
            prefixIcon: const Icon(Icons.search),
            hintText: 'Search this order: drawing no., part name, item no.',
            suffixIcon: _q.isEmpty
                ? null
                : IconButton(icon: const Icon(Icons.close), onPressed: () { _search.clear(); _onSearch(''); }),
            isDense: true,
          ),
          onChanged: _onSearch,
        ),
        if (_q.isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text('Showing ${asInt(o['matched'], parts.length)} of ${asInt(o['total_parts'], parts.length)} parts. Whole-order buttons above still apply to the entire order.',
                style: const TextStyle(color: Palette.muted, fontSize: 12)),
          ),
        const SizedBox(height: 8),
        Row(children: [
          Text('PARTS (${actionable.length} open of ${parts.length})', style: const TextStyle(fontWeight: FontWeight.w800, color: Palette.muted, letterSpacing: 1)),
          const Spacer(),
          TextButton(onPressed: () => setState(() {
                _selected
                  ..clear()
                  ..addAll(actionable.map((p) => asInt(p['component_id'])));
              }), child: const Text('Select all open')),
          TextButton(onPressed: () => setState(_selected.clear), child: const Text('Clear')),
        ]),
        for (final p in parts) _partTile(p),
        if (parts.isEmpty && _q.isNotEmpty)
          const Padding(padding: EdgeInsets.all(16), child: Text('No part of this order matches your search.', style: TextStyle(color: Palette.muted))),
      ],
    ]);
  }

  Widget _partTile(Map<String, dynamic> p) {
    final id = asInt(p['component_id']);
    final status = asStr(p['stage_status'], 'unknown');
    final open = !const ['completed', 'not_required', 'cancelled'].contains(status);
    return CheckboxListTile(
      dense: true,
      contentPadding: EdgeInsets.zero,
      controlAffinity: ListTileControlAffinity.leading,
      value: _selected.contains(id),
      onChanged: open ? (v) => setState(() => v == true ? _selected.add(id) : _selected.remove(id)) : null,
      title: Text('${asStr(p['part'])}  -  ${asStr(p['name'])}'),
      subtitle: Text('Qty ${asInt(p['quantity'])}  |  ${status.replaceAll('_', ' ')}  |  ${asStr(p['inspection_status']).replaceAll('_', ' ')}',
          style: TextStyle(fontSize: 11, color: status == 'not_required' ? Palette.muted : stageColor(status == 'completed' ? 'completed' : 'pending'))),
      secondary: IconButton(
        icon: const Icon(Icons.info_outline),
        onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => PartScanScreen.byComponent(componentId: id))),
      ),
    );
  }
}

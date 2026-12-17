import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v21/excel_decisions.dart';
import '../../core/v21/v21_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Excel synchronisation: choose file -> check columns / order -> PREVIEW (nothing is changed yet) -> decide on the
/// rows that need a decision -> APPROVE. The server compares and applies; this screen only shows and collects choices.
class ExcelSyncScreen extends StatefulWidget {
  const ExcelSyncScreen({super.key, this.orderId, this.orderNumber});
  final int? orderId; // revising a known order: no need to type its number
  final String? orderNumber;
  @override
  State<ExcelSyncScreen> createState() => _ExcelSyncScreenState();
}

class _ExcelSyncScreenState extends State<ExcelSyncScreen> {
  PlatformFile? _file;
  Map<String, dynamic>? _inspect;
  Map<String, String?> _mapping = {};
  final _orderNo = TextEditingController();
  final _sub = TextEditingController();
  int? _companyId, _templateId;
  List<Map<String, dynamic>> _companies = [], _templates = [];
  Map<String, dynamic>? _preview;
  String? _bendingDefault; // v3.1: explicit choice when the sheet has no bending column
  ExcelDecisionSet? _decisions;
  String _filter = 'all';
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    if (widget.orderNumber != null) _orderNo.text = widget.orderNumber!;
    final app = context.read<AppState>();
    app.api.get('/companies').then((c) {
      if (mounted) setState(() => _companies = asMapList(c));
    }).catchError((_) {});
    app.api.processTemplates().then((t) {
      if (mounted) setState(() => _templates = t);
    }).catchError((_) {});
  }

  Future<void> _pick() async {
    final pick = await FilePicker.platform.pickFiles(type: FileType.custom, allowedExtensions: ['xlsx', 'xls', 'csv'], withData: true);
    if (pick == null || pick.files.isEmpty || pick.files.first.bytes == null) return;
    final f = pick.files.first;
    final app = context.read<AppState>();
    setState(() {
      _file = f;
      _busy = true;
      _error = null;
      _preview = null;
      _decisions = null;
    });
    try {
      final r = await app.api.excelInspect(f.name, f.bytes!);
      if (!mounted) return;
      setState(() {
        _inspect = r;
        _mapping = {for (final e in (r['suggested_mapping'] as Map).entries) e.key.toString(): e.value?.toString()};
        if (widget.orderNumber == null && _orderNo.text.isEmpty) _orderNo.text = asStr(r['suggested_order_number']);
      });
    } catch (e) {
      if (mounted) setState(() => _error = errText(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _runPreview() async {
    final f = _file;
    if (f == null) return;
    final app = context.read<AppState>();
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final r = await app.api.excelPreview(
        f.name,
        f.bytes!,
        mapping: _mapping,
        orderNumber: widget.orderId == null ? _orderNo.text.trim() : null,
        orderId: widget.orderId,
        companyId: _companyId,
        defaultSuborder: _sub.text.trim(),
        templateId: _templateId,
        bendingDefault: _bendingDefault,
      );
      if (!mounted) return;
      setState(() {
        _preview = r;
        _decisions = ExcelDecisionSet(asMapList(r['changes']).map(ExcelChange.new).toList());
        _filter = 'all';
      });
    } catch (e) {
      if (mounted) setState(() => _error = errText(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _approve() async {
    final app = context.read<AppState>();
    final p = _preview!;
    final ok = await confirmDialog(context, 'Apply these changes?', '${previewHeadline(Map<String, dynamic>.from(p['summary'] as Map))}\n\nThe whole file is applied together or not at all.', ok: 'Apply');
    if (!ok || !mounted) return;
    final done = await runGuarded(context, () async {
      await app.api.excelApprove(asInt(p['id']), _decisions!.payload());
    }, success: 'Changes applied');
    if (done && mounted) {
      app.tick++;
      Navigator.of(context).pop(true);
    }
  }

  Future<void> _reject() async {
    final app = context.read<AppState>();
    final done = await runGuarded(context, () async => app.api.excelReject(asInt(_preview!['id'])), success: 'Upload rejected - nothing was changed');
    if (done && mounted) Navigator.of(context).pop(false);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(_preview == null ? 'Excel sync' : 'Review changes')),
      body: _preview == null ? _setup() : _review(),
    );
  }

  // ------------------------------------------------------------------------------------------ step 1: file + order
  Widget _setup() {
    final insp = _inspect;
    final sheetInfo = insp?['sheet_info'] is Map ? Map<String, dynamic>.from(insp!['sheet_info'] as Map) : <String, dynamic>{};
    final unmapped = (insp?['unmapped_required'] as List? ?? []).map((e) => e.toString()).toList();
    final headers = (insp?['headers'] as List? ?? []).map((e) => e.toString()).toList();
    final fields = insp?['fields'] is Map ? Map<String, dynamic>.from(insp!['fields'] as Map) : <String, dynamic>{};
    return ListView(padding: const EdgeInsets.all(16), children: [
      const Text('Upload the customer\'s Excel sheet. Nothing changes until you approve the preview.', style: TextStyle(color: Palette.muted)),
      const SizedBox(height: 12),
      OutlinedButton.icon(onPressed: _busy ? null : _pick, icon: const Icon(Icons.upload_file), label: Text(_file == null ? 'CHOOSE EXCEL / CSV FILE' : _file!.name)),
      if (_error != null) Padding(padding: const EdgeInsets.only(top: 10), child: Text(_error!, style: const TextStyle(color: Palette.red))),
      if (insp != null) ...[
        const SizedBox(height: 14),
        SectionCard(
          title: 'What was found',
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('${asInt(insp['rows'])} data rows, header on row ${asInt(insp['header_row'])}'),
            if (sheetInfo.isNotEmpty) Text('Sheet info: ${sheetInfo.entries.map((e) => '${e.key}: ${e.value}').join('  |  ')}', style: const TextStyle(color: Palette.muted, fontSize: 12)),
            Text('Parts are matched by: ${asStr(insp['identity']) == 'part_number' ? 'part number' : asStr(insp['identity']) == 'drawing_number' ? 'drawing number' : 'component id only'}',
                style: const TextStyle(color: Palette.muted, fontSize: 12)),
          ]),
        ),
        const SizedBox(height: 10),
        if (widget.orderId == null)
          Field('Order number *', _orderNo)
        else
          Text('Revising order ${widget.orderNumber ?? widget.orderId}', style: const TextStyle(fontWeight: FontWeight.w800)),
        if (widget.orderId == null) ...[
          DropdownButtonFormField<int>(
            value: _companyId,
            decoration: const InputDecoration(labelText: 'Company (only needed for a NEW order)'),
            items: [for (final c in _companies) DropdownMenuItem(value: asInt(c['id']), child: Text(asStr(c['name'])))],
            onChanged: (v) => setState(() => _companyId = v),
          ),
          const SizedBox(height: 10),
          Field('Sub-order / product number (optional)', _sub),
        ],
        if (_templates.isNotEmpty)
          DropdownButtonFormField<int>(
            value: _templateId,
            decoration: const InputDecoration(labelText: 'Process template for NEW components (optional)'),
            items: [for (final t in _templates) DropdownMenuItem(value: asInt(t['id']), child: Text(asStr(t['name'])))],
            onChanged: (v) => setState(() => _templateId = v),
          ),
        if (unmapped.isNotEmpty || _showMapping) ...[
          const SizedBox(height: 14),
          const Text('COLUMN MAPPING', style: TextStyle(color: Palette.muted, fontWeight: FontWeight.w800, letterSpacing: 1.2)),
          if (unmapped.isNotEmpty)
            Text('Please choose a column for: ${unmapped.map((k) => asStr(fields[k], k)).join(', ')}', style: const TextStyle(color: Palette.orange)),
          for (final e in fields.entries)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: DropdownButtonFormField<String?>(
                value: headers.contains(_mapping[e.key]) ? _mapping[e.key] : null,
                decoration: InputDecoration(labelText: asStr(e.value), isDense: true),
                items: [const DropdownMenuItem<String?>(value: null, child: Text('- not in file -')), for (final h in headers.where((h) => h.isNotEmpty)) DropdownMenuItem<String?>(value: h, child: Text(h))],
                onChanged: (v) => setState(() => _mapping[e.key] = v),
              ),
            ),
        ] else
          TextButton(onPressed: () => setState(() => _showMapping = true), child: const Text('Change column mapping')),
        const SizedBox(height: 16),
        FilledButton(onPressed: _busy ? null : _runPreview, child: Text(_busy ? 'COMPARING...' : 'PREVIEW CHANGES')),
      ],
      if (_busy && insp == null) const Padding(padding: EdgeInsets.only(top: 20), child: Center(child: CircularProgressIndicator())),
    ]);
  }

  bool _showMapping = false;

  /// v3.1: which column was read as "bending", how many parts need it, and a way to pick another column.
  Widget _bendingSummary(Map<String, dynamic> summary) {
    final b = summary['bending'] is Map ? Map<String, dynamic>.from(summary['bending'] as Map) : <String, dynamic>{};
    final col = b['column']?.toString();
    final cands = (b['candidates'] is List ? (b['candidates'] as List) : const []).map((e) => asStr((e as Map)['header'])).toList();
    final headers = (_inspect?['headers'] as List? ?? []).map((e) => e.toString()).where((h) => h.isNotEmpty).toList();
    final needsChoice = b['needs_choice'] == true;
    return Container(
      margin: const EdgeInsets.only(top: 8),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: Palette.surface,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: needsChoice || asInt(b['ambiguous']) > 0 ? Palette.orange : Palette.muted.withOpacity(0.3)),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(col == null ? 'No bending column found in this sheet.' : 'Bending column: "$col"',
            style: const TextStyle(fontWeight: FontWeight.w800)),
        if (col != null)
          Text('${asInt(b['required'])} need bending  |  ${asInt(b['not_required'])} do not  |  ${asInt(b['ambiguous'])} unclear',
              style: const TextStyle(fontSize: 12, color: Palette.muted)),
        if (col == null && asBool(b['needs_default_choice']))
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text('Nothing is assumed. Choose what to do for the new parts:', style: TextStyle(color: Palette.orange, fontSize: 12)),
              Wrap(spacing: 8, children: [
                for (final e in const {'all': 'Bending required for all parts', 'none': 'Bending not required for all parts', 'manual': 'Configure manually'}.entries)
                  ChoiceChip(
                    label: Text(e.value),
                    selected: _bendingDefault == e.key,
                    onSelected: (_) {
                      _bendingDefault = e.key;
                      _runPreview();
                    },
                  ),
              ]),
            ]),
          ),
        if (needsChoice)
          const Text('More than one column could be the bending column. Pick the right one.', style: TextStyle(color: Palette.orange, fontSize: 12)),
        if (_file != null && (needsChoice || col == null || cands.length > 1))
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: DropdownButtonFormField<String?>(
              value: headers.contains(col) ? col : null,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Bending column', isDense: true),
              items: [
                const DropdownMenuItem<String?>(value: null, child: Text('None (no bending information)')),
                for (final h in headers) DropdownMenuItem<String?>(value: h, child: Text(h, overflow: TextOverflow.ellipsis)),
              ],
              onChanged: (v) {
                _mapping['bending'] = v;
                _runPreview(); // a fresh preview with the chosen column; nothing was written yet
              },
            ),
          ),
      ]),
    );
  }

  // ------------------------------------------------------------------------------------------ step 2: review
  static const _cats = ['all', 'new', 'updated', 'unchanged', 'missing', 'ambiguous', 'duplicate', 'error'];

  Widget _review() {
    final p = _preview!;
    final set = _decisions!;
    final summary = Map<String, dynamic>.from(p['summary'] as Map);
    final canApply = summary['can_apply'] == true;
    final blocked = set.blockedReason(canApply: canApply);
    final rows = set.changes.where((c) => _filter == 'all' || c.category == _filter).toList();
    final fileErrors = (summary['file_errors'] as List? ?? []).map((e) => e.toString()).toList();
    return Column(children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(14, 10, 14, 0),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Order ${asStr(p['order_number'])}${summary['order_exists'] == true ? '' : '  (new)'}', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
          Text(previewHeadline(summary), style: const TextStyle(color: Palette.muted)),
          Wrap(spacing: 10, children: [
            for (final k in const [['quantity_changes', 'quantity'], ['material_changes', 'material'], ['grade_changes', 'grade'], ['thickness_changes', 'thickness'], ['sheet_size_changes', 'sheet size'], ['drawing_changes', 'drawing']])
              if (asInt(summary[k[0]]) > 0) Text('${asInt(summary[k[0]])} ${k[1]} change(s)', style: const TextStyle(fontSize: 12, color: Palette.amber)),
          ]),
          for (final e in fileErrors) Text(e, style: const TextStyle(color: Palette.red)),
          _bendingSummary(summary),
        ]),
      ),
      SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        child: Row(children: [
          for (final c in _cats)
            Padding(
              padding: const EdgeInsets.only(right: 6),
              child: ChoiceChip(
                label: Text(c == 'all' ? 'All (${set.changes.length})' : '$c (${set.changes.where((x) => x.category == c).length})'),
                selected: _filter == c,
                onSelected: (_) => setState(() => _filter = c),
              ),
            ),
        ]),
      ),
      Expanded(
        child: rows.isEmpty
            ? const EmptyState('Nothing in this group.')
            : ListView.builder(
                padding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
                itemCount: rows.length,
                itemBuilder: (_, i) => _ChangeCard(change: rows[i], set: set, orderId: p['order_id'] == null ? null : asInt(p['order_id']), onChanged: () => setState(() {})),
              ),
      ),
      SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 6, 14, 10),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            if (blocked != null) Padding(padding: const EdgeInsets.only(bottom: 6), child: Text(blocked, style: const TextStyle(color: Palette.orange))),
            Row(children: [
              Expanded(child: OutlinedButton(onPressed: _reject, child: const Text('REJECT'))),
              const SizedBox(width: 10),
              Expanded(flex: 2, child: FilledButton(onPressed: blocked == null ? _approve : null, child: const Text('APPROVE & APPLY'))),
            ]),
          ]),
        ),
      ),
    ]);
  }
}

class _ChangeCard extends StatefulWidget {
  const _ChangeCard({required this.change, required this.set, required this.onChanged, required this.orderId});
  final int? orderId;
  final ExcelChange change;
  final ExcelDecisionSet set;
  final VoidCallback onChanged;
  @override
  State<_ChangeCard> createState() => _ChangeCardState();
}

class _ChangeCardState extends State<_ChangeCard> {
  final _reason = TextEditingController();
  List<Map<String, dynamic>> _subs = [];

  static const _labels = {
    'apply': 'Apply this change',
    'skip': 'Skip (leave as it is)',
    'set_to_completed': 'Set quantity to what is already completed',
    'keep': 'Keep unchanged',
    'review': 'Mark for review',
    'cancel': 'Cancel with a reason',
    'move': 'Move to another sub-order',
    'new': 'Add as a NEW component',
    'reactivate': 'Reactivate the cancelled component',
  };

  String _label(String o) => o.startsWith('link:') ? 'Same as existing component #${o.substring(5)}' : (_labels[o] ?? o);

  Color _color(String cat) => switch (cat) {
    'new' => Palette.green,
    'updated' => Palette.amber,
    'missing' || 'ambiguous' => Palette.orange,
    'duplicate' || 'error' => Palette.red,
    _ => Palette.muted,
  };

  Future<void> _loadSubs() async {
    if (_subs.isNotEmpty || widget.orderId == null) return;
    final app = context.read<AppState>();
    try {
      final order = await app.api.get('/orders/${widget.orderId}');
      if (mounted) setState(() => _subs = asMapList((order as Map)['suborders']));
    } catch (_) {
      // offline: the list stays empty and Approve stays blocked until a target is chosen
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.change;
    final set = widget.set;
    final cur = set.effective(c);
    final needs = c.needsDecision && cur == 'pending';
    return Card(
      shape: needs ? RoundedRectangleBorder(borderRadius: BorderRadius.circular(12), side: const BorderSide(color: Palette.orange, width: 1.5)) : null,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
              decoration: BoxDecoration(color: _color(c.category).withOpacity(0.2), borderRadius: BorderRadius.circular(8)),
              child: Text(c.category.toUpperCase(), style: TextStyle(color: _color(c.category), fontSize: 11, fontWeight: FontWeight.w800)),
            ),
            const SizedBox(width: 8),
            Expanded(child: Text('${c.name}${c.partNumber.isEmpty ? '' : '  (${c.partNumber})'}', style: const TextStyle(fontWeight: FontWeight.w700))),
            if (c.row != null) Text('row ${c.row}', style: const TextStyle(color: Palette.muted, fontSize: 12)),
          ]),
          for (final d in c.diffs.entries)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text('${d.key.toString().replaceAll('_', ' ')}: ${d.value['old'] ?? '-'}  ->  ${d.value['new'] ?? '-'}', style: const TextStyle(fontSize: 13)),
            ),
          if (c.bending != null) _bendingRow(c, set),
          for (final w in c.warnings) Padding(padding: const EdgeInsets.only(top: 6), child: Text(w, style: const TextStyle(color: Palette.orange, fontSize: 12))),
          for (final e in c.errors) Padding(padding: const EdgeInsets.only(top: 6), child: Text(e, style: const TextStyle(color: Palette.red, fontSize: 12))),
          if (c.options.isNotEmpty) ...[
            const SizedBox(height: 8),
            DropdownButtonFormField<String>(
              value: c.options.contains(cur) ? cur : null,
              isExpanded: true,
              decoration: InputDecoration(labelText: needs ? 'Your decision *' : 'Decision', isDense: true),
              items: [for (final o in c.options) DropdownMenuItem(value: o, child: Text(_label(o), overflow: TextOverflow.ellipsis))],
              onChanged: (v) {
                if (v == null) return;
                set.choose(c.id, v, reason: _reason.text.trim());
                if (v == 'move') _loadSubs();
                widget.onChanged();
              },
            ),
            if (cur == 'cancel')
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: TextField(
                  controller: _reason,
                  decoration: const InputDecoration(labelText: 'Reason for cancelling *', isDense: true),
                  onChanged: (v) {
                    set.choose(c.id, 'cancel', reason: v.trim());
                    widget.onChanged();
                  },
                ),
              ),
            if (cur == 'move') _moveTarget(c, set),
          ],
        ]),
      ),
    );
  }

  /// Excel value -> detected status -> resulting workflow, with a one-tap correction (needed when the value is unclear).
  Widget _bendingRow(ExcelChange c, ExcelDecisionSet set) {
    final eff = set.effectiveBending(c);
    final unclear = eff == 'ambiguous';
    final shown = (c.bending?['excel_value'] ?? '').toString();
    final label = unclear ? 'UNCLEAR' : (eff == 'required' ? 'BENDING REQUIRED' : 'BENDING NOT REQUIRED');
    final color = unclear ? Palette.orange : (eff == 'required' ? Palette.amber : Palette.muted);
    return Padding(
      padding: const EdgeInsets.only(top: 6),
      child: Row(children: [
        Text('Excel: ${shown.isEmpty ? '(blank)' : shown}', style: const TextStyle(fontSize: 12, color: Palette.muted)),
        const SizedBox(width: 8),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
          decoration: BoxDecoration(color: color.withOpacity(0.18), borderRadius: BorderRadius.circular(8)),
          child: Text(label, style: TextStyle(color: color, fontSize: 11, fontWeight: FontWeight.w800)),
        ),
        const Spacer(),
        PopupMenuButton<String>(
          tooltip: 'Correct bending',
          icon: Icon(Icons.edit_outlined, size: 18, color: unclear ? Palette.orange : Palette.muted),
          onSelected: (v) {
            set.chooseBending(c.id, v);
            widget.onChanged();
          },
          itemBuilder: (_) => const [
            PopupMenuItem(value: 'required', child: Text('Bending required')),
            PopupMenuItem(value: 'not_required', child: Text('Bending not required')),
          ],
        ),
      ]),
    );
  }

  Widget _moveTarget(ExcelChange c, ExcelDecisionSet set) {
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: DropdownButtonFormField<int>(
        decoration: const InputDecoration(labelText: 'Move to sub-order *', isDense: true),
        items: [for (final s in _subs) DropdownMenuItem(value: asInt(s['id']), child: Text(asStr(s['suborder_number'])))],
        onChanged: (v) {
          if (v != null) {
            set.choose(c.id, 'move', targetSuborderId: v);
            widget.onChanged();
          }
        },
      ),
    );
  }
}

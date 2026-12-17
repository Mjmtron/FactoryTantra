import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/forms/form_rules.dart';
import '../../core/forms/submit_controller.dart';
import '../../core/network/api_exception.dart';
import '../../core/util/json_util.dart';
import '../../core/v21/v21_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

String _n(dynamic v) {
  final d = asDouble(v);
  return d == d.roundToDouble() ? d.toStringAsFixed(0) : d.toStringAsFixed(2);
}

/// Sheet stock grouped by material (expand / collapse), with filters. All balances, areas and weights come from the
/// server; the phone never calculates stock.
class SheetInventoryScreen extends StatefulWidget {
  const SheetInventoryScreen({super.key});
  @override
  State<SheetInventoryScreen> createState() => _SheetInventoryScreenState();
}

class _SheetInventoryScreenState extends State<SheetInventoryScreen> {
  String? _material, _grade, _availability, _location;
  String _thickness = '';
  int? _sizeId;
  int _version = 0;
  Map<String, dynamic>? _specs;

  @override
  void initState() {
    super.initState();
    final app = context.read<AppState>();
    app.api.sheetSpecs().then((s) {
      if (mounted) setState(() => _specs = s);
    }).catchError((_) {});
  }

  List<Map<String, dynamic>> get _families => asMapList(_specs?['families']);
  List<Map<String, dynamic>> get _sizes => asMapList(_specs?['sheet_sizes']);

  List<String> get _grades {
    final f = _families.where((x) => x['family'] == _material);
    return {for (final x in f) ...asMapList(x['grades']).map((g) => asStr(g['grade']))}.toList();
  }

  void _reload() => setState(() => _version++);

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      backgroundColor: Colors.transparent,
      floatingActionButton: app.can('inventory.write') && _specs != null
          ? FloatingActionButton.extended(
              onPressed: () async {
                final changed = await showAddSheetStock(context, _specs!);
                if (changed == true) _reload();
              },
              icon: const Icon(Icons.add),
              label: const Text('ADD STOCK'),
            )
          : null,
      body: Column(children: [
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.fromLTRB(12, 10, 12, 4),
          child: Row(children: [
            _filter<String>('Material', _material, [for (final f in _families) asStr(f['family'])], (v) => setState(() {
              _material = v;
              _grade = null;
            })),
            if (_material != null) _filter<String>('Grade', _grade, _grades, (v) => setState(() => _grade = v)),
            SizedBox(
              width: 96,
              child: TextField(
                decoration: const InputDecoration(labelText: 'Thickness mm', isDense: true),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                onChanged: (v) => _thickness = v.trim(),
                onSubmitted: (_) => _reload(),
              ),
            ),
            const SizedBox(width: 8),
            _filter<int>('Size', _sizeId, [for (final s in _sizes) asInt(s['id'])], (v) => setState(() => _sizeId = v),
                describe: (id) => asStr(_sizes.firstWhere((s) => asInt(s['id']) == id)['name'])),
            _filter<String>('Location', _location, [for (final l in (_specs?['locations'] as List? ?? [])) l.toString()],
                (v) => setState(() => _location = v)),
            _filter<String>('Availability', _availability, const ['in_stock', 'out_of_stock', 'low_stock'],
                (v) => setState(() => _availability = v), describe: (v) => v.replaceAll('_', ' ')),
            IconButton(onPressed: _reload, icon: const Icon(Icons.search), tooltip: 'Apply filters'),
          ]),
        ),
        Expanded(
          child: AsyncView<List<Map<String, dynamic>>>(
            key: ValueKey('$_version$_material$_grade$_sizeId$_location$_availability'),
            load: () => app.api.sheetGroups(
              material: _material,
              grade: _grade,
              thicknessMm: _thickness.isEmpty ? null : _thickness,
              sizeId: _sizeId,
              location: _location,
              availability: _availability,
            ),
            builder: (context, groups, refresh) {
              if (groups.isEmpty) return const EmptyState('No sheet stock matches.', icon: Icons.layers_outlined);
              return RefreshIndicator(
                onRefresh: refresh,
                child: ListView(padding: const EdgeInsets.fromLTRB(12, 4, 12, 90), children: [
                  for (final g in groups) _GroupCard(group: g, onChanged: refresh),
                ]),
              );
            },
          ),
        ),
      ]),
    );
  }

  Widget _filter<T>(String title, T? value, List<T> options, ValueChanged<T?> onChanged, {String Function(T)? describe}) {
    if (options.isEmpty && value == null) return const SizedBox.shrink();
    final String Function(T) text = describe ?? (T v) => v.toString();
    return Padding(
      padding: const EdgeInsets.only(right: 8),
      child: PopupMenuButton<T?>(
        onSelected: onChanged,
        itemBuilder: (_) => [
          PopupMenuItem<T?>(value: null, child: const Text('All')),
          for (final o in options) PopupMenuItem<T?>(value: o, child: Text(text(o))),
        ],
        child: Chip(
          label: Text(value == null ? title : '$title: ${text(value as T)}'),
          backgroundColor: value == null ? null : Palette.amber.withOpacity(0.25),
        ),
      ),
    );
  }
}

class _GroupCard extends StatelessWidget {
  const _GroupCard({required this.group, required this.onChanged});
  final Map<String, dynamic> group;
  final Future<void> Function() onChanged;

  @override
  Widget build(BuildContext context) {
    final t = group['totals'] as Map<String, dynamic>;
    final items = asMapList(group['items']);
    return Card(
      child: ExpansionTile(
        initiallyExpanded: true,
        title: Text(asStr(group['family']).toUpperCase(), style: const TextStyle(fontWeight: FontWeight.w800)),
        subtitle: Text('${_n(t['available_quantity'])} available  |  ${_n(t['reserved_quantity'])} reserved  |  ${_n(t['total_weight_kg'])} kg'),
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(14, 0, 14, 6),
            child: Row(children: const [
              Expanded(flex: 2, child: Text('Grade / Thk', style: TextStyle(color: Palette.muted, fontSize: 12))),
              Expanded(flex: 3, child: Text('Size', style: TextStyle(color: Palette.muted, fontSize: 12))),
              Expanded(flex: 2, child: Text('Available', textAlign: TextAlign.right, style: TextStyle(color: Palette.muted, fontSize: 12))),
            ]),
          ),
          for (final i in items) _row(context, i),
        ],
      ),
    );
  }

  Widget _row(BuildContext context, Map<String, dynamic> i) {
    final low = asBool(i['low_stock']);
    return InkWell(
      onTap: () => showDialog<void>(context: context, builder: (_) => _ItemDialog(item: i, onChanged: onChanged)),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
        child: Row(children: [
          Expanded(flex: 2, child: Text('${asStr(i['grade'])}  ${_n(i['thickness_mm'])} mm')),
          Expanded(flex: 3, child: Text('${asStr(i['size_name'])}\n${asStr(i['storage_location'])}', style: const TextStyle(fontSize: 12, color: Palette.muted))),
          Expanded(
            flex: 2,
            child: Text(_n(i['available_quantity']), textAlign: TextAlign.right,
                style: TextStyle(fontWeight: FontWeight.w800, fontSize: 16, color: low ? Palette.red : null)),
          ),
        ]),
      ),
    );
  }
}

class _ItemDialog extends StatelessWidget {
  const _ItemDialog({required this.item, required this.onChanged});
  final Map<String, dynamic> item;
  final Future<void> Function() onChanged;

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    Widget line(String k, String v) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Expanded(flex: 2, child: Text(k, style: const TextStyle(color: Palette.muted))),
        Expanded(flex: 3, child: Text(v, textAlign: TextAlign.end)),
      ]),
    );
    return AlertDialog(
      title: Text('${asStr(item['material'])}  ${_n(item['thickness_mm'])} mm'),
      content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
        line('Sheet size', '${asStr(item['size_name'])}  (${_n(item['length_mm'])} x ${_n(item['width_mm'])} mm)'),
        line('Location', asStr(item['storage_location'])),
        line('In stock', '${_n(item['quantity'])} sheets'),
        line('Reserved', '${_n(item['reserved_quantity'])}'),
        line('Available', '${_n(item['available_quantity'])}'),
        line('Damaged (all time)', '${_n(item['damaged_quantity'])}'),
        line('Sheet area', '${asDouble(item['sheet_area_m2']).toStringAsFixed(3)} m2'),
        line('Weight per sheet', '${asDouble(item['sheet_weight_kg']).toStringAsFixed(2)} kg'),
        line('Total weight', '${_n(item['total_weight_kg'])} kg'),
      ])),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Close')),
        if (app.can('inventory.write'))
          TextButton(
            style: TextButton.styleFrom(foregroundColor: Palette.red),
            onPressed: () async {
              final qty = asDouble(item['quantity']);
              final reserved = asDouble(item['reserved_quantity']);
              if (reserved > 0) {
                toast(context, '${_n(item['reserved_quantity'])} sheets are reserved for orders. Release the reservation first.', error: true);
                return;
              }
              final ok = await confirmDialog(
                context,
                'Remove this stock?',
                qty > 0
                    ? '${_n(item['quantity'])} sheets are still in stock. They will be written off (recorded in the history) and this line removed.'
                    : 'This line is removed from the list. Its history is kept for reports.',
                ok: qty > 0 ? 'Write off and remove' : 'Remove',
              );
              if (!ok || !context.mounted) return;
              final nav = Navigator.of(context);
              final done = await runGuarded(context, () async {
                await app.api.delete('/inventory/${item['id']}?write_off=${qty > 0}&note=${Uri.encodeQueryComponent('Removed from stock list')}');
              }, success: 'Stock removed');
              if (done) {
                nav.pop();
                await onChanged();
              }
            },
            child: const Text('REMOVE'),
          ),
        if (app.can('inventory.write'))
          FilledButton(
            onPressed: () async {
              Navigator.pop(context);
              final ok = await showIssueSheets(context, item);
              if (ok == true) await onChanged();
            },
            child: const Text('ISSUE TO DEPARTMENT'),
          ),
      ],
    );
  }
}

// ---------------------------------------------------------------------------------------------- ADD SHEET STOCK
Future<bool?> showAddSheetStock(BuildContext context, Map<String, dynamic> specs) => showModalBottomSheet<bool>(
  context: context,
  isScrollControlled: true,
  backgroundColor: Palette.surface,
  shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(22))),
  builder: (_) => Padding(
    padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
    child: _AddStock(specs: specs),
  ),
);

class _AddStock extends StatefulWidget {
  const _AddStock({required this.specs});
  final Map<String, dynamic> specs;
  @override
  State<_AddStock> createState() => _AddStockState();
}

class _AddStockState extends State<_AddStock> {
  static const _spec = FormSpec([
    FieldSpec('material', 'Material', mandatory: true),
    FieldSpec('grade', 'Grade', mandatory: true),
    FieldSpec('thickness', 'Thickness (mm)', mandatory: true, validators: []),
    FieldSpec('size', 'Sheet size', mandatory: true),
    FieldSpec('quantity', 'Quantity (sheets)', mandatory: true),
    FieldSpec('location', 'Warehouse / location'),
    FieldSpec('supplier', 'Supplier'),
    FieldSpec('purchase_reference', 'Purchase reference'),
  ]);
  String? _family;
  int? _materialId;
  int? _sizeId; // -1 = custom
  final _thickness = TextEditingController();
  final _qty = TextEditingController();
  final _length = TextEditingController();
  final _width = TextEditingController();
  final _location = TextEditingController(text: 'Main Store');
  final _supplier = TextEditingController();
  final _po = TextEditingController();
  FormErrors _errors = FormErrors({});
  String? _banner;
  bool _sending = false;
  late final SubmitController _ctl;

  List<Map<String, dynamic>> get _fams => asMapList(widget.specs['families']);
  List<Map<String, dynamic>> get _grades => asMapList(_fams.firstWhere((f) => f['family'] == _family, orElse: () => <String, dynamic>{'grades': <dynamic>[]})['grades']);
  Map<String, dynamic>? get _material => _grades.where((g) => asInt(g['material_id']) == _materialId).cast<Map<String, dynamic>?>().firstOrNull;
  List<Map<String, dynamic>> get _sizes => asMapList(widget.specs['sheet_sizes']);

  @override
  void initState() {
    super.initState();
    _ctl = SubmitController(spec: _spec, drafts: context.read<AppState>().drafts, draftKey: 'sheet_stock');
    _restore();
  }

  Future<void> _restore() async {
    final d = await _ctl.restoreDraft();
    if (d == null || !mounted) return;
    setState(() {
      _family = (d['material'] ?? '').isEmpty ? null : d['material'];
      _materialId = int.tryParse(d['grade'] ?? '');
      _sizeId = int.tryParse(d['size'] ?? '');
      _thickness.text = d['thickness'] ?? '';
      _qty.text = d['quantity'] ?? '';
      _length.text = d['length'] ?? '';
      _width.text = d['width'] ?? '';
      _location.text = d['location'] ?? 'Main Store';
      _supplier.text = d['supplier'] ?? '';
      _po.text = d['purchase_reference'] ?? '';
    });
  }

  Map<String, String> _values() => {
    'material': _family ?? '',
    'grade': _materialId?.toString() ?? '',
    'thickness': _thickness.text,
    'size': _sizeId == null ? '' : '$_sizeId',
    'quantity': _qty.text,
    'location': _location.text,
    'supplier': _supplier.text,
    'purchase_reference': _po.text,
    'length': _length.text,
    'width': _width.text,
  };

  void _changed() {
    _ctl.saveDraft(_values());
    if (_errors.errors.isNotEmpty) setState(() => _errors = FormErrors({}));
  }

  Future<void> _submit() async {
    if (_sending) return; // double tap
    final app = context.read<AppState>();
    final spec = FormSpec([
      ..._spec.fields.where((f) => f.key != 'thickness' && f.key != 'quantity'),
      FieldSpec('thickness', 'Thickness (mm)', mandatory: true, validators: [Rules.decimal(min: 0, minExclusive: true)]),
      FieldSpec('quantity', 'Quantity (sheets)', mandatory: true, validators: [Rules.wholeNumber(min: 1)]),
    ]);
    final ctl = SubmitController(spec: spec, drafts: app.drafts, draftKey: 'sheet_stock');
    final v = _values();
    if (_sizeId == -1) {
      final custom = FormSpec([
        FieldSpec('length', 'Length (mm)', mandatory: true, validators: [Rules.decimal(min: 0, minExclusive: true)]),
        FieldSpec('width', 'Width (mm)', mandatory: true, validators: [Rules.decimal(min: 0, minExclusive: true)]),
      ]).validate(v);
      if (!custom.ok) {
        setState(() => _errors = custom.merge(spec.validate({...v, 'size': '-1'})));
        return;
      }
    }
    setState(() => _sending = true);
    final out = await ctl.submit(v, () => app.api.addSheetStock({
      'material_id': _materialId,
      'thickness_mm': _thickness.text.trim().replaceAll(',', '.'),
      if (_sizeId != null && _sizeId != -1) 'sheet_size_id': _sizeId,
      if (_sizeId == -1) 'length_mm': _length.text.trim(),
      if (_sizeId == -1) 'width_mm': _width.text.trim(),
      'quantity': _qty.text.trim(),
      'location': _location.text.trim().isEmpty ? 'Main Store' : _location.text.trim(),
      'supplier': _supplier.text.trim(),
      'purchase_reference': _po.text.trim(),
      'kind': _po.text.trim().isEmpty ? 'receipt' : 'purchase',
    }));
    if (!mounted) return;
    setState(() => _sending = false);
    if (out.ok) {
      Navigator.pop(context, true);
      toast(context, 'Stock added');
    } else {
      setState(() {
        _errors = out.errors ?? FormErrors({});
        _banner = out.status == SubmitStatus.networkError ? 'Adding stock needs a live connection to the factory server. Your entries are kept.' : (_errors[''] ?? 'Please correct the highlighted fields.');
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final m = _material;
    final range = m == null ? '' : 'Allowed ${_n(m['min_thickness_mm'])} - ${_n(m['max_thickness_mm'])} mm';
    final configured = m == null ? <num>[] : (m['thicknesses_mm'] as List? ?? []).map((e) => asDouble(e)).toList();
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 20),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('ADD SHEET STOCK', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
          const Text('Stock is only added on the server - this needs a live connection.', style: TextStyle(color: Palette.muted, fontSize: 12)),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(isExpanded: true, 
            value: _family,
            decoration: InputDecoration(labelText: 'Material *', errorText: _errors['material']),
            items: [for (final f in _fams) DropdownMenuItem(value: asStr(f['family']), child: Text(asStr(f['family'])))],
            onChanged: (v) => setState(() {
              _family = v;
              _materialId = _grades.length == 1 ? asInt(_grades.first['material_id']) : null;
              _changed();
            }),
          ),
          const SizedBox(height: 10),
          DropdownButtonFormField<int>(isExpanded: true, 
            value: _materialId,
            decoration: InputDecoration(labelText: 'Grade *', errorText: _errors['grade']),
            items: [for (final g in _grades) DropdownMenuItem(value: asInt(g['material_id']), child: Text(asStr(g['grade']).isEmpty ? asStr(g['name']) : asStr(g['grade'])))],
            onChanged: (v) => setState(() {
              _materialId = v;
              _changed();
            }),
          ),
          const SizedBox(height: 10),
          Field('Thickness (mm) *', _thickness, keyboard: const TextInputType.numberWithOptions(decimal: true), error: _errors['thickness'], onChanged: (_) => _changed()),
          if (range.isNotEmpty) Text(range, style: const TextStyle(color: Palette.muted, fontSize: 12)),
          if (configured.isNotEmpty)
            Wrap(spacing: 6, children: [
              for (final t in configured)
                ActionChip(label: Text(_n(t)), onPressed: () {
                  setState(() => _thickness.text = _n(t));
                  _changed();
                }),
            ]),
          const SizedBox(height: 10),
          DropdownButtonFormField<int>(isExpanded: true, 
            value: _sizeId,
            decoration: InputDecoration(labelText: 'Sheet size *', errorText: _errors['size']),
            items: [
              for (final s in _sizes) DropdownMenuItem(value: asInt(s['id']), child: Text('${asStr(s['name'])}  (${_n(s['length_mm'])} x ${_n(s['width_mm'])} mm)')),
              const DropdownMenuItem(value: -1, child: Text('Custom size (mm)...')),
            ],
            onChanged: (v) => setState(() {
              _sizeId = v;
              _changed();
            }),
          ),
          if (_sizeId == -1) ...[
            const SizedBox(height: 10),
            Row(children: [
              Expanded(child: Field('Length (mm) *', _length, keyboard: TextInputType.number, error: _errors['length'], onChanged: (_) => _changed())),
              const SizedBox(width: 10),
              Expanded(child: Field('Width (mm) *', _width, keyboard: TextInputType.number, error: _errors['width'], onChanged: (_) => _changed())),
            ]),
          ],
          const SizedBox(height: 10),
          Field('Quantity (sheets) *', _qty, keyboard: TextInputType.number, error: _errors['quantity'], onChanged: (_) => _changed()),
          Field('Warehouse / location', _location, onChanged: (_) => _changed()),
          Field('Supplier (optional)', _supplier, onChanged: (_) => _changed()),
          Field('Purchase reference (optional)', _po, onChanged: (_) => _changed()),
          if (_banner != null) Padding(padding: const EdgeInsets.only(bottom: 8), child: Text(_banner!, style: const TextStyle(color: Palette.red))),
          SizedBox(width: double.infinity, child: FilledButton(onPressed: _sending ? null : _submit, child: Text(_sending ? 'ADDING...' : 'ADD TO STOCK'))),
        ]),
      ),
    );
  }
}

// ---------------------------------------------------------------------------------------------- ISSUE TO DEPARTMENT
Future<bool?> showIssueSheets(BuildContext context, Map<String, dynamic> item) => showDialog<bool>(context: context, builder: (_) => _IssueDialog(item: item));

class _IssueDialog extends StatefulWidget {
  const _IssueDialog({required this.item});
  final Map<String, dynamic> item;
  @override
  State<_IssueDialog> createState() => _IssueDialogState();
}

class _IssueDialogState extends State<_IssueDialog> {
  final _qty = TextEditingController();
  final _purpose = TextEditingController();
  final _order = TextEditingController();
  List<Map<String, dynamic>> _depts = [];
  int? _dept;
  FormErrors _errors = FormErrors({});
  String? _banner;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    context.read<AppState>().api.get('/departments', query: {'include_inactive': false}).then((d) {
      if (mounted) setState(() => _depts = asMapList(d));
    }).catchError((_) {});
  }

  Future<void> _go() async {
    final app = context.read<AppState>();
    final spec = FormSpec([
      FieldSpec('quantity', 'Quantity', mandatory: true, validators: [Rules.wholeNumber(min: 1)]),
      const FieldSpec('department', 'Department', mandatory: true),
      FieldSpec('purpose', 'Purpose', mandatory: true, validators: [(v) => v.length < 3 ? 'at least 3 characters' : null]),
    ]);
    final ctl = SubmitController(spec: spec, drafts: app.drafts, draftKey: 'issue:${widget.item['item_id']}');
    setState(() => _busy = true);
    final out = await ctl.submit({'quantity': _qty.text, 'department': _dept?.toString() ?? '', 'purpose': _purpose.text}, () async {
      Map<String, dynamic>? orderBy;
      if (_order.text.trim().isNotEmpty) {
        final r = asMapList(await app.api.get('/orders', query: {'search': _order.text.trim()}));
        orderBy = r.where((o) => o['order_number'] == _order.text.trim()).cast<Map<String, dynamic>?>().firstOrNull;
        if (orderBy == null) throw ApiException(422, 'Order ${_order.text.trim()} not found', null);
      }
      return app.api.issueSheets({
        'item_id': widget.item['item_id'],
        'quantity': _qty.text.trim(),
        'department_id': _dept,
        'purpose': _purpose.text.trim(),
        if (orderBy != null) 'order_id': orderBy['id'],
      });
    });
    if (!mounted) return;
    setState(() => _busy = false);
    if (out.ok) {
      Navigator.pop(context, true);
      toast(context, 'Issued');
    } else {
      setState(() {
        _errors = out.errors ?? FormErrors({});
        _banner = out.status == SubmitStatus.networkError ? 'Issuing stock needs a live connection. Your entries are kept.' : _errors[''];
      });
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text('Issue ${asStr(widget.item['material'])} ${_n(widget.item['thickness_mm'])} mm'),
    content: SingleChildScrollView(
      child: Column(mainAxisSize: MainAxisSize.min, children: [
        Text('Available: ${_n(widget.item['available_quantity'])} sheets', style: const TextStyle(color: Palette.muted)),
        const SizedBox(height: 10),
        DropdownButtonFormField<int>(isExpanded: true, 
          value: _dept,
          decoration: InputDecoration(labelText: 'Department *', errorText: _errors['department']),
          items: [for (final d in _depts) DropdownMenuItem(value: asInt(d['id']), child: Text(asStr(d['name'])))],
          onChanged: (v) => setState(() => _dept = v),
        ),
        const SizedBox(height: 10),
        Field('Quantity (sheets) *', _qty, keyboard: TextInputType.number, error: _errors['quantity']),
        Field('Purpose *', _purpose, error: _errors['purpose']),
        Field('Order number (optional)', _order),
        if (_banner != null) Text(_banner!, style: const TextStyle(color: Palette.red)),
      ]),
    ),
    actions: [
      TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
      FilledButton(onPressed: _busy ? null : _go, child: const Text('ISSUE')),
    ],
  );
}

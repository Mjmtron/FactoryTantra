import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/forms/form_rules.dart';
import '../../core/forms/submit_controller.dart';
import '../../core/util/json_util.dart';
import '../../core/v21/v21_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// DEFAULT TASK PREFERENCES of one employee (owner/admin). Preferences only RANK people who are already eligible for a
/// stage (by job title or department); they never make someone eligible and are ignored for urgent tasks.
class PreferencesScreen extends StatefulWidget {
  const PreferencesScreen({super.key, required this.userId, required this.name});
  final int userId;
  final String name;
  @override
  State<PreferencesScreen> createState() => _PreferencesScreenState();
}

class _PreferencesScreenState extends State<PreferencesScreen> {
  static const _spec = FormSpec([FieldSpec('max', 'Maximum active tasks', mandatory: true, validators: [])]);
  final _max = TextEditingController(text: '5');
  final _workstation = TextEditingController();
  List<Map<String, dynamic>> _processes = [];
  int? _primary, _secondary;
  final Set<int> _other = {};
  bool _auto = true;
  String _availability = 'available';
  bool _loading = true, _busy = false;
  String? _error, _maxError;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final app = context.read<AppState>();
    try {
      final p = await app.api.getPreferences(widget.userId);
      final procs = asMapList(await app.api.get('/processes'));
      if (!mounted) return;
      setState(() {
        // Enabled processes only, de-duplicated by id (a Dropdown asserts on duplicate item values).
        final seen = <int>{};
        _processes = procs.where((x) => asBool(x['is_enabled'], true) && seen.add(asInt(x['id']))).toList();
        // A saved preference can point at a process that is now disabled/removed. It is not in the dropdown any more,
        // so keep only ids that still exist - otherwise DropdownButton asserts "exactly one item with value".
        int? valid(dynamic v) => v == null || !seen.contains(asInt(v)) ? null : asInt(v);
        _primary = valid(p['primary_process_id']);
        _secondary = valid(p['secondary_process_id']);
        _other
          ..clear()
          ..addAll((p['other_process_ids'] as List? ?? []).map(asInt).where(seen.contains));
        _auto = asBool(p['auto_assign_enabled'], true);
        _max.text = '${asInt(p['max_active_tasks'], 5)}';
        _workstation.text = asStr(p['preferred_workstation']);
        _availability = asStr(p['availability'], 'available');
        _loading = false;
      });
    } catch (e) {
      if (mounted) setState(() {
        _error = errText(e);
        _loading = false;
      });
    }
  }

  Future<void> _save() async {
    final n = int.tryParse(_max.text.trim());
    if (n == null || n < 1 || n > 50) {
      setState(() => _maxError = 'Enter a whole number from 1 to 50');
      return;
    }
    setState(() {
      _maxError = null;
      _busy = true;
    });
    final app = context.read<AppState>();
    final ok = await runGuarded(context, () async {
      await app.api.savePreferences(widget.userId, {
        'primary_process_id': _primary,
        'secondary_process_id': _secondary,
        'other_process_ids': _other.toList(),
        'preferred_workstation': _workstation.text.trim(),
        'auto_assign_enabled': _auto,
        'max_active_tasks': n,
      });
    }, success: 'Preferences saved');
    if (!mounted) return;
    setState(() => _busy = false);
    if (ok) Navigator.of(context).pop();
  }

  Widget _picker(String label, int? value, ValueChanged<int?> onChanged) => Padding(
    padding: const EdgeInsets.only(bottom: 12),
    child: DropdownButtonFormField<int?>(isExpanded: true, 
      value: _processes.any((p) => asInt(p['id']) == value) ? value : null,
      decoration: InputDecoration(labelText: label),
      items: [
        const DropdownMenuItem<int?>(value: null, child: Text('None')),
        for (final p in _processes) DropdownMenuItem<int?>(value: asInt(p['id']), child: Text(asStr(p['name']))),
      ],
      onChanged: onChanged,
    ),
  );

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text('Task preferences - ${widget.name}')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? ErrorView(_error!, onRetry: () {
                  setState(() {
                    _loading = true;
                    _error = null;
                  });
                  _load();
                })
              : ListView(
                  padding: const EdgeInsets.all(16),
                  children: [
                    const Text('DEFAULT TASK PREFERENCES', style: TextStyle(color: Palette.muted, fontWeight: FontWeight.w800, letterSpacing: 1.2)),
                    const SizedBox(height: 4),
                    const Text('They only rank people who are already eligible for a stage. They never override skill or department rules.',
                        style: TextStyle(color: Palette.muted, fontSize: 12)),
                    const SizedBox(height: 14),
                    _picker('Primary preferred task', _primary, (v) => setState(() => _primary = v)),
                    _picker('Secondary preferred task', _secondary, (v) => setState(() => _secondary = v)),
                    const Text('Other eligible manufacturing processes'),
                    Wrap(spacing: 8, children: [
                      for (final p in _processes)
                        FilterChip(
                          label: Text(asStr(p['name'])),
                          selected: _other.contains(asInt(p['id'])),
                          onSelected: (s) => setState(() => s ? _other.add(asInt(p['id'])) : _other.remove(asInt(p['id']))),
                        ),
                    ]),
                    const SizedBox(height: 14),
                    Field('Preferred workstation (optional)', _workstation),
                    Field('${_spec.fields.first.displayLabel}', _max, keyboard: TextInputType.number, error: _maxError),
                    SwitchListTile(
                      value: _auto,
                      onChanged: (v) => setState(() => _auto = v),
                      title: const Text('Automatic task assignment'),
                      subtitle: const Text('Off: this person only gets tasks assigned by hand or claimed by themselves.'),
                    ),
                    ListTile(contentPadding: EdgeInsets.zero, title: const Text('Current availability'), trailing: Text(_availability.replaceAll('_', ' '))),
                    const SizedBox(height: 10),
                    FilledButton(onPressed: _busy ? null : _save, child: Text(_busy ? 'SAVING...' : 'SAVE PREFERENCES')),
                  ],
                ),
    );
  }
}

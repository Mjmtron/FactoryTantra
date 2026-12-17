import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/widgets.dart';

/// Company management. With [pick] true it is the searchable picker of the order form:
/// tapping (or adding) a company returns it to the caller.
class CompanyScreen extends StatefulWidget {
  const CompanyScreen({super.key, this.pick = false});
  final bool pick;
  @override
  State<CompanyScreen> createState() => _CompanyScreenState();
}

class _CompanyScreenState extends State<CompanyScreen> {
  String _q = '';
  List<Map<String, dynamic>> _all = [];

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() => runGuarded(context, () async {
        final rows = asMapList(await context.read<AppState>().api.get('/companies'));
        if (mounted) setState(() => _all = rows);
      });

  /// Add (co == null) or rename.
  Future<void> _edit([Map<String, dynamic>? co]) async {
    final app = context.read<AppState>();
    final name = TextEditingController(text: co == null ? _q.trim() : asStr(co['name']));
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text(co == null ? 'Add company' : 'Rename company'),
        content: Field('Company name', name),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Save')),
        ],
      ),
    );
    if (ok != true || !mounted || name.text.trim().isEmpty) return;
    Map<String, dynamic>? saved;
    await runGuarded(context, () async {
      final body = {'name': name.text.trim()};
      final res = co == null
          ? await app.api.post('/companies', body)
          : await app.api.patch('/companies/${asInt(co['id'])}', body);
      saved = Map<String, dynamic>.from(res as Map);
    });
    if (!mounted) return;
    if (widget.pick && saved != null) {
      Navigator.pop(context, saved);
    } else {
      await _load();
    }
  }

  Future<void> _toggle(Map<String, dynamic> co) async {
    final api = context.read<AppState>().api;
    final active = co['is_active'] != false;
    if (active) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
          title: Text('Remove ${asStr(co['name'])}?'),
          content: const Text('A company with orders is archived and its orders keep the name. An unused one is deleted.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Remove')),
          ],
        ),
      );
      if (ok != true || !mounted) return;
    }
    await runGuarded(context, () async {
      if (active) {
        await api.delete('/companies/${asInt(co['id'])}');
      } else {
        await api.patch('/companies/${asInt(co['id'])}', {'is_active': true});
      }
    });
    if (mounted) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final canWrite = context.read<AppState>().can('orders.write');
    final rows = _all
        .where((c) => asStr(c['name']).toLowerCase().contains(_q.trim().toLowerCase()))
        .where((c) => !widget.pick || c['is_active'] != false)
        .toList();
    return Scaffold(
      appBar: AppBar(title: Text(widget.pick ? 'Choose company' : 'Companies')),
      floatingActionButton: canWrite
          ? FloatingActionButton.extended(onPressed: _edit, icon: const Icon(Icons.add), label: const Text('ADD COMPANY'))
          : null,
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(12),
            child: TextField(
              decoration: const InputDecoration(hintText: 'Search company', prefixIcon: Icon(Icons.search)),
              onChanged: (v) => setState(() => _q = v),
            ),
          ),
          Expanded(
            child: ListView(
              padding: const EdgeInsets.only(bottom: 90),
              children: [
                for (final co in rows)
                  ListTile(
                    title: Text(asStr(co['name'])),
                    subtitle: co['is_active'] == false ? const Text('Archived') : null,
                    onTap: widget.pick ? () => Navigator.pop(context, co) : null,
                    trailing: widget.pick || !canWrite
                        ? null
                        : Row(mainAxisSize: MainAxisSize.min, children: [
                            IconButton(icon: const Icon(Icons.edit), tooltip: 'Rename', onPressed: () => _edit(co)),
                            IconButton(
                              icon: Icon(co['is_active'] == false ? Icons.unarchive : Icons.delete_outline),
                              tooltip: co['is_active'] == false ? 'Restore' : 'Remove',
                              onPressed: () => _toggle(co),
                            ),
                          ]),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

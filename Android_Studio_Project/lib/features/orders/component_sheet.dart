import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/models/models.dart';
import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import 'attachments_sheet.dart';

Future<void> showAddComponentSheet(BuildContext context, int suborderId) async {
  final app = context.read<AppState>();
  final materials = asMapList(await app.api.get('/materials'));
  if (!context.mounted) return;
  final name = TextEditingController();
  final drawing = TextEditingController();
  final qty = TextEditingController(text: '1');
  final thick = TextEditingController();
  final len = TextEditingController();
  final wid = TextEditingController();
  int? material;
  bool bending = false;
  final ok = await showDialog<bool>(
    context: context,
    builder: (c) => StatefulBuilder(
      builder: (c, set) => AlertDialog(
        title: const Text('New component'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Field('Component name', name),
              Field('Drawing number', drawing),
              DropdownButtonFormField<int>(isExpanded: true, 
                initialValue: material,
                decoration: const InputDecoration(labelText: 'Material'),
                items: [
                  for (final m in materials) DropdownMenuItem(value: asInt(m['id']), child: Text(asStr(m['name']))),
                ],
                onChanged: (v) => set(() => material = v),
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(child: Field('Thickness mm', thick, keyboard: TextInputType.number)),
                  const SizedBox(width: 8),
                  Expanded(child: Field('Quantity', qty, keyboard: TextInputType.number)),
                ],
              ),
              Row(
                children: [
                  Expanded(child: Field('Length mm', len, keyboard: TextInputType.number)),
                  const SizedBox(width: 8),
                  Expanded(child: Field('Width mm', wid, keyboard: TextInputType.number)),
                ],
              ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(bending ? 'BENDING REQUIRED' : 'BENDING NOT REQUIRED'),
                value: bending,
                onChanged: (v) => set(() => bending = v),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Add')),
        ],
      ),
    ),
  );
  if (ok != true || !context.mounted || name.text.trim().isEmpty) return;
  await runGuarded(context, () async {
    num? n(TextEditingController c) => num.tryParse(c.text.trim());
    await app.api.post('/suborders/$suborderId/components', {
      'name': name.text.trim(),
      'drawing_number': drawing.text.trim(),
      'required_qty': int.tryParse(qty.text.trim()) ?? 1,
      'bending_required': bending,
      if (material != null) 'material_id': material,
      if (n(thick) != null) 'thickness_mm': n(thick),
      if (n(len) != null) 'length_mm': n(len),
      if (n(wid) != null) 'width_mm': n(wid),
    });
    app.tick++;
  }, success: 'Component added with the default workflow');
}

/// Component detail: its own workflow with live status per step. Authorised users can add/disable steps.
Future<void> showComponentSheet(BuildContext context, int componentId) {
  return showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    backgroundColor: Palette.surface,
    shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(22))),
    builder: (_) => DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.75,
      maxChildSize: 0.95,
      builder: (c, scroll) => _ComponentBody(componentId: componentId, controller: scroll),
    ),
  );
}

class _ComponentBody extends StatelessWidget {
  const _ComponentBody({required this.componentId, required this.controller});
  final int componentId;
  final ScrollController controller;

  Future<void> _addStep(BuildContext context, ComponentItem comp) async {
    final app = context.read<AppState>();
    final procs = asMapList(await app.api.get('/processes'));
    final have = comp.steps.map((s) => s.process).toSet();
    final options = procs.where((p) => asBool(p['is_enabled'], true) && !have.contains(asStr(p['name']))).toList();
    if (!context.mounted) return;
    if (options.isEmpty) {
      toast(context, 'All available stages are already in this workflow');
      return;
    }
    final id = await showDialog<int>(
      context: context,
      builder: (d) => SimpleDialog(
        title: const Text('Add stage to this component'),
        children: [
          for (final p in options)
            SimpleDialogOption(onPressed: () => Navigator.pop(d, asInt(p['id'])), child: Text(asStr(p['name']))),
        ],
      ),
    );
    if (id != null && context.mounted) {
      await runGuarded(context, () async {
        await app.api.post('/components/$componentId/workflow/steps', {'process_id': id});
        app.tick++;
      }, success: 'Stage added');
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<ComponentItem>(
      load: () async => ComponentItem.fromJson((await app.api.get('/components/$componentId')) as Map<String, dynamic>),
      builder: (context, comp, refresh) => ListView(
        controller: controller,
        padding: const EdgeInsets.all(18),
        children: [
          Text(comp.name, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w900)),
          Text(
            '${comp.drawingNumber}  |  required ${comp.requiredQty}  |  done ${comp.completedQty}',
            style: const TextStyle(color: Palette.muted),
          ),
          const SizedBox(height: 10),
          GameBar(value: comp.progressPct / 100),
          const SizedBox(height: 10),
          _BendingBanner(comp: comp, canEdit: app.can('workflow.configure'), componentId: componentId),
          if (comp.statusLabel.isNotEmpty)
            Padding(padding: const EdgeInsets.only(top: 6), child: Text('Status: ${comp.statusLabel}', style: const TextStyle(color: Palette.muted))),
          if (comp.workflow.isNotEmpty)
            Padding(padding: const EdgeInsets.only(top: 4), child: Text(comp.workflow.join('  ->  '), style: const TextStyle(fontSize: 12))),
          const SizedBox(height: 10),
          Align(
            alignment: Alignment.centerLeft,
            child: OutlinedButton.icon(
              onPressed: () => showAttachmentsSheet(
                context,
                ownerType: 'component',
                ownerId: comp.id,
                title: 'Drawings - ${comp.name}',
              ),
              icon: const Icon(Icons.architecture),
              label: const Text('DRAWINGS & FILES'),
            ),
          ),
          const SizedBox(height: 16),
          Row(
            children: [
              const Text(
                'WORKFLOW',
                style: TextStyle(color: Palette.muted, fontWeight: FontWeight.w800, letterSpacing: 1.1, fontSize: 12),
              ),
              const Spacer(),
              if (app.can('workflow.configure'))
                TextButton.icon(
                  onPressed: () => _addStep(context, comp),
                  icon: const Icon(Icons.add),
                  label: const Text('Add stage'),
                ),
            ],
          ),
          for (final s in comp.steps)
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(
                s.enabled ? Icons.circle : Icons.circle_outlined,
                size: 14,
                color: s.enabled ? statusColor(s.status) : Palette.muted,
              ),
              title: Text(s.process, style: TextStyle(decoration: s.enabled ? null : TextDecoration.lineThrough)),
              subtitle: Text(
                '${s.completed}/${s.required}${!s.canStart && s.enabled && s.status != 'completed' ? '  |  ${s.blockedReason}' : ''}',
                style: const TextStyle(fontSize: 12),
              ),
              trailing: app.can('workflow.configure')
                  ? Switch(
                      value: s.enabled,
                      onChanged: (v) async {
                        await runGuarded(context, () async {
                          await app.api.put('/components/$componentId/workflow/steps/${s.id}/enabled', {'enabled': v});
                          app.tick++;
                        });
                      },
                    )
                  : StatusChip(s.status),
            ),
        ],
      ),
    );
  }
}

/// v3.1: the part's own bending decision, clearly labelled, with a switch for authorised users. Switching it changes only THIS part.
class _BendingBanner extends StatelessWidget {
  const _BendingBanner({required this.comp, required this.canEdit, required this.componentId});
  final ComponentItem comp;
  final bool canEdit;
  final int componentId;

  @override
  Widget build(BuildContext context) {
    final on = comp.bendingRequired;
    final color = on ? Palette.amber : Palette.muted;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: color.withOpacity(0.15),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: color.withOpacity(0.6)),
      ),
      child: Row(children: [
        Icon(on ? Icons.turn_right : Icons.block, color: color),
        const SizedBox(width: 8),
        Expanded(child: Text(on ? 'BENDING REQUIRED' : 'BENDING NOT REQUIRED', style: TextStyle(color: color, fontWeight: FontWeight.w900))),
        if (canEdit)
          Switch(
            value: on,
            onChanged: (v) async {
              final app = context.read<AppState>();
              await runGuarded(context, () async {
                await app.api.put('/components/$componentId/bending', {'required': v});
                app.tick++;
              }, success: v ? 'Bending added to this part' : 'Bending removed from this part');
            },
          ),
      ]),
    );
  }
}

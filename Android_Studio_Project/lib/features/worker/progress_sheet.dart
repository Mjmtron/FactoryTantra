import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/models/models.dart';
import '../../core/network/api_exception.dart';
import '../../core/sync/sync_engine.dart';
import '../../core/util/progress_math.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Bottom sheet to record production on one task: quantities, rejects (remake / subtract), note.
/// Shows the resulting totals live using ProgressMath; the server re-validates on submit.
Future<void> showProgressSheet(BuildContext context, TaskItem task) {
  return showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    backgroundColor: Palette.surface,
    shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(22))),
    builder: (_) => Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: _ProgressSheet(task: task),
    ),
  );
}

class _ProgressSheet extends StatefulWidget {
  const _ProgressSheet({required this.task});
  final TaskItem task;
  @override
  State<_ProgressSheet> createState() => _ProgressSheetState();
}

class _ProgressSheetState extends State<_ProgressSheet> {
  final _done = TextEditingController(text: '0');
  final _rej = TextEditingController(text: '0');
  final _note = TextEditingController();
  String _mode = 'remake';
  bool _busy = false;
  String? _error;

  int _n(TextEditingController c) => int.tryParse(c.text.trim()) ?? 0;

  void _bump(int by) {
    final v = (_n(_done) + by).clamp(0, 1000000);
    setState(() => _done.text = '$v');
  }

  Future<void> _submit() async {
    final t = widget.task;
    final done = _n(_done), rej = _n(_rej);
    final err = ProgressMath.validate(pending: t.pendingQty, delta: done, rejected: rej);
    if (err != null) {
      setState(() => _error = err);
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    final app = context.read<AppState>();
    try {
      final r = await app.sync.submitProgress(
        t.id,
        ProgressInput(completed: done, rejected: rej, rejectionMode: _mode, note: _note.text.trim()),
      );
      if (!mounted) return;
      Navigator.of(context).pop();
      toast(context, r.queued ? 'Saved on this phone - will sync when online' : 'Saved  +${r.xpAwarded} XP');
      if (!r.queued) {
        app.tick++;
        app.reloadProfile();
      }
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = widget.task;
    final rej = _n(_rej);
    final p = ProgressMath.preview(
      required: t.requiredQty,
      completed: t.completedQty,
      delta: _n(_done),
      writtenOff: t.requiredQty - t.effectiveRequired,
      newWrittenOff: _mode == 'subtract' ? rej : 0,
    );
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('${t.stage} - ${t.component}', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
            Text('${t.orderNumber}  |  ${t.drawingNumber}', style: const TextStyle(color: Palette.muted)),
            const SizedBox(height: 14),
            Row(
              children: [Expanded(child: Field('Completed now', _done, keyboard: TextInputType.number))],
            ),
            Wrap(
              spacing: 8,
              children: [
                for (final b in const [1, 5, 10, 25]) ActionChip(label: Text('+$b'), onPressed: () => _bump(b)),
                ActionChip(label: const Text('Clear'), onPressed: () => setState(() => _done.text = '0')),
              ],
            ),
            const SizedBox(height: 12),
            Field('Rejected pieces', _rej, keyboard: TextInputType.number),
            if (rej > 0)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'remake', label: Text('Make again')),
                    ButtonSegment(value: 'subtract', label: Text('Remove from order')),
                  ],
                  selected: {_mode},
                  onSelectionChanged: (v) => setState(() => _mode = v.first),
                ),
              ),
            Field('Note (optional)', _note, lines: 2),
            SectionCard(
              title: 'Result after saving',
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  GameBar(value: p.percent / 100, color: p.overproduction ? Palette.red : Palette.teal),
                  const SizedBox(height: 8),
                  Text(
                    'Completed ${p.completed} of ${p.target}   |   Remaining ${p.pending}   |   ${p.percent.toStringAsFixed(0)}%',
                  ),
                  if (p.overproduction)
                    const Text('More than required - not allowed', style: TextStyle(color: Palette.red)),
                ],
              ),
            ),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(top: 10),
                child: Text(_error!, style: const TextStyle(color: Palette.red)),
              ),
            const SizedBox(height: 14),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: _busy ? null : _submit,
                child: Text(_busy ? 'SAVING...' : 'SAVE PROGRESS'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

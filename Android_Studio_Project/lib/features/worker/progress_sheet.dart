import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/forms/form_rules.dart';
import '../../core/forms/submit_controller.dart';
import '../../core/models/models.dart';
import '../../core/util/json_util.dart';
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
  int? _machineId;
  List<Map<String, dynamic>> _machines = [];
  FormErrors _errors = FormErrors({});
  String? _banner;
  late final SubmitController _ctl;

  FormSpec get _spec => FormSpec([
    FieldSpec('completed', 'Completed now', mandatory: true, validators: [Rules.wholeNumber(min: 0)]),
    FieldSpec('rejected', 'Rejected pieces', validators: [Rules.wholeNumber(min: 0)]),
    FieldSpec('machine', 'Machine', mandatory: widget.task.machineRequired),
    FieldSpec('note', 'Note', validators: [Rules.maxLength(500)]),
  ]);

  @override
  void initState() {
    super.initState();
    final app = context.read<AppState>();
    _ctl = SubmitController(spec: _spec, drafts: app.drafts, draftKey: 'progress:${widget.task.id}');
    _machineId = widget.task.machineId;
    _restore();
    _loadMachines(app);
  }

  /// Entries typed earlier (failed save, lost signal, app closed) come back exactly as they were.
  Future<void> _restore() async {
    final d = await _ctl.restoreDraft();
    if (d == null || !mounted) return;
    setState(() {
      _done.text = d['completed'] ?? '0';
      _rej.text = d['rejected'] ?? '0';
      _note.text = d['note'] ?? '';
      _mode = d['mode'] ?? 'remake';
      final m = int.tryParse(d['machine'] ?? '');
      if (m != null) _machineId = m;
    });
  }

  Future<void> _loadMachines(AppState app) async {
    try {
      final m = asMapList(await app.api.get('/machines'));
      if (mounted) setState(() => _machines = m.where((x) => asStr(x['status'], 'operational') != 'retired').toList());
    } catch (_) {
      // offline: the machine list is unavailable; a previously chosen machine id is still sent
    }
  }

  Map<String, String> _values() => {
    'completed': _done.text,
    'rejected': _rej.text,
    'machine': _machineId?.toString() ?? '',
    'note': _note.text,
    'mode': _mode,
  };

  void _edited() {
    _ctl.saveDraft(_values()); // keep every keystroke-level change as a draft
    if (_errors.errors.isNotEmpty || _banner != null) setState(() => _banner = null);
  }

  int _n(TextEditingController c) => int.tryParse(c.text.trim()) ?? 0;

  void _bump(int by) {
    final v = (_n(_done) + by).clamp(0, 1000000);
    setState(() => _done.text = '$v');
    _edited();
  }

  Future<void> _submit() async {
    final t = widget.task;
    final done = _n(_done), rej = _n(_rej);
    final app = context.read<AppState>();
    setState(() {
      _banner = null;
      _errors = FormErrors({});
    });
    final out = await _ctl.submit(_values(), () async {
      // the quantity rules the server also enforces, checked first so the user is told immediately
      final err = ProgressMath.validate(pending: t.pendingQty, delta: done, rejected: rej);
      if (err != null) throw ApiException(422, err, {'detail': [{'loc': ['body', 'completed'], 'msg': err}]});
      return app.sync.submitProgress(
        t.id,
        ProgressInput(completed: done, rejected: rej, rejectionMode: _mode, note: _note.text.trim(), machineId: _machineId),
      );
    });
    if (!mounted) return;
    switch (out.status) {
      case SubmitStatus.success:
        final r = out.result as SubmitResult;
        final messenger = ScaffoldMessenger.of(context); // kept before the sheet closes so the UNDO bar outlives it
        Navigator.of(context).pop();
        if (r.queued) {
          toast(context, 'Saved on this phone - will sync when online');
        } else {
          app.tick++;
          app.reloadProfile();
          showUndoBar(messenger, app, r);
        }
      case SubmitStatus.duplicate:
        break; // a second tap while sending is ignored
      case SubmitStatus.invalid:
      case SubmitStatus.rejected:
      case SubmitStatus.networkError:
        setState(() {
          _errors = out.errors ?? FormErrors({});
          _banner = out.status == SubmitStatus.networkError
              ? out.message
              : (_errors['']?.isNotEmpty == true ? _errors[''] : (out.errors?.errors.length ?? 0) > 1 ? 'Please correct the highlighted fields.' : null);
        });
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
            Field(_spec.field('completed')!.displayLabel, _done,
                keyboard: TextInputType.number, error: _errors['completed'], onChanged: (_) => _edited()),
            Wrap(
              spacing: 8,
              children: [
                for (final b in const [1, 5, 10, 25]) ActionChip(label: Text('+$b'), onPressed: () => _bump(b)),
                ActionChip(
                  label: const Text('Clear'),
                  onPressed: () {
                    setState(() => _done.text = '0');
                    _edited();
                  },
                ),
              ],
            ),
            const SizedBox(height: 12),
            Field(_spec.field('rejected')!.displayLabel, _rej,
                keyboard: TextInputType.number, error: _errors['rejected'], onChanged: (_) {
                  _edited();
                  setState(() {});
                }),
            if (rej > 0)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'remake', label: Text('Make again')),
                    ButtonSegment(value: 'subtract', label: Text('Remove from order')),
                  ],
                  selected: {_mode},
                  onSelectionChanged: (v) {
                    setState(() => _mode = v.first);
                    _edited();
                  },
                ),
              ),
            if (t.requiresMachine)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: DropdownButtonFormField<int>(isExpanded: true, 
                  value: _machines.any((m) => asInt(m['id']) == _machineId) ? _machineId : null,
                  decoration: InputDecoration(labelText: _spec.field('machine')!.displayLabel, errorText: _errors['machine']),
                  items: [for (final m in _machines) DropdownMenuItem(value: asInt(m['id']), child: Text(asStr(m['name'])))],
                  onChanged: (v) {
                    setState(() => _machineId = v);
                    _edited();
                  },
                ),
              ),
            Field(_spec.field('note')!.displayLabel + ' (optional)', _note, lines: 2, error: _errors['note'], onChanged: (_) => _edited()),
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
            if (_banner != null)
              Padding(
                padding: const EdgeInsets.only(top: 10),
                child: Text(_banner!, style: const TextStyle(color: Palette.red)),
              ),
            const SizedBox(height: 14),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: _ctl.busy ? null : _submit,
                child: Text(_ctl.busy ? 'SAVING...' : 'SAVE PROGRESS'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}


/// v4.3: "Saved +N XP" with an UNDO action that stays for the server's undo window (60 s). The server decides whether the
/// undo is still safe (someone else updated, next stage started, stock used ...) and the answer is shown as it is.
void showUndoBar(ScaffoldMessengerState messenger, AppState app, SubmitResult r) {
  final id = r.undoLogId;
  messenger
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(
      content: Text('Saved  +${r.xpAwarded} XP'),
      backgroundColor: Palette.surfaceHigh,
      behavior: SnackBarBehavior.floating,
      duration: Duration(seconds: id == null ? 4 : (r.undoSeconds > 0 ? r.undoSeconds : 60)),
      showCloseIcon: true,
      action: id == null
          ? null
          : SnackBarAction(
              label: 'UNDO',
              textColor: Palette.amber,
              onPressed: () async {
                try {
                  await app.api.post('/tasks/updates/$id/undo');
                  app.tick++;
                  app.reloadProfile();
                  messenger
                    ..hideCurrentSnackBar()
                    ..showSnackBar(const SnackBar(content: Text('Update undone'), behavior: SnackBarBehavior.floating));
                } on ApiException catch (e) {
                  messenger
                    ..hideCurrentSnackBar()
                    ..showSnackBar(SnackBar(content: Text(e.message), backgroundColor: Palette.red, behavior: SnackBarBehavior.floating));
                } catch (_) {
                  messenger
                    ..hideCurrentSnackBar()
                    ..showSnackBar(const SnackBar(content: Text('Could not undo - check your connection'), behavior: SnackBarBehavior.floating));
                }
              },
            ),
    ));
}

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v23/awi_rules.dart';
import '../../core/v23/v23_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// My recent production entries. Tap one to ask for a correction. Nothing is overwritten: a manager approves,
/// the original stays in the history and XP is adjusted by the difference.
class MyEntriesScreen extends StatelessWidget {
  const MyEntriesScreen({super.key, this.userId});
  final int? userId;

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('My entries')),
      body: AsyncView<List<Map<String, dynamic>>>(
        load: () => app.api.myEntries(limit: 40),
        builder: (context, rows, refresh) {
          if (rows.isEmpty) return const EmptyState('No production entries yet.', icon: Icons.edit_note);
          return ListView.separated(
            padding: const EdgeInsets.all(12),
            itemCount: rows.length + 1,
            separatorBuilder: (_, __) => const SizedBox(height: 8),
            itemBuilder: (_, i) {
              if (i == 0) {
                return const Padding(
                  padding: EdgeInsets.all(4),
                  child: Text(
                    'Made a mistake? Tap the entry and say what should have been entered. '
                    'Reporting a problem with a machine, material or drawing never costs you XP.',
                    style: TextStyle(color: Palette.muted, fontSize: 12),
                  ),
                );
              }
              final r = rows[i - 1];
              final status = r['correction_status'];
              final when = asDate(r['created_at'])?.toLocal();
              return Card(
                child: ListTile(
                  minVerticalPadding: 12,
                  title: Text('${asStr(r['component'])} - ${asStr(r['process'])}'),
                  subtitle: Text(
                    '${asInt(r['completed'])} done, ${asInt(r['rejected'])} rejected  -  +${asInt(r['xp_awarded'])} XP'
                    '${when == null ? '' : '\n${when.day}/${when.month} ${when.hour.toString().padLeft(2, '0')}:${when.minute.toString().padLeft(2, '0')}'}',
                  ),
                  isThreeLine: when != null,
                  trailing: status == null ? const Icon(Icons.edit_outlined) : StatusChip(asStr(status)),
                  onTap: status == 'pending'
                      ? () => toast(context, 'A correction for this entry is already waiting for a decision.')
                      : () async {
                          final sent = await showModalBottomSheet<bool>(
                            context: context,
                            isScrollControlled: true,
                            builder: (_) => CorrectionRequestSheet(entry: r),
                          );
                          if (sent == true) await refresh();
                        },
                ),
              );
            },
          );
        },
      ),
    );
  }
}

class CorrectionRequestSheet extends StatefulWidget {
  const CorrectionRequestSheet({super.key, required this.entry});
  final Map<String, dynamic> entry;
  @override
  State<CorrectionRequestSheet> createState() => _CorrectionRequestSheetState();
}

class _CorrectionRequestSheetState extends State<CorrectionRequestSheet> {
  late final TextEditingController _completed;
  late final TextEditingController _rejected;
  final _reason = TextEditingController();
  String? _class;
  String? _error;
  bool _busy = false;
  List<Map<String, dynamic>> _classes = [];

  static const _quick = ['Typed the wrong number', 'Entered twice', 'Counted again and it differs', 'Forgot to update earlier'];

  @override
  void initState() {
    super.initState();
    _completed = TextEditingController(text: '${asInt(widget.entry['completed'])}');
    _rejected = TextEditingController(text: '${asInt(widget.entry['rejected'])}');
    _loadClasses();
  }

  Future<void> _loadClasses() async {
    try {
      final c = await context.read<AppState>().api.errorClasses();
      if (mounted) setState(() => _classes = c);
    } catch (_) {
      // offline: the request needs the server anyway, the sheet just shows no choices
    }
  }

  @override
  void dispose() {
    _completed.dispose();
    _rejected.dispose();
    _reason.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    final msg = validateCorrection(
      originalCompleted: asInt(widget.entry['completed']),
      originalRejected: asInt(widget.entry['rejected']),
      completedText: _completed.text,
      rejectedText: _rejected.text,
      reason: _reason.text,
      errorClass: _class,
    );
    if (msg != null) {
      setState(() => _error = msg);
      return;
    }
    setState(() {
      _error = null;
      _busy = true;
    });
    final app = context.read<AppState>();
    final ok = await runGuarded(
      context,
      () => app.api.requestCorrection({
        'production_log_id': asInt(widget.entry['log_id']),
        'corrected_completed': int.parse(_completed.text.trim()),
        'corrected_rejected': int.parse(_rejected.text.trim()),
        'reason': _reason.text.trim(),
        'error_class': _class,
      }),
      success: 'Correction sent',
    );
    if (!mounted) return;
    setState(() => _busy = false);
    if (ok) Navigator.pop(context, true);
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.fromLTRB(16, 16, 16, 16 + MediaQuery.of(context).viewInsets.bottom),
      child: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Correct this entry', style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 4),
            Text('${asStr(widget.entry['component'])} - ${asStr(widget.entry['process'])}', style: const TextStyle(color: Palette.muted)),
            const SizedBox(height: 12),
            Row(children: [
              Expanded(child: Field('Done (should be)', _completed, keyboard: TextInputType.number)),
              const SizedBox(width: 10),
              Expanded(child: Field('Rejected (should be)', _rejected, keyboard: TextInputType.number)),
            ]),
            const Text('What happened?', style: TextStyle(color: Palette.muted, fontWeight: FontWeight.w700)),
            const SizedBox(height: 6),
            Wrap(spacing: 8, runSpacing: 6, children: [
              for (final c in _classes)
                ChoiceChip(
                  label: Text(asStr(c['label'])),
                  selected: _class == asStr(c['code']),
                  onSelected: (_) => setState(() => _class = asStr(c['code'])),
                ),
            ]),
            if (_class != null && isExternalCause(_class!))
              const Padding(
                padding: EdgeInsets.only(top: 6),
                child: Text('Outside your control - this will not reduce your XP.', style: TextStyle(color: Palette.green, fontSize: 12)),
              ),
            const SizedBox(height: 12),
            Wrap(spacing: 8, runSpacing: 6, children: [
              for (final q in _quick) ActionChip(label: Text(q), onPressed: () => setState(() => _reason.text = q)),
            ]),
            const SizedBox(height: 8),
            Field('Reason', _reason, lines: 2),
            if (_error != null) Padding(padding: const EdgeInsets.only(bottom: 8), child: Text(_error!, style: const TextStyle(color: Palette.red))),
            SizedBox(
              width: double.infinity,
              height: 52,
              child: FilledButton(onPressed: _busy ? null : _send, child: Text(_busy ? 'Sending...' : 'Send correction')),
            ),
          ],
        ),
      ),
    );
  }
}

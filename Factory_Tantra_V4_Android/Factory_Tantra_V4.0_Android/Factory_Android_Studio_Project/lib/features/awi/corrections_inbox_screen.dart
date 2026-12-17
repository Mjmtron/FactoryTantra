import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v23/awi_rules.dart';
import '../../core/v23/v23_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Manager view: correction requests waiting for a decision, and unusual-update flags to review.
/// A flag is a question, not an accusation - the wording and the "Dismiss" button reflect that.
class CorrectionsInboxScreen extends StatelessWidget {
  const CorrectionsInboxScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Corrections & flags'),
          bottom: const TabBar(tabs: [Tab(text: 'Corrections'), Tab(text: 'Flags')]),
        ),
        body: const TabBarView(children: [_CorrectionsTab(), _FlagsTab()]),
      ),
    );
  }
}

Future<String?> _askNote(BuildContext context, String title, {bool required = false}) async {
  final c = TextEditingController();
  final r = await showDialog<String>(
    context: context,
    builder: (d) => AlertDialog(
      title: Text(title),
      content: Field(required ? 'Reason (required)' : 'Note (optional)', c, lines: 2),
      actions: [
        TextButton(onPressed: () => Navigator.pop(d), child: const Text('Cancel')),
        FilledButton(
          onPressed: () {
            if (required && c.text.trim().isEmpty) return;
            Navigator.pop(d, c.text.trim());
          },
          child: const Text('OK'),
        ),
      ],
    ),
  );
  c.dispose();
  return r;
}

class _CorrectionsTab extends StatelessWidget {
  const _CorrectionsTab();
  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<List<Map<String, dynamic>>>(
      load: () => app.api.corrections(status: 'pending'),
      builder: (context, rows, refresh) {
        if (rows.isEmpty) return const EmptyState('No corrections waiting.', icon: Icons.task_alt);
        return ListView.separated(
          padding: const EdgeInsets.all(12),
          itemCount: rows.length,
          separatorBuilder: (_, __) => const SizedBox(height: 8),
          itemBuilder: (_, i) {
            final r = rows[i];
            final external = isExternalCause(asStr(r['error_class']));
            return SectionCard(
              title: 'Entry #${asInt(r['production_log_id'])}',
              trailing: external ? const Text('External cause', style: TextStyle(color: Palette.green, fontSize: 12)) : null,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Done ${asInt(r['original_completed'])} -> ${asInt(r['corrected_completed'])}    '
                      'Rejected ${asInt(r['original_rejected'])} -> ${asInt(r['corrected_rejected'])}',
                      style: const TextStyle(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 4),
                  Text('${asStr(r['error_class']).replaceAll('_', ' ')}: ${asStr(r['reason'])}'),
                  const SizedBox(height: 10),
                  Row(children: [
                    Expanded(
                      child: OutlinedButton(
                        onPressed: () async {
                          final note = await _askNote(context, 'Why is this not applied?', required: true);
                          if (note == null) return;
                          if (!context.mounted) return;
                          final ok = await runGuarded(context, () => app.api.decideCorrection(asInt(r['id']), false, note), success: 'Correction declined');
                          if (ok) await refresh();
                        },
                        child: const Text('Decline'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: FilledButton(
                        onPressed: () async {
                          final ok = await runGuarded(context, () => app.api.decideCorrection(asInt(r['id']), true, ''), success: 'Correction applied');
                          if (ok) await refresh();
                        },
                        child: const Text('Approve'),
                      ),
                    ),
                  ]),
                ],
              ),
            );
          },
        );
      },
    );
  }
}

class _FlagsTab extends StatelessWidget {
  const _FlagsTab();
  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<List<Map<String, dynamic>>>(
      load: () => app.api.anomalies(),
      builder: (context, rows, refresh) {
        if (rows.isEmpty) return const EmptyState('Nothing unusual to review.', icon: Icons.verified_outlined);
        return ListView.separated(
          padding: const EdgeInsets.all(12),
          itemCount: rows.length,
          separatorBuilder: (_, __) => const SizedBox(height: 8),
          itemBuilder: (_, i) {
            final r = rows[i];
            return SectionCard(
              title: asStr(r['kind']).replaceAll('_', ' '),
              trailing: StatusChip(asStr(r['severity'])),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(asStr(r['message'])),
                  const SizedBox(height: 4),
                  const Text('A flag is only a prompt to look; it is not a finding about the person.',
                      style: TextStyle(color: Palette.muted, fontSize: 11)),
                  const SizedBox(height: 8),
                  Row(children: [
                    Expanded(
                      child: OutlinedButton(
                        onPressed: () async {
                          final ok = await runGuarded(context, () => app.api.reviewAnomaly(asInt(r['id']), 'dismissed', ''), success: 'Dismissed');
                          if (ok) await refresh();
                        },
                        child: const Text('Dismiss'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: FilledButton(
                        onPressed: () async {
                          final note = await _askNote(context, 'What did you find?');
                          if (note == null) return;
                          if (!context.mounted) return;
                          final ok = await runGuarded(context, () => app.api.reviewAnomaly(asInt(r['id']), 'reviewed', note), success: 'Marked reviewed');
                          if (ok) await refresh();
                        },
                        child: const Text('Reviewed'),
                      ),
                    ),
                  ]),
                ],
              ),
            );
          },
        );
      },
    );
  }
}

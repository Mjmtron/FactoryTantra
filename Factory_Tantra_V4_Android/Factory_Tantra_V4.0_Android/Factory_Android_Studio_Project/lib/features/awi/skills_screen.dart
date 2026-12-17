import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v23/awi_rules.dart';
import '../../core/v23/v23_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Skill profile per manufacturing process: rating, level, and how much verified evidence is behind it.
/// XP does not feed these ratings. [userId] null = my own; people with skills.assess can open anyone's and assess.
class SkillsScreen extends StatelessWidget {
  const SkillsScreen({super.key, this.userId, this.name});
  final int? userId;
  final String? name;

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    final canAssess = userId != null && userId != app.user?.id && app.can('skills.assess');
    return Scaffold(
      appBar: AppBar(title: Text(userId == null ? 'My skills' : 'Skills${name == null ? '' : ' - $name'}')),
      floatingActionButton: canAssess
          ? FloatingActionButton.extended(
              icon: const Icon(Icons.fact_check_outlined),
              label: const Text('Assess'),
              onPressed: () => showDialog<void>(context: context, builder: (_) => _AssessDialog(userId: userId!)),
            )
          : null,
      body: AsyncView<Map<String, dynamic>>(
        load: () async {
          final s = userId == null ? await app.api.mySkills() : await app.api.userSkills(userId!);
          final t = await app.api.training(userId ?? app.user!.id);
          return {'skills': s['skills'], 'training': t};
        },
        builder: (context, data, refresh) {
          final skills = asMapList(data['skills']);
          final training = asMapList(data['training']);
          return ListView(
            padding: const EdgeInsets.all(12),
            children: [
              if (skills.isEmpty)
                const SizedBox(height: 160, child: EmptyState('No skill record yet. Ratings grow from verified work and assessments.', icon: Icons.build_outlined)),
              for (final s in skills) _skillCard(s),
              const SizedBox(height: 8),
              SectionCard(
                title: 'Training',
                child: training.isEmpty
                    ? const Text('No training recorded.', style: TextStyle(color: Palette.muted))
                    : Column(children: [
                        for (final t in training)
                          ListTile(
                            dense: true,
                            contentPadding: EdgeInsets.zero,
                            leading: Icon(asStr(t['status']) == 'completed' ? Icons.school : Icons.schedule, color: Palette.teal),
                            title: Text(asStr(t['title'])),
                            trailing: StatusChip(asStr(t['status'])),
                          ),
                      ]),
              ),
              const SizedBox(height: 80),
            ],
          );
        },
      ),
    );
  }

  Widget _skillCard(Map<String, dynamic> s) {
    final rating = asDouble(s['rating']);
    final enough = asBool(s['enough_data']);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(children: [
              Expanded(child: Text(asStr(s['process']), style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16))),
              Text('${asStr(s['level'])}  ${rating.toStringAsFixed(0)}/100', style: const TextStyle(color: Palette.teal, fontWeight: FontWeight.w800)),
            ]),
            const SizedBox(height: 8),
            GameBar(value: rating / 100, color: asBool(s['verified']) ? Palette.green : Palette.teal),
            const SizedBox(height: 6),
            Text(
              asBool(s['verified'])
                  ? 'Verified by an assessment. ${asInt(s['samples'])} work updates counted.'
                  : (enough
                      ? '${asInt(s['samples'])} work updates counted. Not yet assessed - an assessment is needed above 70.'
                      : 'Not enough evidence yet (${asInt(s['samples'])} updates, no assessment).'),
              style: const TextStyle(color: Palette.muted, fontSize: 12),
            ),
          ],
        ),
      ),
    );
  }
}

class _AssessDialog extends StatefulWidget {
  const _AssessDialog({required this.userId});
  final int userId;
  @override
  State<_AssessDialog> createState() => _AssessDialogState();
}

class _AssessDialogState extends State<_AssessDialog> {
  final _score = TextEditingController();
  final _note = TextEditingController();
  int? _processId;
  String _kind = 'practical';
  List<Map<String, dynamic>> _procs = [];

  @override
  void initState() {
    super.initState();
    () async {
      try {
        final p = asMapList(await context.read<AppState>().api.get('/processes'));
        if (mounted) setState(() => _procs = p);
      } catch (_) {}
    }();
  }

  @override
  void dispose() {
    _score.dispose();
    _note.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AlertDialog(
      title: const Text('Assess skill'),
      content: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          DropdownButtonFormField<int>(
            value: _processId,
            decoration: const InputDecoration(labelText: 'Process'),
            items: [for (final p in _procs) DropdownMenuItem(value: asInt(p['id']), child: Text(asStr(p['name'])))],
            onChanged: (v) => setState(() => _processId = v),
          ),
          const SizedBox(height: 10),
          SegmentedButton<String>(
            segments: const [ButtonSegment(value: 'practical', label: Text('Practical')), ButtonSegment(value: 'supervisor', label: Text('Supervisor'))],
            selected: {_kind},
            onSelectionChanged: (v) => setState(() => _kind = v.first),
          ),
          const SizedBox(height: 10),
          Field('Score 0-100', _score, keyboard: TextInputType.number),
          Field('Note', _note, lines: 2),
        ]),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
        FilledButton(
          onPressed: () async {
            final score = int.tryParse(_score.text.trim());
            if (_processId == null || score == null || score < 0 || score > 100) {
              toast(context, 'Choose a process and a score from 0 to 100', error: true);
              return;
            }
            final ok = await runGuarded(context, () => app.api.assess(widget.userId, _processId!, score, _kind, _note.text.trim()), success: 'Assessment saved');
            if (ok && context.mounted) Navigator.pop(context);
          },
          child: const Text('Save'),
        ),
      ],
    );
  }
}

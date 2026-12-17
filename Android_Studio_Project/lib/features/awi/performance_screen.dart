import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v23/v23_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Performance record: quality, productivity vs standard, consistency, rework, corrections, training.
/// This is NOT an XP ranking and it is private: employees see their own, managers need reports.read.
class PerformanceScreen extends StatefulWidget {
  const PerformanceScreen({super.key, this.userId, this.name});
  final int? userId;
  final String? name;
  @override
  State<PerformanceScreen> createState() => _PerformanceScreenState();
}

class _PerformanceScreenState extends State<PerformanceScreen> {
  int _days = 30;

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: Text(widget.userId == null ? 'My performance' : 'Performance${widget.name == null ? '' : ' - ${widget.name}'}')),
      body: AsyncView<Map<String, dynamic>>(
        key: ValueKey(_days),
        load: () => widget.userId == null ? app.api.myPerformance(days: _days) : app.api.userPerformance(widget.userId!, days: _days),
        builder: (context, p, refresh) {
          final q = Map<String, dynamic>.from(p['quality'] as Map? ?? {});
          final prod = Map<String, dynamic>.from(p['productivity'] as Map? ?? {});
          final corr = Map<String, dynamic>.from(p['corrections'] as Map? ?? {});
          final tr = Map<String, dynamic>.from(p['training'] as Map? ?? {});
          final team = Map<String, dynamic>.from(p['team'] as Map? ?? {});
          final byProcess = asMapList(p['by_process']);
          return ListView(
            padding: const EdgeInsets.all(12),
            children: [
              SegmentedButton<int>(
                segments: const [ButtonSegment(value: 7, label: Text('7 days')), ButtonSegment(value: 30, label: Text('30 days')), ButtonSegment(value: 90, label: Text('90 days'))],
                selected: {_days},
                onSelectionChanged: (v) => setState(() => _days = v.first),
              ),
              const SizedBox(height: 10),
              StatGrid(children: [
                StatTile(label: 'Quality', value: _pct(q['rate']), color: Palette.green, icon: Icons.verified),
                StatTile(label: 'Vs standard time', value: prod['vs_standard'] == null ? 'n/a' : '${asDouble(prod['vs_standard']).toStringAsFixed(2)}x', color: Palette.teal, icon: Icons.speed),
                StatTile(label: 'Consistency', value: _pct(p['consistency']), color: Palette.amber, icon: Icons.timeline),
                StatTile(label: 'Rework rate', value: _pct(p['rework_rate']), color: Palette.orange, icon: Icons.replay),
              ]),
              const SizedBox(height: 4),
              Padding(
                padding: const EdgeInsets.all(4),
                child: Text(
                  'Productivity is measured on ${asInt(prod['measured_updates'])} update(s). Machine downtime and long gaps are left out. '
                  'n/a means there was not enough information - it is never counted against anyone.',
                  style: const TextStyle(color: Palette.muted, fontSize: 12),
                ),
              ),
              SectionCard(
                title: 'By process (compared with the team on the same work)',
                child: byProcess.isEmpty
                    ? const Text('No production in this period.', style: TextStyle(color: Palette.muted))
                    : Column(children: [
                        for (final r in byProcess)
                          ListTile(
                            dense: true,
                            contentPadding: EdgeInsets.zero,
                            title: Text(asStr(r['process'])),
                            subtitle: Text('${asInt(r['good'])} good, ${asInt(r['rejected'])} rejected${r['skill_level'] == null ? '' : '  -  ${asStr(r['skill_level'])}'}'),
                            trailing: Text('${_pct(r['quality'])} (team ${_pct(r['team_quality'])})', style: const TextStyle(fontWeight: FontWeight.w700)),
                          ),
                      ]),
              ),
              const SizedBox(height: 8),
              SectionCard(
                title: 'Corrections, training and teamwork',
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('Corrections: ${asInt(corr['count'])} (of which ${asInt(corr['external_cause'])} caused by machine, material or drawing)'),
                  const SizedBox(height: 4),
                  Text('Training: ${asInt(tr['completed'])} completed, ${asInt(tr['planned'])} planned'),
                  const SizedBox(height: 4),
                  Text('Shared tasks contributed to: ${asInt(team['shared_tasks'])}'),
                  const SizedBox(height: 4),
                  const Text('Attendance and safety compliance are not recorded in this system.', style: TextStyle(color: Palette.muted, fontSize: 12)),
                ]),
              ),
              const SizedBox(height: 8),
              for (final n in (p['notes'] as List? ?? const []))
                Padding(padding: const EdgeInsets.symmetric(vertical: 2, horizontal: 4), child: Text('- $n', style: const TextStyle(color: Palette.muted, fontSize: 12))),
            ],
          );
        },
      ),
    );
  }

  static String _pct(dynamic v) => v == null ? 'n/a' : '${(asDouble(v) * 100).toStringAsFixed(0)}%';
}

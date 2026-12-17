import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v23/v23_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Owner/admin intelligence dashboard. MEASURED FACTS first, then clearly separated SYSTEM SUGGESTIONS.
class IntelligenceScreen extends StatefulWidget {
  const IntelligenceScreen({super.key});
  @override
  State<IntelligenceScreen> createState() => _IntelligenceScreenState();
}

class _IntelligenceScreenState extends State<IntelligenceScreen> {
  int _days = 30;

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('Factory intelligence')),
      body: AsyncView<Map<String, dynamic>>(
        key: ValueKey(_days),
        load: () => app.api.intelligence(days: _days),
        builder: (context, d, refresh) {
          final m = Map<String, dynamic>.from(d['measured'] as Map? ?? {});
          final w = Map<String, dynamic>.from(m['workforce'] as Map? ?? {});
          final q = Map<String, dynamic>.from(m['quality'] as Map? ?? {});
          final pr = Map<String, dynamic>.from(m['productivity'] as Map? ?? {});
          final xp = Map<String, dynamic>.from(m['xp'] as Map? ?? {});
          final rec = Map<String, dynamic>.from(d['recommendations'] as Map? ?? {});
          final items = asMapList(rec['items']);
          final rate = q['rejection_rate'];
          return ListView(
            padding: const EdgeInsets.all(12),
            children: [
              SegmentedButton<int>(
                segments: const [ButtonSegment(value: 7, label: Text('7 days')), ButtonSegment(value: 30, label: Text('30 days')), ButtonSegment(value: 90, label: Text('90 days'))],
                selected: {_days},
                onSelectionChanged: (v) => setState(() => _days = v.first),
              ),
              const SizedBox(height: 12),
              const _Banner('MEASURED FACTS', Palette.teal),
              StatGrid(children: [
                StatTile(label: 'Active employees', value: '${asInt(w['active_employees'])}', color: Palette.teal, icon: Icons.groups),
                StatTile(label: 'Rejection rate', value: rate == null ? 'n/a' : '${(asDouble(rate) * 100).toStringAsFixed(1)}%', color: Palette.orange, icon: Icons.report_gmailerrorred),
                StatTile(label: 'Delayed tasks', value: '${asInt(pr['delayed_tasks'])}', color: Palette.red, icon: Icons.schedule),
                StatTile(label: 'Pending XP', value: '${asInt(xp['pending_total'])}', color: Palette.amber, icon: Icons.hourglass_top),
              ]),
              const SizedBox(height: 8),
              SectionCard(
                title: 'Quality by process',
                child: _lines([
                  for (final r in asMapList(q['by_process']))
                    '${asStr(r['process'])}: ${asInt(r['good'])} good, ${asInt(r['rejected'])} rejected, ${asInt(r['rework'])} rework',
                ], 'No production in this period.'),
              ),
              const SizedBox(height: 8),
              SectionCard(
                title: 'Productivity vs standard time',
                child: _lines([
                  for (final r in asMapList(pr['by_process']))
                    '${asStr(r['process'])}: ${asDouble(r['vs_standard']).toStringAsFixed(2)}x (${asInt(r['measured_updates'])} updates)',
                ], 'Not enough timed updates yet.'),
              ),
              const SizedBox(height: 8),
              SectionCard(
                title: 'Machine downtime (minutes)',
                child: _lines([
                  for (final e in Map<String, dynamic>.from(pr['machine_downtime_minutes'] as Map? ?? {}).entries)
                    '${e.key}: ${asDouble(e.value).toStringAsFixed(0)}',
                ], 'No downtime recorded.'),
              ),
              const SizedBox(height: 8),
              SectionCard(
                title: 'Backlog (pieces waiting) and workload',
                child: _lines([
                  for (final e in Map<String, dynamic>.from(pr['backlog_pieces_by_process'] as Map? ?? {}).entries) '${e.key}: ${asInt(e.value)} pieces',
                  for (final r in asMapList(w['workload']).take(8)) '${asStr(r['name'])}: ${asInt(r['open_tasks'])} open task(s), ${asDouble(r['queued_hours']).toStringAsFixed(1)} h queued',
                ], 'Nothing queued.'),
              ),
              const SizedBox(height: 8),
              SectionCard(
                title: 'Achievements earned',
                child: _lines([
                  for (final e in Map<String, dynamic>.from(xp['achievement_distribution'] as Map? ?? {}).entries) '${e.key}: ${asInt(e.value)}',
                ], 'None yet.'),
              ),
              Padding(
                padding: const EdgeInsets.all(6),
                child: Text('Not measured by this system: ${(m['not_measured'] as List? ?? const []).join(', ')}.', style: const TextStyle(color: Palette.muted, fontSize: 12)),
              ),
              const SizedBox(height: 14),
              const _Banner('SYSTEM SUGGESTIONS - not facts, check the evidence', Palette.amber),
              if (items.isEmpty) const Padding(padding: EdgeInsets.all(12), child: Text('No suggestions right now.', style: TextStyle(color: Palette.muted))),
              for (final r in items)
                Card(
                  child: ListTile(
                    leading: const Icon(Icons.lightbulb_outline, color: Palette.amber),
                    title: Text(asStr(r['message'])),
                    subtitle: Text('Evidence: ${_evidence(r['evidence'])}', style: const TextStyle(fontSize: 12)),
                  ),
                ),
              const SizedBox(height: 24),
            ],
          );
        },
      ),
    );
  }

  static String _evidence(dynamic e) =>
      e is Map ? e.entries.map((x) => '${x.key} ${x.value}').join(', ') : asStr(e);

  static Widget _lines(List<String> lines, String empty) => lines.isEmpty
      ? Text(empty, style: const TextStyle(color: Palette.muted))
      : Column(crossAxisAlignment: CrossAxisAlignment.start, children: [for (final l in lines) Padding(padding: const EdgeInsets.symmetric(vertical: 2), child: Text(l))]);
}

class _Banner extends StatelessWidget {
  const _Banner(this.text, this.color);
  final String text;
  final Color color;
  @override
  Widget build(BuildContext context) => Container(
        margin: const EdgeInsets.only(bottom: 8),
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
        decoration: BoxDecoration(color: color.withOpacity(0.14), borderRadius: BorderRadius.circular(8)),
        child: Text(text, style: TextStyle(color: color, fontWeight: FontWeight.w900, letterSpacing: 0.5, fontSize: 12)),
      );
}

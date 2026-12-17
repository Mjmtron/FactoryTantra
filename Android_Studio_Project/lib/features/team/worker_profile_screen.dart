import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import 'preferences_screen.dart';
import 'staff_dialogs.dart';

String _dt(dynamic v) {
  if (v == null) return '-';
  final d = DateTime.tryParse(v.toString());
  return d == null ? '-' : DateFormat('d MMM y, HH:mm').format(d.toLocal());
}

/// Full-page profile of one employee: who they are, how they are doing, what they are working on, and (for
/// owner/administrators) the management actions. Opens as its own page from the Team list or from "My profile".
class WorkerProfileScreen extends StatelessWidget {
  const WorkerProfileScreen({super.key, required this.userId});
  final int userId;

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('Employee profile')),
      body: AsyncView<Map<String, dynamic>>(
        load: () async => (await app.api.get('/users/$userId/profile')) as Map<String, dynamic>,
        builder: (context, p, refresh) => _ProfileBody(p: p),
      ),
    );
  }
}

class _ProfileBody extends StatefulWidget {
  const _ProfileBody({required this.p});
  final Map<String, dynamic> p;
  @override
  State<_ProfileBody> createState() => _ProfileBodyState();
}

class _ProfileBodyState extends State<_ProfileBody> {
  String _period = 'week';

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    final p = widget.p;
    final u = Map<String, dynamic>.from(p['user'] as Map);
    final g = Map<String, dynamic>.from(p['gamification'] as Map);
    final stats = Map<String, dynamic>.from(p['stats'] as Map);
    final cur = Map<String, dynamic>.from(stats[_period] as Map);
    final isSelf = asInt(u['id']) == app.user?.id;
    final active = asBool(u['is_active'], true);
    final name = asStr(u['full_name']);
    final initials = name.trim().isEmpty ? '?' : name.trim().split(RegExp(r'\s+')).take(2).map((w) => w[0].toUpperCase()).join();
    final level = asInt(g['level'], 1);
    final xp = asInt(g['xp']);
    final toNext = asInt(g['xp_to_next_level']);
    final span = (level * level * 100) - ((level - 1) * (level - 1) * 100);
    final daily = asMapList(p['daily']);
    final maxDay = daily.fold<int>(1, (m, d) => asInt(d['pieces']) > m ? asInt(d['pieces']) : m);
    final stages = asMapList(p['stages']);
    final maxStage = stages.fold<int>(1, (m, s) => asInt(s['pieces']) > m ? asInt(s['pieces']) : m);
    final tasks = Map<String, dynamic>.from(p['tasks'] as Map);
    final byStatus = Map<String, dynamic>.from(tasks['by_status'] as Map);
    final open = asMapList(tasks['open']);
    final ach = asMapList(g['achievements']);

    return ListView(padding: const EdgeInsets.all(14), children: [
      SectionCard(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            CircleAvatar(radius: 30, backgroundColor: Palette.amber.withOpacity(0.2), child: Text(initials, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w900, color: Palette.amber))),
            const SizedBox(width: 14),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(name, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w900)),
                Text('@${asStr(u['username'])}  |  ${asStr(u['role'])}', style: const TextStyle(color: Palette.muted)),
                if (u['job_title'] != null) Text(asStr(u['job_title']), style: const TextStyle(color: Palette.amber, fontWeight: FontWeight.w800)),
              ]),
            ),
            LevelBadge(level: level),
          ]),
          const SizedBox(height: 12),
          Wrap(spacing: 8, runSpacing: 6, children: [
            Chip(label: Text(active ? 'Active' : 'Deactivated'), avatar: Icon(active ? Icons.check_circle : Icons.block, size: 16, color: active ? Palette.green : Palette.red)),
            if (u['department'] != null) Chip(avatar: const Icon(Icons.groups, size: 16), label: Text(asStr(u['department']))),
            if (asStr(u['workstation']).isNotEmpty) Chip(avatar: const Icon(Icons.precision_manufacturing, size: 16), label: Text(asStr(u['workstation']))),
            if (asStr(u['phone']).isNotEmpty) Chip(avatar: const Icon(Icons.phone, size: 16), label: Text(asStr(u['phone']))),
            if (asBool(p['must_change_password'])) const Chip(label: Text('Must change password')),
          ]),
        ]),
      ),
      if (isSelf) ...[
        const SizedBox(height: 12),
        SectionCard(
          title: 'My account',
          child: Wrap(spacing: 8, runSpacing: 8, children: [
            OutlinedButton.icon(onPressed: () => showEditSelfDialog(context, u), icon: const Icon(Icons.edit), label: const Text('EDIT MY DETAILS')),
            OutlinedButton.icon(onPressed: () => showChangePasswordDialog(context), icon: const Icon(Icons.lock_reset), label: const Text('CHANGE PASSWORD')),
          ]),
        ),
      ],
      if (!isSelf && (app.can('employees.write') || app.can('employees.award') || app.can('users.deactivate') || app.can('users.delete'))) ...[
        const SizedBox(height: 12),
        SectionCard(
          title: 'Manage',
          child: Wrap(spacing: 8, runSpacing: 8, children: [
            if (app.can('employees.write'))
              OutlinedButton.icon(onPressed: () => showEditEmployeeDialog(context, u), icon: const Icon(Icons.edit), label: const Text('EDIT')),
            if (app.can('employees.write'))
              OutlinedButton.icon(
                onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => PreferencesScreen(userId: asInt(u['id']), name: name))),
                icon: const Icon(Icons.tune),
                label: const Text('TASK PREFERENCES'),
              ),
            if (app.can('employees.award'))
              FilledButton.tonalIcon(onPressed: active ? () => showAwardXpDialog(context, u) : null, icon: const Icon(Icons.military_tech), label: const Text('BONUS XP')),
            if (app.can('employees.write'))
              OutlinedButton.icon(onPressed: () => showResetPasswordDialog(context, u), icon: const Icon(Icons.lock_reset), label: const Text('PASSWORD')),
            if (app.can('users.deactivate'))
              OutlinedButton.icon(onPressed: () => toggleActive(context, u), icon: Icon(active ? Icons.person_off : Icons.person_add_alt), label: Text(active ? 'DEACTIVATE' : 'REACTIVATE')),
            if (app.can('users.delete'))
              OutlinedButton.icon(
                style: OutlinedButton.styleFrom(foregroundColor: Palette.red),
                onPressed: () async {
                  final done = await removeEmployee(context, u);
                  if (done && context.mounted && !active) Navigator.of(context).maybePop();
                },
                icon: const Icon(Icons.delete_outline),
                label: const Text('REMOVE'),
              ),
          ]),
        ),
      ],
      const SizedBox(height: 12),
      SectionCard(
        title: 'Level and XP',
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Text('$xp XP', style: const TextStyle(color: Palette.amber, fontWeight: FontWeight.w900, fontSize: 20)),
            const Spacer(),
            Text('$toNext to level ${level + 1}', style: const TextStyle(color: Palette.muted, fontSize: 12)),
          ]),
          const SizedBox(height: 6),
          GameBar(value: span == 0 ? 0 : (span - toNext) / span, color: Palette.amber),
          const SizedBox(height: 12),
          Row(children: [
            Expanded(child: StatTile(label: 'Rank', value: '#${asInt(g['rank'], 1)} of ${asInt(g['team_size'], 1)}', color: Palette.teal, icon: Icons.leaderboard)),
            const SizedBox(width: 10),
            Expanded(child: StatTile(label: 'Streak', value: '${asInt(g['streak_days'])} d', color: Palette.orange, icon: Icons.local_fire_department)),
          ]),
          if (ach.isNotEmpty) ...[
            const SizedBox(height: 12),
            Wrap(spacing: 8, runSpacing: 8, children: [
              for (final a in ach) Chip(avatar: const Icon(Icons.emoji_events, color: Palette.amber, size: 18), label: Text(asStr(a['title']))),
            ]),
          ],
        ]),
      ),
      const SizedBox(height: 12),
      SectionCard(
        title: 'Performance',
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: 'today', label: Text('Today')),
              ButtonSegment(value: 'week', label: Text('7 days')),
              ButtonSegment(value: 'month', label: Text('30 days')),
              ButtonSegment(value: 'all', label: Text('All')),
            ],
            selected: {_period},
            onSelectionChanged: (v) => setState(() => _period = v.first),
          ),
          const SizedBox(height: 12),
          GridView.count(
            crossAxisCount: 2,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            mainAxisSpacing: 10,
            crossAxisSpacing: 10,
            childAspectRatio: 2.2,
            children: [
              StatTile(label: 'Pieces completed', value: '${asInt(cur['pieces'])}', color: Palette.green, icon: Icons.check_circle_outline),
              StatTile(label: 'Rejected', value: '${asInt(cur['rejected'])}', color: asInt(cur['rejected']) > 0 ? Palette.red : Palette.muted, icon: Icons.cancel_outlined),
              StatTile(label: 'Quality', value: cur['quality_pct'] == null ? '-' : '${asNum(cur['quality_pct'])}%', color: Palette.teal, icon: Icons.verified_outlined),
              StatTile(label: 'XP earned', value: '${asInt(cur['xp'])}', color: Palette.amber, icon: Icons.bolt),
            ],
          ),
          const SizedBox(height: 8),
          Text('${asInt(cur['updates'])} updates  |  ${asInt(p['active_days'])} active days  |  ${asNum(p['avg_pieces_per_active_day'])} pieces per active day (all time)',
              style: const TextStyle(color: Palette.muted, fontSize: 12)),
        ]),
      ),
      const SizedBox(height: 12),
      SectionCard(
        title: 'Output - last 14 days',
        child: SizedBox(
          height: 120,
          child: Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
            for (final d in daily)
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 2),
                  child: Column(mainAxisAlignment: MainAxisAlignment.end, children: [
                    if (asInt(d['pieces']) > 0) Text('${asInt(d['pieces'])}', style: const TextStyle(fontSize: 8, color: Palette.muted)),
                    Container(
                      height: (asInt(d['pieces']) / maxDay * 80).clamp(2.0, 80.0),
                      decoration: BoxDecoration(color: asInt(d['pieces']) > 0 ? Palette.teal : Palette.surfaceHigh, borderRadius: BorderRadius.circular(3)),
                    ),
                    const SizedBox(height: 4),
                    Text(asStr(d['date']).substring(8), style: const TextStyle(fontSize: 8, color: Palette.muted)),
                  ]),
                ),
              ),
          ]),
        ),
      ),
      if (stages.isNotEmpty) ...[
        const SizedBox(height: 12),
        SectionCard(
          title: 'By manufacturing stage (all time)',
          child: Column(children: [
            for (final s in stages)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    Expanded(child: Text(asStr(s['stage']))),
                    Text('${asInt(s['pieces'])} pcs${asInt(s['rejected']) > 0 ? '  (${asInt(s['rejected'])} rejected)' : ''}', style: const TextStyle(fontSize: 12)),
                  ]),
                  const SizedBox(height: 4),
                  GameBar(value: asInt(s['pieces']) / maxStage, height: 8),
                ]),
              ),
          ]),
        ),
      ],
      const SizedBox(height: 12),
      SectionCard(
        title: 'Tasks',
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Wrap(spacing: 8, runSpacing: 6, children: [
            for (final e in byStatus.entries) Chip(label: Text('${statusLabel(e.key)}: ${e.value}')),
            if (byStatus.isEmpty) const Text('No tasks assigned yet', style: TextStyle(color: Palette.muted)),
          ]),
          for (final t in open)
            ListTile(
              dense: true,
              contentPadding: EdgeInsets.zero,
              title: Text('${asStr(t['stage'])} - ${asStr(t['component'])}', maxLines: 1, overflow: TextOverflow.ellipsis),
              subtitle: Text('${asStr(t['order_number'])}  |  ${asInt(t['completed_qty'])}/${asInt(t['effective_required'])}'),
              trailing: StatusChip(asStr(t['status'])),
            ),
        ]),
      ),
      const SizedBox(height: 12),
      SectionCard(
        title: 'Recent activity',
        child: Column(children: [
          for (final a in asMapList(p['recent_activity']))
            ListTile(
              dense: true,
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.history, size: 18, color: Palette.muted),
              title: Text('${asStr(a['stage'])} - ${asStr(a['component'])}'),
              subtitle: Text('${asStr(a['order'])}  |  ${_dt(a['at'])}${asStr(a['note']).isNotEmpty ? '\n${asStr(a['note'])}' : ''}'),
              isThreeLine: asStr(a['note']).isNotEmpty,
              trailing: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.end, children: [
                Text('+${asInt(a['completed'])}', style: const TextStyle(color: Palette.green, fontWeight: FontWeight.w800)),
                if (asInt(a['rejected']) > 0) Text('-${asInt(a['rejected'])} rej', style: const TextStyle(color: Palette.red, fontSize: 11)),
              ]),
            ),
          if (asMapList(p['recent_activity']).isEmpty) const Text('No production recorded yet', style: TextStyle(color: Palette.muted)),
        ]),
      ),
      if (asMapList(p['bonus_awards']).isNotEmpty) ...[
        const SizedBox(height: 12),
        SectionCard(
          title: 'Bonus credits',
          child: Column(children: [
            for (final b in asMapList(p['bonus_awards']))
              ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.military_tech, color: Palette.amber),
                title: Text(asStr(b['reason'])),
                subtitle: Text('${b['by'] ?? 'unknown'}  |  ${_dt(b['at'])}'),
                trailing: Text('+${asInt(b['xp'])}', style: const TextStyle(color: Palette.amber, fontWeight: FontWeight.w900)),
              ),
          ]),
        ),
      ],
      const SizedBox(height: 12),
      SectionCard(
        title: 'Account',
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Created: ${_dt(p['created_at'])}'),
          Text('Last sign-in: ${_dt(p['last_login'])}'),
          Text('Last production update: ${_dt(p['last_active'])}'),
          const SizedBox(height: 8),
          for (final d in asMapList(p['devices']))
            Text('${asBool(d['active']) ? 'Signed in' : 'Signed out'}: ${asStr(d['device'])} (${_dt(d['signed_in'])})', style: const TextStyle(color: Palette.muted, fontSize: 12)),
        ]),
      ),
      const SizedBox(height: 24),
    ]);
  }
}

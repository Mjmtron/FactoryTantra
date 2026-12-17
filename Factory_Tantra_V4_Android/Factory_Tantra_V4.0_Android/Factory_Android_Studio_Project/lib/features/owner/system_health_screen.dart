import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/app_info.dart';
import '../../core/util/connection_state.dart';
import '../../core/util/json_util.dart';
import '../../core/v21/v21_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Owner only: server, database, migrations, connected devices, last backup, offline sync and one production rule.
class SystemHealthScreen extends StatefulWidget {
  const SystemHealthScreen({super.key});
  @override
  State<SystemHealthScreen> createState() => _SystemHealthScreenState();
}

class _SystemHealthScreenState extends State<SystemHealthScreen> {
  int _v = 0;
  bool? _requireMachine;

  @override
  void initState() {
    super.initState();
    final app = context.read<AppState>();
    app.api.get('/settings/require-machine').then((r) {
      if (mounted) setState(() => _requireMachine = asBool((r as Map)['enabled']));
    }).catchError((_) {});
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('System health'), actions: [IconButton(icon: const Icon(Icons.refresh), onPressed: () => setState(() => _v++))]),
      body: AsyncView<Map<String, dynamic>>(
        key: ValueKey(_v),
        load: () => app.api.systemHealth(),
        builder: (context, h, refresh) {
          final server = h['server'] as Map<String, dynamic>;
          final db = h['database'] as Map<String, dynamic>;
          final mig = h['migrations'] as Map<String, dynamic>;
          final dev = h['devices'] as Map<String, dynamic>;
          final bk = h['backup'] as Map<String, dynamic>;
          final sync = h['sync'] as Map<String, dynamic>;
          final ok = asStr(server['status']) == 'ok';
          final last = asDate(bk['last_backup']);
          Widget row(String k, String v, {Color? color}) => Padding(
            padding: const EdgeInsets.symmetric(vertical: 3),
            child: Row(children: [Expanded(child: Text(k, style: const TextStyle(color: Palette.muted))), Flexible(child: Text(v, textAlign: TextAlign.right, style: TextStyle(color: color)))]),
          );
          return ListView(padding: const EdgeInsets.all(14), children: [
            SectionCard(title: 'Server', child: Column(children: [
              row('Status', ok ? 'OK' : 'DEGRADED', color: ok ? Palette.green : Palette.orange),
              row('Server version', asStr(server['version'])),
              row('App version', appVersion),
              row('API response', '${asDouble(h['api']['response_ms']).toStringAsFixed(1)} ms'),
              row('This phone', connStateLabel(app.connState)),
            ])),
            SectionCard(title: 'Database', child: Column(children: [
              row('Connection', db['connected'] == true ? 'Connected' : 'DOWN', color: db['connected'] == true ? Palette.green : Palette.red),
              row('Response', '${asDouble(db['response_ms']).toStringAsFixed(1)} ms'),
              row('Migration', '${asStr(mig['current'])}  /  latest ${asStr(mig['head'])}'),
              row('Schema', mig['up_to_date'] == true ? 'Up to date' : 'NEEDS MIGRATION (run alembic upgrade head)', color: mig['up_to_date'] == true ? Palette.green : Palette.red),
            ])),
            SectionCard(title: 'Backup', child: Column(children: [
              row('Last backup', last == null ? 'none found' : sinceText(last, DateTime.now()), color: bk['warning'] == null ? null : Palette.orange),
              if (bk['file'] != null) row('File', asStr(bk['file'])),
              if (bk['warning'] != null) Text(asStr(bk['warning']), style: const TextStyle(color: Palette.orange, fontSize: 12)),
            ])),
            SectionCard(title: 'Connected devices (${asInt(dev['active_sessions'])} signed in)', child: Column(children: [
              for (final s in asMapList(dev['sessions']))
                row(asStr(s['user']), asStr(s['device']).isEmpty ? 'unknown device' : asStr(s['device'])),
            ])),
            SectionCard(title: 'Offline synchronisation', child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              row('Applied today (from phones)', '${asInt(sync['offline_entries_applied_today'])}'),
              row('Waiting on THIS phone', '${app.pending}'),
              Text(asStr(sync['note']), style: const TextStyle(color: Palette.muted, fontSize: 12)),
            ])),
            SectionCard(title: 'Production rule', child: SwitchListTile(
              contentPadding: EdgeInsets.zero,
              value: _requireMachine ?? false,
              onChanged: _requireMachine == null ? null : (v) async {
                final done = await runGuarded(context, () async => app.api.put('/settings/require-machine', {'enabled': v}));
                if (done && mounted) setState(() => _requireMachine = v);
              },
              title: const Text('Require the machine on production entries'),
              subtitle: const Text('Applies to stages that use a machine. Off by default.'),
            )),
          ]);
        },
      ),
    );
  }
}

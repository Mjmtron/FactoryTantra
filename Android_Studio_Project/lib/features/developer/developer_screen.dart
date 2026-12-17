import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/app_info.dart';
import '../../core/util/json_util.dart';
import '../../core/v4/format.dart';
import '../../core/v4/roles.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// V4.0 Developer Console (phone). Same server APIs and the same permissions as the desktop Developer Console:
/// the server decides what each account may see; tabs are only shown for permissions the account holds.
/// Technical information only: no filesystem browsing, no SQL, no secrets (the server never sends them).
class DeveloperScreen extends StatelessWidget {
  const DeveloperScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final tabs = <_DevTab>[
      if (app.can('dev.health')) const _DevTab('Overview', _OverviewTab()),
      if (app.can('dev.errors')) const _DevTab('Errors', _ErrorsTab()),
      if (app.can('dev.api')) const _DevTab('API', _ApiTab()),
      if (app.can('dev.database')) const _DevTab('Database', _DatabaseTab()),
      if (app.can('dev.network')) const _DevTab('Network', _NetworkTab()),
      if (app.can('dev.maintenance') || app.can('dev.service')) const _DevTab('Maintenance', _MaintenanceTab()),
      if (app.can('dev.health')) const _DevTab('Versions', _VersionsTab()),
    ];
    if (tabs.isEmpty) return const EmptyState('Your role has no developer permissions.', icon: Icons.lock_outline);
    return DefaultTabController(
      length: tabs.length,
      child: Column(children: [
        TabBar(isScrollable: true, tabAlignment: TabAlignment.start, tabs: [for (final t in tabs) Tab(text: t.label)]),
        Expanded(child: TabBarView(children: [for (final t in tabs) t.child])),
      ]),
    );
  }
}

class _DevTab {
  const _DevTab(this.label, this.child);
  final String label;
  final Widget child;
}

// ---------------------------------------------------------------------------------------------- shared helpers
Widget _kv(String k, String v, {Color? color}) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(children: [
        Expanded(child: Text(k, style: const TextStyle(color: Palette.muted))),
        Flexible(child: Text(v, textAlign: TextAlign.right, style: TextStyle(fontWeight: FontWeight.w600, color: color))),
      ]),
    );

Color _sevColor(String s) {
  switch (s) {
    case 'critical':
      return Palette.red;
    case 'warning':
      return Palette.orange;
    case 'info':
      return Palette.teal;
    default:
      return Palette.green;
  }
}

Widget _meter(String label, num pct, String sub) {
  final color = pct >= 90 ? Palette.red : (pct >= 75 ? Palette.orange : Palette.green);
  return Padding(
    padding: const EdgeInsets.symmetric(vertical: 5),
    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Row(children: [
        Expanded(child: Text(label, style: const TextStyle(color: Palette.muted))),
        Text('${pct.toStringAsFixed(0)} %', style: TextStyle(fontWeight: FontWeight.w700, color: color)),
      ]),
      const SizedBox(height: 4),
      LinearProgressIndicator(value: fraction(pct), color: color, backgroundColor: Palette.surfaceHigh, minHeight: 6),
      if (sub.isNotEmpty) Text(sub, style: const TextStyle(color: Palette.muted, fontSize: 11)),
    ]),
  );
}

Map<String, dynamic> _map(dynamic v) => v is Map ? Map<String, dynamic>.from(v) : <String, dynamic>{};

// ---------------------------------------------------------------------------------------------- Overview + emergency diagnostics
class _OverviewTab extends StatelessWidget {
  const _OverviewTab();
  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<Map<String, dynamic>>(
      listen: false,
      load: () async => {'h': _map(await app.api.get('/dev/health')), 'd': _map(await app.api.get('/dev/diagnostics'))},
      builder: (context, data, refresh) {
        final h = _map(data['h']);
        final d = _map(data['d']);
        final findings = asMapList(d['findings'])..sort((a, b) => severityRank(asStr(a['severity'])).compareTo(severityRank(asStr(b['severity']))));
        final pg = _map(h['postgresql']);
        final be = _map(h['backend']);
        final ram = _map(h['ram']);
        final disk = _map(h['disk']);
        final tasks = asMapList(h['background_tasks']);
        return ListView(padding: const EdgeInsets.all(14), children: [
          SectionCard(
            title: 'Emergency diagnostics',
            trailing: Text(asStr(d['overall']).toUpperCase(), style: TextStyle(color: _sevColor(asStr(d['overall'])), fontWeight: FontWeight.w800)),
            child: findings.isEmpty
                ? const Text('No problems found.', style: TextStyle(color: Palette.green))
                : Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    for (final f in findings)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 10),
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(asStr(f['title']), style: TextStyle(color: _sevColor(asStr(f['severity'])), fontWeight: FontWeight.w700)),
                          Text(asStr(f['detail']), style: const TextStyle(color: Palette.muted, fontSize: 12)),
                          if (asStr(f['recommendation']).isNotEmpty) Text('What to do: ${asStr(f['recommendation'])}', style: const TextStyle(fontSize: 12)),
                        ]),
                      ),
                  ]),
          ),
          const SizedBox(height: 10),
          SectionCard(title: 'Server resources', child: Column(children: [
            _meter('CPU', asNum(h['cpu_percent']), '${asInt(h['cpu_count'])} logical cores'),
            _meter('Memory', asNum(ram['percent']), '${fmtBytes(asNum(ram['used_bytes']))} of ${fmtBytes(asNum(ram['total_bytes']))}'),
            _meter('Disk', asNum(disk['percent']), '${fmtBytes(asNum(disk['free_bytes']))} free'),
          ])),
          const SizedBox(height: 10),
          SectionCard(title: 'Services', child: Column(children: [
            _kv('Backend', '${asStr(be['status']).toUpperCase()}  v${asStr(be['version'])}', color: Palette.green),
            _kv('Backend uptime', fmtDuration(asNum(be['process_uptime_s']))),
            _kv('PostgreSQL', '${asStr(pg['status']).toUpperCase()}  v${asStr(pg['version'])}', color: asStr(pg['status']) == 'ok' ? Palette.green : Palette.red),
            _kv('Database response', pg['latency_ms'] == null ? '-' : '${asDouble(pg['latency_ms']).toStringAsFixed(1)} ms'),
            _kv('Server uptime', fmtDuration(asNum(h['server_uptime_s']))),
            _kv('Last good health check', asStr(h['last_successful_health_check'], 'never').replaceFirst('T', ' ').split('.').first),
          ])),
          const SizedBox(height: 10),
          SectionCard(title: 'Background tasks', child: tasks.isEmpty
              ? const Text('None has run since the server started.', style: TextStyle(color: Palette.muted))
              : Column(children: [
                  for (final t in tasks)
                    _kv(asStr(t['name']), '${asStr(t['state'])}  (${asInt(t['runs'])} runs, ${asInt(t['failures'])} failed)',
                        color: asStr(t['state']) == 'ok' ? Palette.green : Palette.red),
                ])),
        ]);
      },
    );
  }
}

// ---------------------------------------------------------------------------------------------- Error centre
class _ErrorsTab extends StatefulWidget {
  const _ErrorsTab();
  @override
  State<_ErrorsTab> createState() => _ErrorsTabState();
}

class _ErrorsTabState extends State<_ErrorsTab> {
  String _cat = '';
  int _v = 0;
  static const _cats = ['api', 'database', 'worker', 'drawing_scan', 'excel_import', 'application'];

  Future<void> _open(int id) async {
    final app = context.read<AppState>();
    try {
      final e = _map(await app.api.get('/dev/errors/$id'));
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (c) => AlertDialog(
          title: Text('Error #$id'),
          content: SingleChildScrollView(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('${asStr(e['category'])}  request ${asStr(e['request_id'], '-')}', style: const TextStyle(color: Palette.muted, fontSize: 12)),
              const SizedBox(height: 6),
              Text('${asStr(e['exc_type'])}: ${asStr(e['message'])}'),
              const SizedBox(height: 8),
              const Text('Safe diagnostic traceback (secrets and directories removed)', style: TextStyle(color: Palette.muted, fontSize: 11)),
              SelectableText(asStr(e['traceback'], '(none)'), style: const TextStyle(fontFamily: 'monospace', fontSize: 10)),
            ]),
          ),
          actions: [TextButton(onPressed: () => Navigator.pop(c), child: const Text('Close'))],
        ),
      );
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Column(children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(14, 8, 14, 0),
        child: Row(children: [
          const Text('Category  ', style: TextStyle(color: Palette.muted)),
          DropdownButton<String>(
            value: _cat,
            items: [
              const DropdownMenuItem(value: '', child: Text('All')),
              for (final c in _cats) DropdownMenuItem(value: c, child: Text(c)),
            ],
            onChanged: (v) => setState(() {
              _cat = v ?? '';
              _v++;
            }),
          ),
        ]),
      ),
      Expanded(
        child: AsyncView<Map<String, dynamic>>(
          key: ValueKey('$_cat$_v'),
          listen: false,
          load: () async => _map(await app.api.get('/dev/errors', query: {'category': _cat.isEmpty ? null : _cat, 'hours': 168, 'limit': 100})),
          builder: (context, data, refresh) {
            final items = asMapList(data['items']);
            if (items.isEmpty) return ListView(children: const [SizedBox(height: 80), EmptyState('No errors recorded in the last 7 days.', icon: Icons.check_circle_outline)]);
            return ListView.separated(
              itemCount: items.length,
              separatorBuilder: (_, __) => const Divider(height: 1),
              itemBuilder: (_, i) {
                final e = items[i];
                return ListTile(
                  dense: true,
                  title: Text('${asStr(e['category'])} · ${asStr(e['method'])} ${asStr(e['path'])}', maxLines: 1, overflow: TextOverflow.ellipsis),
                  subtitle: Text('${asStr(e['at']).replaceFirst('T', ' ').split('.').first}\n${asStr(e['message'])}', maxLines: 3, overflow: TextOverflow.ellipsis),
                  isThreeLine: true,
                  trailing: Text(asStr(e['request_id']), style: const TextStyle(fontSize: 10, color: Palette.muted)),
                  onTap: () => _open(asInt(e['id'])),
                );
              },
            );
          },
        ),
      ),
    ]);
  }
}

// ---------------------------------------------------------------------------------------------- API explorer
class _ApiTab extends StatefulWidget {
  const _ApiTab();
  @override
  State<_ApiTab> createState() => _ApiTabState();
}

class _ApiTabState extends State<_ApiTab> {
  final _path = TextEditingController(text: '/dev/versions');
  final _filter = TextEditingController();
  List<Map<String, dynamic>> _routes = [];
  Map<String, dynamic>? _res;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    context.read<AppState>().api.get('/dev/routes').then((r) {
      if (mounted) setState(() => _routes = asMapList(r));
    }).catchError((_) {});
  }

  @override
  void dispose() {
    _path.dispose();
    _filter.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    final app = context.read<AppState>();
    setState(() => _busy = true);
    try {
      final r = await app.api.post('/dev/api-probe', {'path': _path.text.trim()});
      if (mounted) setState(() => _res = _map(r));
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final f = _filter.text.trim().toLowerCase();
    final shown = _routes.where((r) => f.isEmpty || asStr(r['path']).toLowerCase().contains(f)).take(80).toList();
    final res = _res;
    return ListView(padding: const EdgeInsets.all(14), children: [
      const Text('The probe sends a GET request as you. Endpoints your role may not use answer 403, as for any app. Only GET is possible.',
          style: TextStyle(color: Palette.muted, fontSize: 12)),
      const SizedBox(height: 8),
      Field('Path to probe (GET)', _path),
      SizedBox(width: double.infinity, child: FilledButton(onPressed: _busy ? null : _send, child: Text(_busy ? 'SENDING...' : 'SEND GET'))),
      if (res != null) ...[
        const SizedBox(height: 10),
        SectionCard(title: 'Response', child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          _kv('Status', asStr(res['status_code']), color: asInt(res['status_code']) < 300 ? Palette.green : (asInt(res['status_code']) < 500 ? Palette.orange : Palette.red)),
          _kv('Time', '${asStr(res['elapsed_ms'])} ms'),
          _kv('Size', fmtBytes(asNum(res['bytes']))),
          if (asStr(res['diagnosis']).isNotEmpty) Padding(padding: const EdgeInsets.only(top: 6), child: Text(asStr(res['diagnosis']), style: const TextStyle(color: Palette.orange, fontSize: 12))),
          const SizedBox(height: 6),
          SelectableText(asStr(res['body_preview']), style: const TextStyle(fontFamily: 'monospace', fontSize: 10)),
        ])),
      ],
      const SizedBox(height: 12),
      Field('Filter routes', _filter, onChanged: (_) => setState(() {})),
      for (final r in shown)
        ListTile(
          dense: true,
          contentPadding: EdgeInsets.zero,
          title: Text(asStr(r['path']), style: const TextStyle(fontFamily: 'monospace', fontSize: 12)),
          subtitle: Text('${(r['methods'] is List ? (r['methods'] as List).join(' ') : '')}  ${asStr(r['description'])}', maxLines: 2, overflow: TextOverflow.ellipsis),
          onTap: r['probeable'] == true && !asStr(r['path']).contains('{') ? () => setState(() => _path.text = asStr(r['path'])) : null,
        ),
    ]);
  }
}

// ---------------------------------------------------------------------------------------------- Database (read-only)
class _DatabaseTab extends StatelessWidget {
  const _DatabaseTab();
  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<Map<String, dynamic>>(
      listen: false,
      load: () async => {'db': _map(await app.api.get('/dev/database')), 'integ': _map(await app.api.get('/dev/database/integrity'))},
      builder: (context, data, refresh) {
        final db = _map(data['db']);
        final integ = _map(data['integ']);
        final conn = _map(db['connection']);
        final mig = _map(db['migration']);
        final bk = _map(db['backup']);
        final last = bk['last_valid'] is Map ? _map(bk['last_valid']) : null;
        final tables = asMapList(db['tables']);
        return ListView(padding: const EdgeInsets.all(14), children: [
          SectionCard(title: 'Database (read-only)', child: Column(children: [
            _kv('Connection', asStr(conn['status']).toUpperCase(), color: asStr(conn['status']) == 'ok' ? Palette.green : Palette.red),
            _kv('Size', fmtBytes(asNum(db['database_size_bytes']))),
            _kv('Schema version', asStr(mig['current'])),
            _kv('Schema', mig['up_to_date'] == true ? 'up to date' : 'BEHIND (run the upgrade)', color: mig['up_to_date'] == true ? Palette.green : Palette.red),
            _kv('Last valid backup', last == null ? 'none' : asStr(last['created']).replaceFirst('T', ' ').split('.').first, color: last == null ? Palette.red : null),
          ])),
          const SizedBox(height: 10),
          SectionCard(title: 'Integrity checks', child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            for (final c in asMapList(integ['checks']))
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 2),
                child: Text('${c['ok'] == true ? 'PASS' : 'FAIL'}  ${asStr(c['check'])} ${asStr(c['detail'])}', style: TextStyle(fontSize: 13, color: c['ok'] == true ? Palette.green : Palette.red)),
              ),
          ])),
          const SizedBox(height: 10),
          SectionCard(title: 'Tables (${tables.length})', child: Column(children: [
            for (final t in tables) _kv(asStr(t['table']), '${asStr(t['rows'], '-')} rows · ${fmtBytes(asNum(t['size_bytes']))}'),
          ])),
        ]);
      },
    );
  }
}

// ---------------------------------------------------------------------------------------------- Network
class _NetworkTab extends StatelessWidget {
  const _NetworkTab();
  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<Map<String, dynamic>>(
      listen: false,
      load: () async => _map(await app.api.get('/dev/network')),
      builder: (context, n, refresh) {
        final t = _map(n['tailscale']);
        final state = asStr(t['state']);
        final peers = asMapList(t['peers']);
        return ListView(padding: const EdgeInsets.all(14), children: [
          SectionCard(title: 'Tailscale (on the server)', child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            _kv('State', state.toUpperCase(), color: state == 'connected' ? Palette.green : (state == 'unknown' ? Palette.muted : Palette.orange)),
            if (asStr(t['detail']).isNotEmpty) Text(asStr(t['detail']), style: const TextStyle(color: Palette.muted, fontSize: 12)),
            if (t['tailscale_ips'] is List) _kv('Server Tailscale IP', (t['tailscale_ips'] as List).join(', ')),
            if (asStr(t['magicdns_name']).isNotEmpty) _kv('MagicDNS name', asStr(t['magicdns_name'])),
            for (final p in peers) _kv('${asStr(p['host'])} (${asStr(p['os'])})', p['online'] == true ? 'online' : 'offline', color: p['online'] == true ? Palette.green : Palette.muted),
          ])),
          const SizedBox(height: 10),
          SectionCard(title: 'Reachability', child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            _kv('Backend', 'reachable (this request arrived)', color: Palette.green),
            _kv('API', asStr(_map(n['api'])['status']).toUpperCase(), color: Palette.green),
            _kv('Last successful login', asStr(n['last_successful_login'], '-').replaceFirst('T', ' ').split('.').first),
            Text(asStr(n['last_successful_login_note']), style: const TextStyle(color: Palette.muted, fontSize: 11)),
          ])),
          const SizedBox(height: 10),
          Text(asStr(n['authorization_note']), style: const TextStyle(color: Palette.muted, fontSize: 12)),
        ]);
      },
    );
  }
}

// ---------------------------------------------------------------------------------------------- Maintenance (controlled operations)
Future<String?> _askDangerous(BuildContext context, {required String title, required String word, required String warning}) {
  final reason = TextEditingController();
  final typed = TextEditingController();
  return showDialog<String>(
    context: context,
    builder: (c) => StatefulBuilder(
      builder: (c, setS) => AlertDialog(
        title: Text(title),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(warning, style: const TextStyle(color: Palette.orange, fontSize: 13)),
            const SizedBox(height: 10),
            Field('Reason (recorded in the audit log)', reason, onChanged: (_) => setS(() {})),
            Field('Type $word to confirm', typed, onChanged: (_) => setS(() {})),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c), child: const Text('Cancel')),
          FilledButton(
            onPressed: canConfirmDangerous(typed: typed.text, word: word, reason: reason.text) ? () => Navigator.pop(c, reason.text.trim()) : null,
            child: const Text('Confirm'),
          ),
        ],
      ),
    ),
  );
}

class _MaintenanceTab extends StatefulWidget {
  const _MaintenanceTab();
  @override
  State<_MaintenanceTab> createState() => _MaintenanceTabState();
}

class _MaintenanceTabState extends State<_MaintenanceTab> {
  int _v = 0;

  Future<void> _post(String path, String ok, [Map<String, dynamic>? body]) async {
    final app = context.read<AppState>();
    final done = await runGuarded(context, () async => app.api.post(path, body), success: ok);
    if (done && mounted) setState(() => _v++);
  }

  Future<void> _logs() async {
    final app = context.read<AppState>();
    try {
      final r = _map(await app.api.get('/dev/maintenance/logs', query: {'lines': 150}));
      final lines = (r['lines'] is List) ? (r['lines'] as List).map((e) => e.toString()).toList() : <String>[];
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (c) => AlertDialog(
          title: const Text('Service log (redacted)'),
          content: SingleChildScrollView(child: SelectableText(lines.isEmpty ? '(log is empty)' : lines.join('\n'), style: const TextStyle(fontFamily: 'monospace', fontSize: 9))),
          actions: [TextButton(onPressed: () => Navigator.pop(c), child: const Text('Close'))],
        ),
      );
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    final canMaint = app.can('dev.maintenance');
    return AsyncView<Map<String, dynamic>>(
      key: ValueKey(_v),
      listen: false,
      load: () async => {
        'backups': canMaint ? _map(await app.api.get('/dev/maintenance/backups')) : <String, dynamic>{},
        'scanner': canMaint ? _map(await app.api.get('/dev/maintenance/drawing-scanner')) : <String, dynamic>{},
      },
      builder: (context, data, refresh) {
        final backups = asMapList(_map(data['backups'])['backups']);
        final warnings = (_map(data['backups'])['warnings'] is List) ? (_map(data['backups'])['warnings'] as List) : const [];
        final sc = _map(data['scanner']);
        return ListView(padding: const EdgeInsets.all(14), children: [
          if (canMaint)
            SectionCard(title: 'Safe checks', child: Wrap(spacing: 8, runSpacing: 8, children: [
              OutlinedButton(onPressed: () => _post('/dev/maintenance/health-check', 'Health check done (see Overview)'), child: const Text('Health check')),
              OutlinedButton(onPressed: () => _post('/dev/maintenance/integrity-check', 'Integrity check done (see Database)'), child: const Text('Integrity check')),
              OutlinedButton(onPressed: _logs, child: const Text('Service log')),
            ])),
          const SizedBox(height: 10),
          SectionCard(title: 'Controlled operations (audited)', child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Wrap(spacing: 8, runSpacing: 8, children: [
              if (canMaint)
                FilledButton(
                  onPressed: () async {
                    final reason = await _askDangerous(context, title: 'Trigger a backup', word: confirmBackupWord, warning: 'Creates and verifies a backup now. This can take a minute.');
                    if (reason != null && context.mounted) await _post('/dev/maintenance/backup', 'Backup created and verified', {'confirm': confirmBackupWord, 'reason': reason});
                  },
                  child: const Text('Trigger backup'),
                ),
              if (app.can('dev.service'))
                FilledButton(
                  style: FilledButton.styleFrom(backgroundColor: Palette.red),
                  onPressed: () async {
                    final reason = await _askDangerous(context, title: 'Restart backend service', word: confirmRestartWord, warning: 'Everyone is disconnected for a short time. Works only when the server runs as the installed service.');
                    if (reason != null && context.mounted) await _post('/dev/maintenance/restart-service', 'Restart requested. The server will be back shortly.', {'confirm': confirmRestartWord, 'reason': reason});
                  },
                  child: const Text('Restart backend'),
                ),
            ]),
            const SizedBox(height: 8),
            const Text('Database restore is not available in the app on purpose: it is done on the server computer (see the Backup and Restore guide).', style: TextStyle(color: Palette.muted, fontSize: 11)),
          ])),
          if (canMaint) ...[
            const SizedBox(height: 10),
            SectionCard(title: 'Backup history', child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              for (final w in warnings) Text(w.toString(), style: const TextStyle(color: Palette.orange, fontSize: 12)),
              if (backups.isEmpty) const Text('No backups yet.', style: TextStyle(color: Palette.red)),
              for (final b in backups.take(8))
                _kv('${asStr(b['name']).replaceAll('tantra_', '').replaceAll('.zip', '')}', '${fmtBytes(asNum(b['bytes']))} · ${b['ok'] == true ? 'verified' : 'PROBLEM'}', color: b['ok'] == true ? Palette.green : Palette.red),
            ])),
            const SizedBox(height: 10),
            SectionCard(title: 'Drawing scanner', child: Column(children: [
              _kv('Interval', '${asInt(sc['interval_minutes'])} min'),
              if (sc['task'] is Map) _kv('Task', asStr(_map(sc['task'])['state']), color: asStr(_map(sc['task'])['state']) == 'ok' ? Palette.green : Palette.red) else _kv('Task', 'not run yet since server start'),
              for (final f in asMapList(sc['folders'])) _kv(asStr(f['label']), asStr(f['verify_state'], 'unknown')),
              _kv('Files', _map(sc['files_by_status']).entries.map((e) => '${e.key}: ${e.value}').join('  ')),
            ])),
          ],
        ]);
      },
    );
  }
}

// ---------------------------------------------------------------------------------------------- Versions
class _VersionsTab extends StatelessWidget {
  const _VersionsTab();
  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<Map<String, dynamic>>(
      listen: false,
      load: () async {
        final v = _map(await app.api.get('/dev/versions'));
        Map<String, dynamic> u = {};
        if (app.can('dev.maintenance')) {
          try {
            u = _map(await app.api.get('/dev/maintenance/updates'));
          } catch (_) {}
        }
        return {'v': v, 'u': u};
      },
      builder: (context, data, refresh) {
        final v = _map(data['v']);
        final u = _map(data['u']);
        final mig = _map(v['database_migration']);
        final inst = _map(v['installation']);
        final desk = _map(v['desktop_frontend']);
        final clients = _map(v['android_clients_seen_since_server_start']);
        return ListView(padding: const EdgeInsets.all(14), children: [
          SectionCard(title: 'Versions', child: Column(children: [
            _kv('Release', asStr(v['release'])),
            _kv('Backend', asStr(v['backend'])),
            _kv('Upgraded from', asStr(v['upgraded_from'])),
            _kv('Desktop frontend', asStr(desk['version'], 'not installed')),
            _kv('This app', appVersion),
            _kv('Database schema', '${asStr(mig['current'])} (head ${asStr(mig['head'])})'),
            _kv('Installation version', asStr(inst['version'], '-')),
            _kv('Last upgrade', asStr(inst['last_upgrade_at'], 'none recorded').replaceFirst('T', ' ').split('.').first),
          ])),
          const SizedBox(height: 10),
          SectionCard(title: 'Apps seen since the server started', child: clients.isEmpty
              ? const Text('No client has reported a version yet.', style: TextStyle(color: Palette.muted))
              : Column(children: [for (final e in clients.entries) _kv(e.key, 'v${asStr(_map(e.value)['version'])}')])),
          if (asStr(u['note']).isNotEmpty) ...[const SizedBox(height: 10), Text(asStr(u['note']), style: const TextStyle(color: Palette.muted, fontSize: 12))],
        ]);
      },
    );
  }
}

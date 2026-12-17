import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import 'worker_profile_screen.dart';

/// Employees (create / deactivate) and machines (register / report faults / maintenance).
class TeamScreen extends StatelessWidget {
  const TeamScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    final tabs = <(String, Widget)>[
      if (app.can('employees.read')) ('People', const _PeopleTab()),
      if (app.can('machines.read')) ('Machines', const _MachinesTab()),
    ];
    return DefaultTabController(
      length: tabs.length,
      child: Column(
        children: [
          TabBar(tabs: [for (final t in tabs) Tab(text: t.$1)]),
          Expanded(child: TabBarView(children: [for (final t in tabs) t.$2])),
        ],
      ),
    );
  }
}

class _PeopleTab extends StatelessWidget {
  const _PeopleTab();

  Future<void> _create(BuildContext context) async {
    final app = context.read<AppState>();
    final roles = asMapList(await app.api.get('/roles'));
    final depts = asMapList(await app.api.get('/departments', query: {'include_inactive': false}));
    final titles = asMapList(await app.api.get('/job-titles'));
    if (!context.mounted) return;
    final user = TextEditingController();
    final name = TextEditingController();
    final pass = TextEditingController();
    final station = TextEditingController();
    String role = 'employee';
    int? dept;
    int? jobTitle;
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: const Text('New employee'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Field('Full name', name),
                Field('Username', user),
                Field('Temporary password (min 8)', pass, obscure: true),
                DropdownButtonFormField<String>(isExpanded: true, 
                  initialValue: role,
                  decoration: const InputDecoration(labelText: 'Role'),
                  items: [
                    for (final r in roles) DropdownMenuItem(value: asStr(r['name']), child: Text(asStr(r['name']))),
                  ],
                  onChanged: (v) => set(() => role = v ?? 'employee'),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<int>(isExpanded: true, 
                  initialValue: dept,
                  decoration: const InputDecoration(labelText: 'Department'),
                  items: [
                    for (final d in depts) DropdownMenuItem(value: asInt(d['id']), child: Text(asStr(d['name']))),
                  ],
                  onChanged: (v) => set(() => dept = v),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<int>(isExpanded: true, 
                  initialValue: jobTitle,
                  decoration: const InputDecoration(labelText: 'Job title (designation)'),
                  items: [
                    for (final t in titles) DropdownMenuItem(value: asInt(t['id']), child: Text(asStr(t['name']))),
                  ],
                  onChanged: (v) => set(() => jobTitle = v),
                ),
                const SizedBox(height: 10),
                Field('Workstation', station),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Create')),
          ],
        ),
      ),
    );
    if (ok == true && context.mounted) {
      await runGuarded(context, () async {
        await app.api.post('/users', {
          'username': user.text.trim(),
          'password': pass.text,
          'full_name': name.text.trim(),
          'role': role,
          if (dept != null) 'department_id': dept,
          if (jobTitle != null) 'job_title_id': jobTitle,
          'workstation': station.text.trim(),
        });
        app.tick++;
      }, success: 'Employee created - they must change the password at first login');
    }
  }

  Future<void> _addDepartment(BuildContext context) async {
    final app = context.read<AppState>();
    final c = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (d) => AlertDialog(
        title: const Text('New department'),
        content: Field('Name', c),
        actions: [
          TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(d, true), child: const Text('Create')),
        ],
      ),
    );
    if (ok == true && context.mounted && c.text.trim().isNotEmpty) {
      await runGuarded(context, () async {
        await app.api.post('/departments', {'name': c.text.trim()});
      }, success: 'Department created');
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      backgroundColor: Colors.transparent,
      floatingActionButton: app.can('employees.write')
          ? FloatingActionButton.extended(
              onPressed: () => _create(context),
              icon: const Icon(Icons.person_add),
              label: const Text('EMPLOYEE'),
            )
          : null,
      body: AsyncView<List<Map<String, dynamic>>>(
        load: () async => asMapList(await app.api.get('/users')),
        builder: (context, users, refresh) => ListView(
          padding: const EdgeInsets.fromLTRB(12, 10, 12, 90),
          children: [
            if (app.can('system.configure') || app.can('employees.write'))
              Align(
                alignment: Alignment.centerRight,
                child: Wrap(
                  spacing: 4,
                  children: [
                    if (app.can('employees.write'))
                      TextButton.icon(
                        onPressed: () => showDialog<void>(context: context, builder: (_) => const _DepartmentsDialog()),
                        icon: const Icon(Icons.apartment),
                        label: const Text('Departments'),
                      ),
                    if (app.can('system.configure'))
                      TextButton.icon(
                        onPressed: () => _addDepartment(context),
                        icon: const Icon(Icons.add_business),
                        label: const Text('Add department'),
                      ),
                  ],
                ),
              ),
            for (final u in users)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Card(
                  child: ListTile(
                    onTap: () => Navigator.of(context).push(
                      MaterialPageRoute(builder: (_) => WorkerProfileScreen(userId: asInt(u['id']))),
                    ),
                    leading: CircleAvatar(
                      backgroundColor: (asBool(u['is_active'], true) ? Palette.amber : Palette.muted).withOpacity(0.2),
                      child: u['xp_enabled'] == false
                          ? const Icon(Icons.shield_outlined, size: 18)
                          : Text('${asInt(u['level'], 1)}', style: const TextStyle(fontWeight: FontWeight.w900)),
                    ),
                    title: Text(
                      asStr(u['full_name']),
                      style: TextStyle(decoration: asBool(u['is_active'], true) ? null : TextDecoration.lineThrough),
                    ),
                    subtitle: Text(
                      '${u['job_title'] != null ? '${u['job_title']} | ' : ''}${asStr(u['role'])}${u['department'] != null ? ' | ${u['department']}' : ''}${u['xp_enabled'] == false ? '' : ' | ${asInt(u['xp'])} XP'}',
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                    trailing: app.can('users.deactivate') && asInt(u['id']) != app.user!.id
                        ? PopupMenuButton<String>(
                            onSelected: (v) async {
                              final active = asBool(u['is_active'], true);
                              if (v == 'toggle') {
                                final ok = await confirmDialog(
                                  context,
                                  active ? 'Deactivate account?' : 'Reactivate account?',
                                  active
                                      ? '${u['full_name']} will be signed out immediately and cannot log in.'
                                      : '${u['full_name']} will be able to log in again.',
                                );
                                if (ok && context.mounted) {
                                  await runGuarded(context, () async {
                                    await app.api.post('/users/${u['id']}/${active ? 'deactivate' : 'reactivate'}');
                                    app.tick++;
                                  });
                                }
                              }
                            },
                            itemBuilder: (_) => [
                              PopupMenuItem(
                                value: 'toggle',
                                child: Text(asBool(u['is_active'], true) ? 'Deactivate' : 'Reactivate'),
                              ),
                            ],
                          )
                        : null,
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _MachinesTab extends StatelessWidget {
  const _MachinesTab();

  Future<void> _add(BuildContext context) async {
    final app = context.read<AppState>();
    final name = TextEditingController();
    final cat = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Register machine'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [Field('Name (e.g. Laser Cutting Machine 3)', name), Field('Category', cat)],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Add')),
        ],
      ),
    );
    if (ok == true && context.mounted && name.text.trim().isNotEmpty) {
      await runGuarded(context, () async {
        await app.api.post('/machines', {'name': name.text.trim(), 'category': cat.text.trim()});
        app.tick++;
      }, success: 'Machine registered');
    }
  }

  Future<void> _actions(BuildContext context, Map<String, dynamic> m) async {
    final app = context.read<AppState>();
    final choice = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: Palette.surface,
      builder: (c) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(
              title: Text(asStr(m['name']), style: const TextStyle(fontWeight: FontWeight.w800)),
              subtitle: Text(statusLabel(asStr(m['status']))),
            ),
            if (app.can('machines.report'))
              ListTile(
                leading: const Icon(Icons.report_problem, color: Palette.red),
                title: const Text('Report a fault'),
                onTap: () => Navigator.pop(c, 'fault'),
              ),
            if (app.can('machines.write')) ...[
              ListTile(
                leading: const Icon(Icons.check_circle, color: Palette.green),
                title: const Text('Mark operational'),
                onTap: () => Navigator.pop(c, 'operational'),
              ),
              ListTile(
                leading: const Icon(Icons.build, color: Palette.amber),
                title: const Text('Mark under maintenance'),
                onTap: () => Navigator.pop(c, 'maintenance'),
              ),
              ListTile(
                leading: const Icon(Icons.note_add),
                title: const Text('Log maintenance work'),
                onTap: () => Navigator.pop(c, 'log'),
              ),
            ],
          ],
        ),
      ),
    );
    if (choice == null || !context.mounted) return;
    if (choice == 'fault' || choice == 'log') {
      final text = TextEditingController();
      final ok = await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
          title: Text(choice == 'fault' ? 'What is wrong?' : 'Maintenance performed'),
          content: Field('Description', text, lines: 3),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Send')),
          ],
        ),
      );
      if (ok != true || !context.mounted || text.text.trim().length < 3) return;
      await runGuarded(context, () async {
        if (choice == 'fault') {
          await app.api.post('/machines/${m['id']}/report-fault', {'reason': text.text.trim()});
        } else {
          await app.api.post('/machines/${m['id']}/maintenance', {'description': text.text.trim()});
        }
        app.tick++;
      }, success: choice == 'fault' ? 'Fault reported - administrators notified' : 'Logged');
    } else {
      await runGuarded(context, () async {
        await app.api.post('/machines/${m['id']}/status', {'status': choice});
        app.tick++;
      });
    }
  }

  Future<void> _remove(BuildContext context, Map<String, dynamic> m) async {
    final app = context.read<AppState>();
    if (!await confirmDialog(
      context,
      'Remove ${asStr(m['name'])}?',
      'Open tasks lose this machine. If production history already names it, the machine is hidden (retired) instead of erased.',
      ok: 'Remove',
    )) {
      return;
    }
    if (!context.mounted) return;
    await runGuarded(context, () async {
      final r = await app.api.delete('/machines/${m['id']}');
      app.tick++;
      if (context.mounted && r is Map && r['archived'] == true) toast(context, asStr(r['message'], 'Machine retired'));
    }, success: null);
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      backgroundColor: Colors.transparent,
      floatingActionButton: app.can('machines.write')
          ? FloatingActionButton.extended(
              onPressed: () => _add(context),
              icon: const Icon(Icons.add),
              label: const Text('MACHINE'),
            )
          : null,
      body: AsyncView<List<Map<String, dynamic>>>(
        load: () async => asMapList(await app.api.get('/machines')),
        builder: (context, ms, refresh) {
          if (ms.isEmpty) return const EmptyState('No machines registered.', icon: Icons.precision_manufacturing);
          return ListView(
            padding: const EdgeInsets.fromLTRB(12, 10, 12, 90),
            children: [
              for (final m in ms)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Card(
                    child: ListTile(
                      onTap: () => _actions(context, m),
                      leading: Icon(
                        Icons.precision_manufacturing,
                        color: asStr(m['status']) == 'operational' ? Palette.green : Palette.red,
                      ),
                      title: Text(asStr(m['name'])),
                      subtitle: Text(asStr(m['category'])),
                      trailing: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Flexible(child: Chip(label: Text(statusLabel(asStr(m['status']))))),
                          if (app.can('machines.write'))
                            IconButton(
                              tooltip: 'Remove machine',
                              icon: const Icon(Icons.delete_outline, size: 20),
                              onPressed: () => _remove(context, m),
                            ),
                        ],
                      ),
                    ),
                  ),
                ),
            ],
          );
        },
      ),
    );
  }
}


/// Lists the departments and lets an administrator remove one (its people and machines are kept, just detached).
class _DepartmentsDialog extends StatefulWidget {
  const _DepartmentsDialog();
  @override
  State<_DepartmentsDialog> createState() => _DepartmentsDialogState();
}

class _DepartmentsDialogState extends State<_DepartmentsDialog> {
  late Future<List<Map<String, dynamic>>> _future;

  Future<List<Map<String, dynamic>>> _load() async =>
      asMapList(await context.read<AppState>().api.get('/departments', query: {'include_inactive': false}));

  @override
  void initState() {
    super.initState();
    _future = Future<void>.value().then((_) => _load());
  }

  Future<void> _delete(Map<String, dynamic> d) async {
    final app = context.read<AppState>();
    if (!await confirmDialog(
      context,
      'Remove ${asStr(d['name'])}?',
      'Its employees and machines stay, but no longer belong to a department.',
      ok: 'Remove',
    )) {
      return;
    }
    if (!mounted) return;
    final ok = await runGuarded(context, () async {
      final r = await app.api.delete('/departments/${d['id']}');
      if (mounted && r is Map && r['archived'] == true) toast(context, asStr(r['message'], 'Department hidden'));
    });
    if (ok && mounted) {
      app.tick++;
      setState(() {
        _future = _load();
      });
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Departments'),
    content: SizedBox(
      width: double.maxFinite,
      child: FutureBuilder<List<Map<String, dynamic>>>(
        future: _future,
        builder: (c, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const SizedBox(height: 80, child: Center(child: CircularProgressIndicator()));
          }
          if (snap.hasError) return Text(errText(snap.error!));
          final list = snap.data ?? const <Map<String, dynamic>>[];
          if (list.isEmpty) return const Text('No departments.');
          return ListView(
            shrinkWrap: true,
            children: [
              for (final d in list)
                ListTile(
                  dense: true,
                  title: Text(asStr(d['name']), maxLines: 1, overflow: TextOverflow.ellipsis),
                  trailing: IconButton(
                    tooltip: 'Remove department',
                    icon: const Icon(Icons.delete_outline),
                    onPressed: () => _delete(d),
                  ),
                ),
            ],
          );
        },
      ),
    ),
    actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('Close'))],
  );
}

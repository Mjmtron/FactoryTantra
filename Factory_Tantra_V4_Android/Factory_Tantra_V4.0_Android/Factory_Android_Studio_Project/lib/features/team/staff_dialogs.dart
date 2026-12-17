import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/network/api_exception.dart';
import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/widgets.dart';

/// Owner/administrator actions on one employee. Every action is a server call; the server enforces the rules
/// (rank, permissions), the app only collects the input and shows the result.

Future<bool> showEditEmployeeDialog(BuildContext context, Map<String, dynamic> u) async {
  final app = context.read<AppState>();
  List<Map<String, dynamic>> titles, depts, roles;
  try {
    titles = asMapList(await app.api.get('/job-titles'));
    depts = asMapList(await app.api.get('/departments', query: {'include_inactive': false}));
    roles = app.can('employees.read') ? asMapList(await app.api.get('/roles')) : <Map<String, dynamic>>[];
  } catch (e) {
    if (context.mounted) toast(context, errText(e), error: true);
    return false;
  }
  if (!context.mounted) return false;
  final name = TextEditingController(text: asStr(u['full_name']));
  final user = TextEditingController(text: asStr(u['username']));
  final phone = TextEditingController(text: asStr(u['phone']));
  final station = TextEditingController(text: asStr(u['workstation']));
  int? jt = titles.any((t) => asInt(t['id']) == asInt(u['job_title_id'])) ? asInt(u['job_title_id']) : null;
  int? dept = depts.any((d) => asInt(d['id']) == asInt(u['department_id'])) ? asInt(u['department_id']) : null;
  String role = asStr(u['role']);
  if (!roles.any((r) => asStr(r['name']) == role)) role = '';
  final ok = await showDialog<bool>(
    context: context,
    builder: (c) => StatefulBuilder(
      builder: (c, set) => AlertDialog(
        title: const Text('Edit employee'),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Field('Full name', name),
            Field('Username (used to sign in)', user),
            Field('Phone', phone, keyboard: TextInputType.phone),
            DropdownButtonFormField<int?>(isExpanded: true, 
              initialValue: jt,
              decoration: const InputDecoration(labelText: 'Job title'),
              items: [
                const DropdownMenuItem<int?>(value: null, child: Text('- none -')),
                for (final t in titles) DropdownMenuItem<int?>(value: asInt(t['id']), child: Text(asStr(t['name']))),
              ],
              onChanged: (v) => set(() => jt = v),
            ),
            const SizedBox(height: 10),
            DropdownButtonFormField<int?>(isExpanded: true, 
              initialValue: dept,
              decoration: const InputDecoration(labelText: 'Department'),
              items: [
                const DropdownMenuItem<int?>(value: null, child: Text('- none -')),
                for (final d in depts) DropdownMenuItem<int?>(value: asInt(d['id']), child: Text(asStr(d['name']))),
              ],
              onChanged: (v) => set(() => dept = v),
            ),
            const SizedBox(height: 10),
            Field('Workstation', station),
            if (roles.isNotEmpty && role.isNotEmpty)
              DropdownButtonFormField<String>(isExpanded: true, 
                initialValue: role,
                decoration: const InputDecoration(labelText: 'Role (what they may do)'),
                items: [for (final r in roles) DropdownMenuItem(value: asStr(r['name']), child: Text(asStr(r['name'])))],
                onChanged: (v) => set(() => role = v ?? role),
              ),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Save')),
        ],
      ),
    ),
  );
  if (ok != true || !context.mounted) return false;
  final body = <String, dynamic>{};
  if (name.text.trim() != asStr(u['full_name']) && name.text.trim().isNotEmpty) body['full_name'] = name.text.trim();
  if (user.text.trim() != asStr(u['username']) && user.text.trim().isNotEmpty) body['username'] = user.text.trim();
  if (phone.text.trim() != asStr(u['phone'])) body['phone'] = phone.text.trim();
  if (station.text.trim() != asStr(u['workstation'])) body['workstation'] = station.text.trim();
  if ((jt ?? 0) != asInt(u['job_title_id'])) body['job_title_id'] = jt;
  if ((dept ?? 0) != asInt(u['department_id'])) body['department_id'] = dept;
  if (role.isNotEmpty && role != asStr(u['role'])) body['role'] = role;
  if (body.isEmpty) {
    toast(context, 'Nothing changed');
    return false;
  }
  return runGuarded(context, () async {
    await app.api.patch('/users/${u['id']}', body);
    app.tick++;
  }, success: 'Saved');
}

Future<bool> showAwardXpDialog(BuildContext context, Map<String, dynamic> u) async {
  final app = context.read<AppState>();
  final xp = TextEditingController(text: '50');
  final reason = TextEditingController();
  final ok = await showDialog<bool>(
    context: context,
    builder: (c) => StatefulBuilder(
      builder: (c, set) => AlertDialog(
        title: Text('Bonus credits for ${asStr(u['full_name'])}'),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Wrap(spacing: 8, children: [
              for (final v in const [25, 50, 100, 250, 500]) ActionChip(label: Text('+$v'), onPressed: () => set(() => xp.text = '$v')),
            ]),
            const SizedBox(height: 10),
            Field('XP to award (1 - 10000)', xp, keyboard: TextInputType.number),
            Field('Reason (the employee sees this)', reason, lines: 2),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Award')),
        ],
      ),
    ),
  );
  final amount = int.tryParse(xp.text.trim());
  if (ok != true || !context.mounted) return false;
  if (amount == null || amount < 1 || amount > 10000 || reason.text.trim().length < 3) {
    toast(context, 'Enter 1-10000 XP and a reason of at least 3 characters', error: true);
    return false;
  }
  return runGuarded(context, () async {
    await app.api.post('/users/${u['id']}/award-xp', {'xp': amount, 'reason': reason.text.trim()});
    app.tick++;
  }, success: '+$amount XP awarded');
}

Future<bool> showResetPasswordDialog(BuildContext context, Map<String, dynamic> u) async {
  final app = context.read<AppState>();
  final pw = TextEditingController();
  final ok = await showDialog<bool>(
    context: context,
    builder: (c) => AlertDialog(
      title: Text('New password for ${asStr(u['full_name'])}'),
      content: Column(mainAxisSize: MainAxisSize.min, children: [
        const Text('They are signed out everywhere and must choose their own password at the next sign-in.', style: TextStyle(fontSize: 12)),
        const SizedBox(height: 10),
        Field('Temporary password (min 8)', pw, obscure: true),
      ]),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Set password')),
      ],
    ),
  );
  if (ok != true || !context.mounted) return false;
  if (pw.text.length < 8) {
    toast(context, 'Password must be at least 8 characters', error: true);
    return false;
  }
  return runGuarded(context, () async {
    await app.api.patch('/users/${u['id']}', {'password': pw.text});
    app.tick++;
  }, success: 'Password changed');
}

Future<bool> toggleActive(BuildContext context, Map<String, dynamic> u) async {
  final app = context.read<AppState>();
  final active = asBool(u['is_active'], true);
  final go = await confirmDialog(
    context,
    active ? 'Deactivate account?' : 'Reactivate account?',
    active
        ? '${asStr(u['full_name'])} will be signed out immediately and cannot sign in. Their unfinished tasks go back to the pool (or are re-assigned automatically if that is switched on). History is kept.'
        : '${asStr(u['full_name'])} will be able to sign in again.',
    ok: active ? 'DEACTIVATE' : 'REACTIVATE',
  );
  if (!go || !context.mounted) return false;
  return runGuarded(context, () async {
    await app.api.post('/users/${u['id']}/${active ? 'deactivate' : 'reactivate'}');
    app.tick++;
  }, success: active ? 'Deactivated' : 'Reactivated');
}

/// "Remove employee": deletes the account if it never did anything; otherwise offers to deactivate instead.
Future<bool> removeEmployee(BuildContext context, Map<String, dynamic> u) async {
  final app = context.read<AppState>();
  final go = await confirmDialog(
    context,
    'Remove ${asStr(u['full_name'])}?',
    'Accounts that never signed in or did any work are deleted permanently. Anyone with history is deactivated instead, so records keep their author.',
    ok: 'REMOVE',
  );
  if (!go || !context.mounted) return false;
  try {
    await app.api.delete('/users/${u['id']}');
    app.tick++;
    if (context.mounted) toast(context, 'Account deleted');
    return true;
  } on ApiException catch (e) {
    if (e.status == 409 && context.mounted) {
      final deactivate = await confirmDialog(context, 'Cannot delete', '${e.message}\n\nDeactivate this account instead?', ok: 'DEACTIVATE');
      if (deactivate && context.mounted) return toggleActive(context, {...u, 'is_active': true});
    } else if (context.mounted) {
      toast(context, e.message, error: true);
    }
    return false;
  } catch (e) {
    if (context.mounted) toast(context, errText(e), error: true);
    return false;
  }
}

/// Edit my own name, username and phone (server: PATCH /auth/me).
Future<bool> showEditSelfDialog(BuildContext context, Map<String, dynamic> u) async {
  final app = context.read<AppState>();
  final name = TextEditingController(text: asStr(u['full_name']));
  final user = TextEditingController(text: asStr(u['username']));
  final phone = TextEditingController(text: asStr(u['phone']));
  final ok = await showDialog<bool>(
    context: context,
    builder: (c) => AlertDialog(
      title: const Text('My details'),
      content: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Field('Full name', name),
          Field('Username (used to sign in)', user),
          Field('Phone', phone, keyboard: TextInputType.phone),
        ]),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Save')),
      ],
    ),
  );
  if (ok != true || !context.mounted) return false;
  final body = <String, dynamic>{};
  if (name.text.trim().isNotEmpty && name.text.trim() != asStr(u['full_name'])) body['full_name'] = name.text.trim();
  if (user.text.trim().isNotEmpty && user.text.trim() != asStr(u['username'])) body['username'] = user.text.trim();
  if (phone.text.trim() != asStr(u['phone'])) body['phone'] = phone.text.trim();
  if (body.isEmpty) {
    toast(context, 'Nothing changed');
    return false;
  }
  return runGuarded(context, () async {
    await app.api.patch('/auth/me', body);
    await app.reloadProfile();
    app.tick++;
  }, success: body.containsKey('username') ? 'Saved - sign in with the new username next time' : 'Saved');
}

/// Change my own password (server: POST /auth/change-password).
Future<bool> showChangePasswordDialog(BuildContext context) async {
  final app = context.read<AppState>();
  final oldPw = TextEditingController();
  final newPw = TextEditingController();
  final again = TextEditingController();
  final ok = await showDialog<bool>(
    context: context,
    builder: (c) => AlertDialog(
      title: const Text('Change password'),
      content: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Field('Current password', oldPw, obscure: true),
          Field('New password (min 8)', newPw, obscure: true),
          Field('New password again', again, obscure: true),
        ]),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Change')),
      ],
    ),
  );
  if (ok != true || !context.mounted) return false;
  if (newPw.text.length < 8) {
    toast(context, 'The new password must be at least 8 characters', error: true);
    return false;
  }
  if (newPw.text != again.text) {
    toast(context, 'The two new passwords do not match', error: true);
    return false;
  }
  return runGuarded(context, () async {
    await app.api.post('/auth/change-password', {'old_password': oldPw.text, 'new_password': newPw.text});
  }, success: 'Password changed');
}

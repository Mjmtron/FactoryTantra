// Live verification of the V2.3 app core (V23Api + awi_rules) against a running server with FRESH demo data:
//   python -m scripts.create_owner --username owner --full-name "Factory Owner" --password 'Owner@12345'
//   python -m seed.sample_data ; uvicorn app.main:app
//   dart run tool/verify_v23.dart http://127.0.0.1:8000
// Covers: XP ledger + settings, correction request/approval/XP difference, my-entries, skills + assessment,
// training, performance, achievements, leaderboards, anomaly flags, intelligence dashboard, permissions.
import 'dart:io';

import 'package:factory_tantra/core/network/api_client.dart';
import 'package:factory_tantra/core/network/api_exception.dart';
import 'package:factory_tantra/core/network/http_transport.dart';
import 'package:factory_tantra/core/network/token_store.dart';
import 'package:factory_tantra/core/util/json_util.dart';
import 'package:factory_tantra/core/v23/awi_rules.dart';
import 'package:factory_tantra/core/v23/v23_api.dart';

class IoTransport implements HttpTransport {
  final HttpClient _c = HttpClient();
  @override
  Future<TransportResponse> send(String method, Uri url,
      {Map<String, String>? headers, List<int>? body, Duration timeout = const Duration(seconds: 15)}) async {
    try {
      final req = await _c.openUrl(method, url).timeout(timeout);
      headers?.forEach(req.headers.set);
      if (body != null) req.add(body);
      final res = await req.close().timeout(timeout);
      final bytes = <int>[];
      await for (final chunk in res) {
        bytes.addAll(chunk);
      }
      return TransportResponse(res.statusCode, bytes);
    } on SocketException catch (e) {
      throw NetworkException(e.message);
    }
  }
}

int passed = 0, failed = 0;
void check(String name, bool ok, [String detail = '']) {
  if (ok) {
    passed++;
    stdout.writeln('  PASS  $name');
  } else {
    failed++;
    stdout.writeln('  FAIL  $name ${detail.isEmpty ? '' : '-> $detail'}');
  }
}

Future<ApiClient> login(String base, String user, String pw) async {
  final c = ApiClient(baseUrl: base, transport: IoTransport(), tokens: MemoryTokenStore());
  await c.login(user, pw, device: 'verify-v23');
  return c;
}

Future<int?> statusOf(Future<dynamic> Function() f) async {
  try {
    await f();
    return 200;
  } on ApiException catch (e) {
    return e.status;
  }
}

Future<void> main(List<String> args) async {
  final base = args.isEmpty ? 'http://127.0.0.1:8000' : args.first;
  final owner = await login(base, 'owner', 'Owner@12345');
  final admin = await login(base, 'admin1', 'Demo@12345');
  final emp = await login(base, 'designer1', 'Demo@12345');
  final other = await login(base, 'laser1', 'Demo@12345');
  final empId = asInt(((await emp.get('/auth/me')) as Map<String, dynamic>)['id']);

  stdout.writeln('--- XP settings (owner only)');
  final cfg0 = await owner.xpConfig();
  check('default mode is the V2.2 formula', cfg0['mode'] == 'legacy' && asDouble((cfg0['config'] as Map)['weights']['quality']) == 40);
  check('admin cannot read XP settings', await statusOf(() => admin.xpConfig()) == 403);
  check('weights not totalling 100 are refused by the server', await statusOf(() => owner.saveXpConfig({'weights': {'quality': 99}})) == 422);
  check('the same rule is checked locally (awi_rules)', validateWeights({'quality': 99, 'complexity': 25, 'productivity': 15, 'consistency': 10, 'team': 10}) != null);
  final saved = await owner.saveXpConfig({'weights': {'quality': 30, 'complexity': 35}});
  check('valid weights are saved', asDouble((saved['config'] as Map)['weights']['complexity']) == 35);
  await owner.saveXpConfig({'weights': {'quality': 40, 'complexity': 25}});

  stdout.writeln('--- a production entry feeds the ledger');
  final orders = asMapList(await admin.get('/orders', query: {'search': 'DEMO-001'}));
  final comps = asMapList(await admin.get('/components', query: {'order_id': orders.first['id']}));
  final comp = (await admin.get('/components/${comps.first['id']}')) as Map<String, dynamic>;
  final step = asMapList(comp['steps']).first;
  final stepId = asInt(step['id']);
  await admin.post('/tasks/$stepId/assign', {'assignee_id': empId});
  final xp0 = await emp.myXp();
  final earned0 = asInt((xp0['balances'] as Map)['earned']);
  final prog = (await emp.post('/tasks/$stepId/progress', {'completed': 8, 'rejected': 0})) as Map<String, dynamic>;
  final logId = asInt(prog['log_id']);
  final xp1 = await emp.myXp();
  final b1 = xp1['balances'] as Map;
  check('Earned XP rose by exactly the XP awarded', asInt(b1['earned']) - earned0 == asInt(prog['xp_awarded']) && asInt(prog['xp_awarded']) > 0, '$b1 / ${prog['xp_awarded']}');
  check('ledger shows the award with a reason', asMapList(xp1['history']).any((h) => h['kind'] == 'award' && asStr(h['reason']).isNotEmpty));
  check('another employee cannot read this XP history', await statusOf(() => other.userXp(empId)) == 403);

  stdout.writeln('--- corrections');
  final entries = await emp.myEntries();
  check('my-entries lists the new entry', entries.any((e) => asInt(e['log_id']) == logId && asInt(e['completed']) == 8));
  final classes = await emp.errorClasses();
  check('error classes include the external causes', classes.where((c) => c['external'] == true).map((c) => c['code']).toSet().containsAll(externalCauses));
  check('same numbers refused locally', validateCorrection(originalCompleted: 8, originalRejected: 0, completedText: '8', rejectedText: '0', reason: 'Typed wrong', errorClass: 'incorrect_quantity') != null);
  check('same numbers refused by the server', await statusOf(() => emp.requestCorrection({'production_log_id': logId, 'corrected_completed': 8, 'corrected_rejected': 0, 'reason': 'Typed wrong', 'error_class': 'incorrect_quantity'})) == 422);
  final corr = await emp.requestCorrection({'production_log_id': logId, 'corrected_completed': 5, 'corrected_rejected': 0, 'reason': 'Typed 8 instead of 5', 'error_class': 'incorrect_quantity'});
  check('request is pending, nothing changed yet', corr['status'] == 'pending' && asInt(((await emp.myXp())['balances'] as Map)['earned']) == asInt(b1['earned']));
  check('second request for the same entry is refused (409)', await statusOf(() => emp.requestCorrection({'production_log_id': logId, 'corrected_completed': 4, 'corrected_rejected': 0, 'reason': 'again please', 'error_class': 'incorrect_quantity'})) == 409);
  check('employee cannot approve own correction', await statusOf(() => emp.decideCorrection(asInt(corr['id']), true, '')) == 403);
  check('admin sees it in the inbox', (await admin.corrections(status: 'pending')).any((c) => asInt(c['id']) == asInt(corr['id'])));
  final done = await admin.decideCorrection(asInt(corr['id']), true, '');
  check('approved with a negative XP difference', done['status'] == 'approved' && asInt(done['xp_delta']) < 0, '$done');
  final xp2 = await emp.myXp();
  check('XP history keeps the award AND shows the reversal', asMapList(xp2['history']).where((h) => h['kind'] == 'reversal').length == 1 && asMapList(xp2['history']).any((h) => h['kind'] == 'award'));
  check('balance = old balance + difference (never below zero)', asInt((xp2['balances'] as Map)['earned']) == asInt(b1['earned']) + asInt(done['xp_delta']) && asInt((xp2['balances'] as Map)['earned']) >= 0);
  check('my-entries shows the approved correction', (await emp.myEntries()).firstWhere((e) => asInt(e['log_id']) == logId)['correction_status'] == 'approved');

  stdout.writeln('--- skills, training, assessment');
  final procs = asMapList(await admin.get('/processes'));
  final designing = asInt(procs.firstWhere((p) => p['name'] == 'Designing')['id']);
  final s0 = asMapList((await emp.mySkills())['skills']);
  check('production created a skill profile (not yet verified)', s0.any((s) => asInt(s['process_id']) == designing && s['verified'] == false));
  check('employee cannot assess', await statusOf(() => emp.assess(empId, designing, 90, 'practical', '')) == 403);
  final a = await admin.assess(empId, designing, 90, 'practical', 'Cutting test passed');
  check('assessment verifies the skill and raises the level', a['verified'] == true && ['Advanced', 'Expert'].contains(a['level']) && skillLevel(asDouble(a['rating'])) == a['level'], '$a');
  check('colleague cannot read this skill profile', await statusOf(() => other.userSkills(empId)) == 403);
  final t = await admin.addTraining({'user_id': empId, 'title': 'Nesting basics', 'process_id': designing, 'completed': true});
  check('training recorded as completed', t['status'] == 'completed' && (await emp.training(empId)).isNotEmpty);

  stdout.writeln('--- performance, achievements, boards');
  final perf = await emp.myPerformance();
  final q = perf['quality'] as Map;
  check('performance reflects the corrected numbers (5 good)', asInt(q['good']) == 5 && asInt(q['rejected']) == 0, '$q');
  check('attendance is declared not recorded', (perf['attendance'] as Map)['recorded'] == false);
  check('colleague cannot read my performance', await statusOf(() => other.userPerformance(empId)) == 403);
  check('admin can read it', await statusOf(() => admin.userPerformance(empId)) == 200);
  final ach = await emp.myAchievements();
  final codes = ach.map((x) => x['code']).toSet();
  check('the 8 V2.3 badges exist', codes.containsAll(['quality_champion', 'productivity_champion', 'team_player', 'consistency_champion', 'skill_growth', 'problem_solver', 'process_improvement', 'training_mentor']));
  final ev = await admin.evaluateAchievements();
  check('evaluation gives Skill Growth for the assessment', asMapList(ev['awarded']).any((x) => asInt(x['user_id']) == empId && x['code'] == 'skill_growth'), '$ev');
  check('badge now shows as earned', (await emp.myAchievements()).firstWhere((x) => x['code'] == 'skill_growth')['earned'] == true);
  final lb = await emp.leaderboards();
  check('five separate boards', ((lb['boards'] as Map).keys.toSet()).containsAll(['quality', 'productivity', 'team', 'improvement', 'mentoring']));

  stdout.writeln('--- flags and dashboard');
  await emp.post('/tasks/$stepId/progress', {'completed': 1, 'rejected': 0});
  await emp.post('/tasks/$stepId/progress', {'completed': 1, 'rejected': 0});
  final flags = await admin.anomalies();
  check('identical double entry is flagged (not blocked)', flags.any((f) => f['kind'] == 'repeated_identical'));
  check('employee cannot browse flags', await statusOf(() => emp.anomalies()) == 403);
  await admin.reviewAnomaly(asInt(flags.first['id']), 'dismissed', 'double tap');
  final dash = await admin.intelligence();
  check('dashboard separates facts from generated suggestions', dash.keys.toSet().containsAll(['measured', 'recommendations']) && (dash['recommendations'] as Map)['generated'] == true);
  check('employee cannot open the dashboard', await statusOf(() => emp.intelligence()) == 403);
  final recs = await admin.skillRecommendations();
  check('recommendations are labelled generated', recs['generated'] == true);
  check('owner has no XP account', (await owner.myXp())['enabled'] == false);

  stdout.writeln('\n$passed passed, $failed failed');
  exit(failed == 0 ? 0 : 1);
}

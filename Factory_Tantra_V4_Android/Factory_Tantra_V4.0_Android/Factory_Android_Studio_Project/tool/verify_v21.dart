// Live verification of the V2.1 core additions against a running server with demo data and an owner account:
//   python -m scripts.create_owner --username owner --full-name "Factory Owner" --password 'Owner@12345'
//   python -m seed.sample_data ; uvicorn app.main:app
//   dart run tool/verify_v21.dart http://127.0.0.1:8000
// Covers: form validation / drafts / duplicate-submit guard, server field errors, task claiming, preferences,
// sheet inventory, Excel preview -> decisions -> approve, QR / scan / drawing pages, order tree, system health.
import 'dart:convert';
import 'dart:io';

import 'package:factory_tantra/core/forms/form_rules.dart';
import 'package:factory_tantra/core/forms/submit_controller.dart';
import 'package:factory_tantra/core/network/api_client.dart';
import 'package:factory_tantra/core/network/api_exception.dart';
import 'package:factory_tantra/core/network/http_transport.dart';
import 'package:factory_tantra/core/network/token_store.dart';
import 'package:factory_tantra/core/util/json_util.dart';
import 'package:factory_tantra/core/v21/excel_decisions.dart';
import 'package:factory_tantra/core/v21/v21_api.dart';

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
  await c.login(user, pw, device: 'verify-v21');
  return c;
}

bool isPng(List<int> b) => b.length > 8 && b[0] == 0x89 && b[1] == 0x50 && b[2] == 0x4E && b[3] == 0x47;

Future<void> main(List<String> args) async {
  final base = args.isEmpty ? 'http://127.0.0.1:8000' : args.first;
  final admin = await login(base, 'admin1', 'Demo@12345');
  final owner = await login(base, 'owner', 'Owner@12345');
  final emp = await login(base, 'designer1', 'Demo@12345');
  final me = (await emp.get('/auth/me')) as Map<String, dynamic>;
  final empId = asInt(me['id']);

  stdout.writeln('--- forms: validation, drafts, duplicate guard');
  final spec = FormSpec([
    FieldSpec('quantity', 'Quantity', mandatory: true, validators: [Rules.wholeNumber(min: 1)]),
    FieldSpec('rejected', 'Rejected', validators: [Rules.wholeNumber(min: 0)]),
    FieldSpec('machine', 'Machine', mandatory: true),
  ]);
  final errs = spec.validate({'quantity': '25', 'rejected': '2', 'machine': ''});
  check('missing mandatory field is flagged with a clear message', errs['machine'] == 'Machine is required' && errs.errors.length == 1, '${errs.errors}');
  check('optional blank field is fine, bad numbers flagged together',
      spec.validate({'quantity': '0', 'rejected': 'x', 'machine': 'M1'}).errors.length == 2);
  check('mandatory fields are starred', spec.field('machine')!.displayLabel == 'Machine *' && spec.field('rejected')!.displayLabel == 'Rejected');
  final drafts = MemoryDraftStore();
  final ctl = SubmitController(spec: spec, drafts: drafts, draftKey: 'progress:1');
  var sent = 0;
  final vals = {'quantity': '25', 'rejected': '2', 'machine': ''};
  final o1 = await ctl.submit(vals, () async => sent++);
  check('invalid form: nothing sent, values preserved as draft', o1.status == SubmitStatus.invalid && sent == 0 && (await ctl.restoreDraft())!['quantity'] == '25' && (await ctl.restoreDraft())!['rejected'] == '2');
  vals['machine'] = 'Laser 1';
  final o2 = await ctl.submit(vals, () async => sent++);
  check('after correcting one field the same entries are submitted', o2.ok && sent == 1 && await ctl.restoreDraft() == null);
  final slow = SubmitController(spec: spec, drafts: drafts, draftKey: 'p2');
  var slowSent = 0;
  final futures = [for (var i = 0; i < 3; i++) slow.submit(vals, () async { slowSent++; await Future<void>.delayed(const Duration(milliseconds: 150)); })];
  final outs = await Future.wait(futures);
  check('triple tap sends exactly once', slowSent == 1 && outs.where((o) => o.ok).length == 1 && outs.where((o) => o.status == SubmitStatus.duplicate).length == 2);
  final dead = ApiClient(baseUrl: 'http://127.0.0.1:1', transport: IoTransport(), tokens: MemoryTokenStore());
  final net = SubmitController(spec: spec, drafts: drafts, draftKey: 'p3');
  final o3 = await net.submit(vals, () => dead.get('/health'));
  check('network failure keeps the draft and allows retry', o3.status == SubmitStatus.networkError && o3.canRetry && (await net.restoreDraft())!['machine'] == 'Laser 1');
  final specSheet = FormSpec([FieldSpec('thickness_mm', 'Thickness', mandatory: true), FieldSpec('quantity', 'Quantity', mandatory: true)]);
  final sheetCtl = SubmitController(spec: specSheet, drafts: drafts, draftKey: 'sheet');
  final specs = await admin.sheetSpecs();
  final ss304 = asMapList(asMapList(specs['families']).firstWhere((f) => f['family'] == 'SS')['grades']).firstWhere((g) => g['grade'] == '304');
  final o4 = await sheetCtl.submit({'thickness_mm': '50', 'quantity': '3'},
      () => admin.addSheetStock({'material_id': ss304['material_id'], 'thickness_mm': '50', 'quantity': '3', 'sheet_size_id': asMapList(specs['sheet_sizes']).first['id']}));
  check('server refusal (thickness out of range) is shown and entries kept', o4.status == SubmitStatus.rejected && o4.message.contains('between 0.10 and 20.00') && (await sheetCtl.restoreDraft())!['thickness_mm'] == '50', o4.message);
  try {
    await admin.post('/sheet-inventory/stock', {'material_id': ss304['material_id'], 'thickness_mm': 'abc', 'quantity': '3'});
  } on ApiException catch (e) {
    final fe = serverFieldErrors(e.details, e.message, ['thickness_mm', 'quantity']);
    check('field-level server error mapped to the right field', fe['thickness_mm'] != null && e.status == 422, '${e.details}');
  }

  stdout.writeln('--- sheet inventory');
  check('specs: SS has grades 304 and 316', asMapList(asMapList(specs['families']).firstWhere((f) => f['family'] == 'SS')['grades']).map((g) => g['grade']).toSet().containsAll({'304', '316'}));
  final sizes = asMapList(specs['sheet_sizes']);
  final s48 = sizes.firstWhere((s) => s['name'] == '4 x 8 ft');
  check('4 x 8 ft stored in millimetres', asDouble(s48['length_mm']) == 2438.4 && asDouble(s48['width_mm']) == 1219.2);
  final added = await admin.addSheetStock({'material_id': ss304['material_id'], 'thickness_mm': '2', 'quantity': '18', 'sheet_size_id': s48['id'], 'location': 'Main Store', 'supplier': 'Jindal', 'purchase_reference': 'PO-1', 'kind': 'purchase'});
  final item = added['item'] as Map<String, dynamic>;
  check('stock added with weight and area calculated by the server', asDouble(item['quantity']) == 18 && asDouble(item['total_weight_kg']) > 800 && asDouble(item['sheet_area_m2']) > 2.9, '$item');
  final groups = await admin.sheetGroups(material: 'SS');
  check('grouped by material, filterable', groups.isNotEmpty && groups.first['family'] == 'SS' && asMapList(groups.first['items']).any((i) => i['item_id'] == item['item_id']));
  check('availability filter works', (await admin.sheetGroups(availability: 'out_of_stock')).every((g) => asMapList(g['items']).every((i) => asDouble(i['available_quantity']) <= 0)));
  final depts = asMapList(await admin.get('/departments'));
  final iss = await admin.issueSheets({'item_id': item['item_id'], 'quantity': '5', 'department_id': depts.first['id'], 'purpose': 'Laser cutting job'});
  check('issue to department reduces stock on the server', asDouble(iss['qty_after']) == 13, '$iss');
  try {
    await emp.addSheetStock({'material_id': ss304['material_id'], 'thickness_mm': '2', 'quantity': '1', 'sheet_size_id': s48['id']});
    check('employee cannot add stock', false);
  } on ApiException catch (e) {
    check('employee cannot add stock (403)', e.isForbidden);
  }

  stdout.writeln('--- Excel: preview -> decisions -> approve (customer annexure layout, as CSV)');
  final order = 'T${DateTime.now().millisecondsSinceEpoch % 100000}';
  String csv(int qty195) => 'Project : $order,,,Annexure : F-1\nSL No,Description,MOC,Drawing No,Qty,UOM,Remark\n'
      '1,Groundfos Cover,SS304,300.013.01.195,$qty195,No\'s,No.04 Finish\n'
      '2,Groundfos Cover B,SS304,300.013.01.196,2,No\'s,No.04 Finish\n';
  final company = asMapList(await admin.get('/companies')).first['id'] as int;
  final insp = await admin.excelInspect('annex.csv', utf8.encode(csv(1)));
  check('header row found below title lines, order number read from sheet', insp['header_row'] == 2 && insp['suggested_order_number'] == order && (insp['unmapped_required'] as List).isEmpty, '$insp');
  check('identity falls back to drawing number', insp['identity'] == 'drawing_number');
  final p1 = await admin.excelPreview('annex.csv', utf8.encode(csv(1)), companyId: company);
  check('preview of a new order changes nothing yet', (p1['summary'] as Map)['new'] == 2 && p1['status'] == 'previewed');
  final a1 = await admin.excelApprove(asInt(p1['id']), []);
  check('approved: order created, revision 1', a1['status'] == 'applied' && a1['revision_no'] == 1);
  final p2 = await admin.excelPreview('annex2.csv', utf8.encode(csv(1).replaceAll('195,1', '195,1').replaceFirst('SS304,1,', 'SS304,1,')));
  check('identical re-upload: everything unchanged', (p2['summary'] as Map)['unchanged'] == 2 && (p2['summary'] as Map)['updated'] == 0, '${p2['summary']}');
  final p3 = await admin.excelPreview('annex3.csv', utf8.encode(csv(7)));
  final ch = asMapList(p3['changes']).map(ExcelChange.new).toList();
  final upd = ch.firstWhere((c) => c.category == 'updated');
  check('quantity change detected with old/new values', upd.diffs['quantity']['old'] == 1 && upd.diffs['quantity']['new'] == 7 && upd.options.contains('apply'));
  final set = ExcelDecisionSet(ch);
  check('no decision needed -> ready to approve', set.blockedReason(canApply: (p3['summary'] as Map)['can_apply'] == true) == null);
  final a3 = await admin.excelApprove(asInt(p3['id']), set.payload());
  check('approved: revision 2', a3['revision_no'] == 2);
  // a file that now LACKS a row -> missing -> decisions required for cancel
  final p4 = await admin.excelPreview('annex4.csv', utf8.encode('Project : $order\nSL,Description,MOC,Drawing No,Qty\n1,Groundfos Cover,SS304,300.013.01.195,7\n'));
  final ch4 = asMapList(p4['changes']).map(ExcelChange.new).toList();
  final miss = ch4.firstWhere((c) => c.category == 'missing');
  check('missing row offered keep/review/cancel/move, defaults to keep', miss.options.join(',') == 'keep,review,cancel,move' && miss.resolution == 'keep' && miss.warnings.first.startsWith('This component is missing'));
  final set4 = ExcelDecisionSet(ch4)..choose(miss.id, 'cancel');
  check('cancel without a reason blocks approval locally', set4.blockedReason(canApply: true) != null);
  set4.choose(miss.id, 'cancel', reason: 'customer dropped it');
  check('cancel with reason ready', set4.blockedReason(canApply: true) == null && set4.payload().first['resolution'] == 'cancel');
  var threw = false;
  try {
    set4.choose(miss.id, 'delete');
  } on ArgumentError {
    threw = true;
  }
  check('"delete" is not an allowed choice', threw);
  final a4 = await admin.excelApprove(asInt(p4['id']), set4.payload());
  check('missing component cancelled with reason, kept in history', a4['status'] == 'applied' && (a4['summary']['applied'] as Map)['cancelled'] == 1);
  check('revision history lists 3 applied revisions', (await admin.excelHistory(orderNumber: order)).where((s) => s['status'] == 'applied').length == 3);
  check('headline text', previewHeadline({'new': 2, 'updated': 1, 'unchanged': 0, 'errors': 1}).contains('2 new') && previewHeadline({}) == 'Nothing found in the file');

  stdout.writeln('--- tree, dashboard, QR, drawings, tasks');
  final orderId = asInt(asMapList(await admin.get('/orders')).firstWhere((o) => o['order_number'] == order)['id']);
  final tree = await admin.orderTree(orderId);
  final comps = asMapList(asMapList(tree['products']).first['components']);
  check('tree: collapsed by default, progress present', comps.length == 2 && comps.first['processes'] == null && tree['progress_pct'] != null);
  final cid = asInt(comps.first['id']);
  final exp = await admin.orderTree(orderId, expand: [cid]);
  check('tree: expanding a component returns its processes', asMapList(asMapList(exp['products']).first['components']).first['processes'] != null);
  check('tree: search narrows', asMapList((await admin.orderTree(orderId, q: '196'))['products']).first['components'].length == 1);
  final dash = await admin.orderDashboard(orderId);
  check('dashboard counts (cancelled excluded)', dash['total_components'] == 1 && dash['cancelled_components'] == 1, '$dash');
  final qr = await admin.componentQrPng(cid);
  check('QR is a PNG', isPng(qr));
  final scan = await admin.scanCode('TANTRA:C:$cid');
  check('scan returns order, drawing, quantity and processes', scan['order']['order_number'] == order && scan['drawing']['number'] == '300.013.01.195' && (scan['processes'] as List).isNotEmpty && scan['component']['required_qty'] == 7);
  const pdf = '%PDF-1.1\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n'
      '3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 100]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF';
  final up = await admin.upload('/attachments', fileField: 'file', filename: 'drg.pdf', bytes: utf8.encode(pdf), fields: {'owner_type': 'component', 'owner_id': '$cid'}) as Map<String, dynamic>;
  final info = await admin.drawingInfo(asInt(up['id']));
  check('drawing info: 1 page', info['pages'] == 1, '$info');
  check('drawing page, rotated and thumbnail are PNGs', isPng(await admin.drawingPage(asInt(up['id']), 1, rotate: 90)) && isPng(await admin.drawingPage(asInt(up['id']), 1, thumb: true)));

  final avail = await emp.availableTasks();
  check('employee sees available tasks they are eligible for', avail.isNotEmpty && avail.every((t) => t['ready'] != null && t['estimated_minutes'] != null), '${avail.length}');
  final ready = avail.firstWhere((t) => t['ready'] == true, orElse: () => <String, dynamic>{});
  if (ready.isNotEmpty) {
    final claimed = await emp.claimTask(asInt(ready['task_id']));
    check('claim assigns the task to me', claimed['assigned_user_id'] == empId);
    try {
      await admin.claimTask(asInt(ready['task_id']));
      check('second claim refused', false);
    } on ApiException catch (e) {
      check('second claim refused (409)', e.isConflict, e.message);
    }
  } else {
    check('a ready task exists to claim', false, 'none ready');
  }
  await emp.setAvailability(empId, 'on_break');
  check('availability saved', (await emp.getPreferences(empId))['availability'] == 'on_break');
  await emp.setAvailability(empId, 'available');
  final procs = asMapList(await admin.get('/processes'));
  final designing = procs.firstWhere((p) => p['name'] == 'Designing');
  final prefs = await admin.savePreferences(empId, {'primary_process_id': designing['id'], 'max_active_tasks': 4, 'auto_assign_enabled': true});
  check('preferences saved by admin', prefs['primary'] == 'Designing' && prefs['max_active_tasks'] == 4);

  stdout.writeln('--- owner: system health');
  final h = await owner.systemHealth();
  check('health: ok, migrations up to date, version', asStr(h['server']['version']).startsWith('2.') && h['migrations']['up_to_date'] == true && h['database']['connected'] == true, '$h');
  try {
    await admin.systemHealth();
    check('admin cannot open System Health', false);
  } on ApiException catch (e) {
    check('admin cannot open System Health (403)', e.isForbidden);
  }
  check('process templates available', (await admin.processTemplates()).any((t) => t['name'] == 'MS Fabricated Product'));

  stdout.writeln('\nV2.1 core checks: $passed passed, $failed failed');
  exit(failed == 0 ? 0 : 1);
}

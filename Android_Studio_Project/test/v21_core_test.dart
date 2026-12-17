import 'package:factory_tantra/core/forms/form_rules.dart';
import 'package:factory_tantra/core/forms/submit_controller.dart';
import 'package:factory_tantra/core/network/api_exception.dart';
import 'package:factory_tantra/core/v21/excel_decisions.dart';
import 'package:flutter_test/flutter_test.dart';

// The same logic is also exercised against a live server by tool/verify_v21.dart (47 checks).
void main() {
  final spec = FormSpec([
    FieldSpec('quantity', 'Quantity', mandatory: true, validators: [Rules.wholeNumber(min: 1)]),
    FieldSpec('rejected', 'Rejected', validators: [Rules.wholeNumber(min: 0)]),
    FieldSpec('machine', 'Machine', mandatory: true),
  ]);

  test('missing mandatory field is flagged, optional blank is fine', () {
    final e = spec.validate({'quantity': '25', 'rejected': '', 'machine': ''});
    expect(e.errors.keys, ['machine']);
    expect(e['machine'], 'Machine is required');
    expect(spec.field('machine')!.displayLabel, 'Machine *');
  });

  test('all problems are reported together', () {
    expect(spec.validate({'quantity': '0', 'rejected': 'x', 'machine': 'M'}).errors.length, 2);
  });

  test('failed submit keeps every entry; correcting one field then succeeds', () async {
    final drafts = MemoryDraftStore();
    final ctl = SubmitController(spec: spec, drafts: drafts, draftKey: 'k');
    var sent = 0;
    final v = {'quantity': '25', 'rejected': '2', 'machine': ''};
    final o1 = await ctl.submit(v, () async => sent++);
    expect(o1.status, SubmitStatus.invalid);
    expect(sent, 0);
    expect((await ctl.restoreDraft())!['rejected'], '2');
    v['machine'] = 'Laser 1';
    final o2 = await ctl.submit(v, () async => sent++);
    expect(o2.ok, isTrue);
    expect(sent, 1);
    expect(await ctl.restoreDraft(), isNull);
  });

  test('double tap sends once', () async {
    final ctl = SubmitController(spec: spec, drafts: MemoryDraftStore(), draftKey: 'k');
    var sent = 0;
    final v = {'quantity': '1', 'rejected': '', 'machine': 'M'};
    final outs = await Future.wait([for (var i = 0; i < 3; i++) ctl.submit(v, () async { sent++; await Future<void>.delayed(const Duration(milliseconds: 50)); })]);
    expect(sent, 1);
    expect(outs.where((o) => o.status == SubmitStatus.duplicate).length, 2);
  });

  test('server field errors map onto fields', () {
    final fe = serverFieldErrors({'detail': [{'loc': ['body', 'quantity'], 'msg': 'bad'}]}, 'x', ['quantity']);
    expect(fe['quantity'], 'bad');
    expect(serverFieldErrors('plain', 'Not allowed', ['quantity'])[''], 'Not allowed');
  });

  test('server refusal keeps the draft', () async {
    final drafts = MemoryDraftStore();
    final ctl = SubmitController(spec: spec, drafts: drafts, draftKey: 'k');
    final o = await ctl.submit({'quantity': '5', 'rejected': '', 'machine': 'M'}, () async => throw ApiException(409, 'Too many', null));
    expect(o.status, SubmitStatus.rejected);
    expect((await ctl.restoreDraft())!['quantity'], '5');
  });

  test('Excel decisions: missing rows need valid choices and reasons', () {
    final change = ExcelChange({
      'id': 7, 'row': null, 'category': 'missing', 'name': 'Bracket', 'part_number': 'P5',
      'options': ['keep', 'review', 'cancel', 'move'], 'needs_decision': false, 'resolution': 'keep',
    });
    final set = ExcelDecisionSet([change]);
    expect(set.blockedReason(canApply: true), isNull);
    expect(() => set.choose(7, 'delete'), throwsArgumentError);
    set.choose(7, 'cancel');
    expect(set.blockedReason(canApply: true), isNotNull);
    set.choose(7, 'cancel', reason: 'dropped by customer');
    expect(set.blockedReason(canApply: true), isNull);
    expect(set.payload().single, {'change_id': 7, 'resolution': 'cancel', 'reason': 'dropped by customer'});
    expect(set.blockedReason(canApply: false), isNotNull);
  });

  test('Excel decisions: pending rows block approval', () {
    final c = ExcelChange({
      'id': 1, 'category': 'updated', 'name': 'Body', 'options': ['set_to_completed', 'skip'], 'needs_decision': true, 'resolution': 'pending',
    });
    final set = ExcelDecisionSet([c]);
    expect(set.pending.length, 1);
    set.choose(1, 'skip');
    expect(set.pending, isEmpty);
  });
}

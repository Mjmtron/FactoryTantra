import 'package:factory_tantra/core/models/models.dart';
import 'package:factory_tantra/core/v21/excel_decisions.dart';
import 'package:flutter_test/flutter_test.dart';

// v3.1: bending in the Excel preview (decision logic) and on the component model.
Map<String, dynamic> row(int id, String status, {String raw = '', List<String> options = const ['apply', 'skip'], String resolution = 'apply'}) => {
  'id': id, 'row': id + 1, 'category': 'new', 'name': 'Part $id', 'part_number': 'P$id', 'warnings': [], 'errors': [],
  'options': options, 'needs_decision': status == 'ambiguous', 'resolution': status == 'ambiguous' ? 'pending' : resolution, 'diffs': {},
  'bending': {'excel_value': raw, 'status': status, 'workflow': 'x', 'corrected': false, 'change': null},
};

void main() {
  test('clear rows need no bending decision and send no payload', () {
    final s = ExcelDecisionSet([ExcelChange(row(1, 'required', raw: 'Yes')), ExcelChange(row(2, 'not_required', raw: '0'))]);
    expect(s.blockedReason(canApply: true), isNull);
    expect(s.payload(), isEmpty);
    expect(s.effectiveBending(s.changes[0]), 'required');
  });

  test('an unclear value blocks Approve until bending is chosen, and the choice is sent', () {
    final s = ExcelDecisionSet([ExcelChange(row(1, 'ambiguous', raw: 'maybe'))]);
    expect(s.pending.length, 1);
    expect(s.blockedReason(canApply: true), isNotNull);
    s.chooseBending(1, 'required');
    expect(s.blockedReason(canApply: true), isNull);
    expect(s.effectiveBending(s.changes[0]), 'required');
    expect(s.payload(), [
      {'change_id': 1, 'resolution': 'apply', 'bending': 'required'},
    ]);
  });

  test('skipping an unclear row needs no bending choice', () {
    final s = ExcelDecisionSet([ExcelChange(row(1, 'ambiguous', raw: '?'))]);
    s.choose(1, 'skip');
    expect(s.blockedReason(canApply: true), isNull);
  });

  test('a clear row can still be corrected by the user', () {
    final s = ExcelDecisionSet([ExcelChange(row(1, 'not_required', raw: 'No'))]);
    s.chooseBending(1, 'required');
    expect(s.payload().single['bending'], 'required');
    expect(() => s.chooseBending(1, 'maybe'), throwsArgumentError);
  });

  test('ComponentItem reads the per-part bending fields', () {
    final c = ComponentItem.fromJson({
      'id': 5, 'name': 'Bracket', 'drawing_number': 'D1', 'required_qty': 10, 'completed_qty': 0, 'progress_pct': 0,
      'bending_required': true, 'part_number': 'P001', 'workflow': ['Nesting', 'Bending'], 'status_label': 'Not started',
    });
    expect(c.bendingRequired, isTrue);
    expect(c.workflow, ['Nesting', 'Bending']);
    final plain = ComponentItem.fromJson({'id': 6, 'name': 'x', 'drawing_number': '', 'required_qty': 1, 'completed_qty': 0, 'progress_pct': 0});
    expect(plain.bendingRequired, isFalse);   // older servers: no field -> not required
  });
}

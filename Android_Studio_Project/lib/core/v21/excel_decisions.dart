import '../util/json_util.dart';

/// One row of an Excel preview as returned by POST /excel/preview.
class ExcelChange {
  ExcelChange(Map<String, dynamic> j)
    : id = asInt(j['id']),
      row = j['row'] == null ? null : asInt(j['row']),
      category = asStr(j['category']),
      name = asStr(j['name']),
      componentId = j['component_id'] == null ? null : asInt(j['component_id']),
      partNumber = asStr(j['part_number']),
      warnings = (j['warnings'] is List ? (j['warnings'] as List).map((e) => e.toString()).toList() : <String>[]),
      errors = (j['errors'] is List ? (j['errors'] as List).map((e) => e.toString()).toList() : <String>[]),
      options = (j['options'] is List ? (j['options'] as List).map((e) => e.toString()).toList() : <String>[]),
      needsDecision = asBool(j['needs_decision']),
      resolution = asStr(j['resolution'], 'none'),
      diffs = j['diffs'] is Map ? Map<String, dynamic>.from(j['diffs'] as Map) : <String, dynamic>{},
      bending = j['bending'] is Map ? Map<String, dynamic>.from(j['bending'] as Map) : null;
  final int id;
  final int? row;
  final String category; // new / updated / unchanged / missing / duplicate / ambiguous / error
  final String name;
  final int? componentId;
  final String partNumber;
  final List<String> warnings;
  final List<String> errors;
  final List<String> options;
  final bool needsDecision;
  final String resolution;
  final Map<String, dynamic> diffs;

  /// v3.1: {excel_value, status: required|not_required|ambiguous, workflow, corrected, change} or null (no bending info).
  final Map<String, dynamic>? bending;
  String get bendingStatus => asStr(bending?['status']);
}

/// The admin's choices, kept on the phone until "Approve". Pure logic: which rows still need a decision and the exact
/// payload for POST /excel/sessions/{id}/approve.
class ExcelDecisionSet {
  ExcelDecisionSet(this.changes);
  final List<ExcelChange> changes;
  final Map<int, String> _choice = {};
  final Map<int, String> _reason = {};
  final Map<int, int> _target = {};
  final Map<int, String> _bending = {}; // changeId -> 'required' | 'not_required'

  /// The user's correction of the bending status of one row. An undecided row is applied with it.
  void chooseBending(int changeId, String value) {
    if (value != 'required' && value != 'not_required') throw ArgumentError('bending must be required or not_required');
    final c = changes.firstWhere((x) => x.id == changeId, orElse: () => throw ArgumentError('unknown change $changeId'));
    _bending[changeId] = value;
    if (effective(c) == 'pending' && c.options.contains('apply')) _choice[changeId] = 'apply';
  }

  /// Bending status the row will have when applied (the user's correction wins over the Excel reading).
  String effectiveBending(ExcelChange c) => _bending[c.id] ?? c.bendingStatus;

  void choose(int changeId, String resolution, {String reason = '', int? targetSuborderId}) {
    final c = changes.firstWhere((x) => x.id == changeId, orElse: () => throw ArgumentError('unknown change $changeId'));
    if (!c.options.contains(resolution)) {
      throw ArgumentError('"$resolution" is not allowed for row ${c.row ?? c.name} (${c.options.join(', ')})');
    }
    _choice[changeId] = resolution;
    _reason[changeId] = reason;
    if (targetSuborderId != null) _target[changeId] = targetSuborderId;
  }

  String effective(ExcelChange c) => _choice[c.id] ?? c.resolution;

  /// Rows that cannot be approved yet.
  List<ExcelChange> get pending => [for (final c in changes) if (c.needsDecision && effective(c) == 'pending') c];

  /// Why "Approve" is disabled (null = ready).
  String? blockedReason({required bool canApply}) {
    if (!canApply) return 'The file has errors or duplicate rows - fix the Excel file and upload it again.';
    final p = pending;
    if (p.isNotEmpty) return '${p.length} row(s) need your decision first.';
    for (final c in changes) {
      final r = effective(c);
      if (c.bendingStatus == 'ambiguous' && !_bending.containsKey(c.id) && r != 'skip' && r != 'none' && r != 'keep') {
        return 'Choose Required or Not required for the bending of "${c.name}".';
      }
    }
    for (final c in changes) {
      final r = effective(c);
      if (r == 'cancel' && (_reason[c.id] ?? '').trim().length < 3) return 'Give a reason to cancel "${c.name}".';
      if (r == 'move' && !_target.containsKey(c.id)) return 'Choose the sub-order to move "${c.name}" to.';
    }
    return null;
  }

  /// Only rows the admin actually decided are sent; everything else keeps the server's safe default.
  List<Map<String, dynamic>> payload() => [
    for (final id in {..._choice.keys, ..._bending.keys})
      {
        'change_id': id,
        if (_choice.containsKey(id)) 'resolution': _choice[id],
        if ((_reason[id] ?? '').isNotEmpty) 'reason': _reason[id],
        if (_target.containsKey(id)) 'target_suborder_id': _target[id],
        if (_bending.containsKey(id)) 'bending': _bending[id],
      },
  ];
}

/// Summary line shown above the change list.
String previewHeadline(Map<String, dynamic> s) {
  final parts = <String>[];
  void add(String key, String label) {
    final n = asInt(s[key]);
    if (n > 0) parts.add('$n $label');
  }
  add('new', 'new');
  add('updated', 'updated');
  add('unchanged', 'unchanged');
  add('missing', 'missing');
  add('ambiguous', 'need matching');
  add('duplicates', 'duplicate');
  add('errors', 'with errors');
  add('bending_changes', 'bending change(s)');
  return parts.isEmpty ? 'Nothing found in the file' : parts.join('  |  ');
}

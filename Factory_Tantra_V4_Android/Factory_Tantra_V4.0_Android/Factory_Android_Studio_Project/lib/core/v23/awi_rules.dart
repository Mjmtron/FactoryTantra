/// Pure Dart (no Flutter): validation and labels shared by the V2.3 screens, unit-tested in test/v23_core_test.dart.
/// The server re-checks everything; these only give the person an instant, friendly message.

const List<String> xpWeightKeys = ['quality', 'complexity', 'productivity', 'consistency', 'team'];

/// Error classes that are NOT the employee's fault: they never reduce XP (the server enforces the same list).
const Set<String> externalCauses = {'machine_failure', 'material_defect', 'drawing_error'};

bool isExternalCause(String code) => externalCauses.contains(code);

/// null = OK, otherwise a message. [weights] are whole-number percentages.
String? validateWeights(Map<String, num> weights) {
  for (final k in xpWeightKeys) {
    final v = weights[k];
    if (v == null) return 'Missing weight: $k';
    if (v < 0) return 'Weights cannot be negative';
  }
  final sum = xpWeightKeys.fold<num>(0, (a, k) => a + weights[k]!);
  if ((sum - 100).abs() > 0.01) return 'Weights must add up to 100 (now ${sum.toStringAsFixed(sum % 1 == 0 ? 0 : 1)})';
  return null;
}

/// Correction request check. Returns null when the request can be sent.
String? validateCorrection({
  required int originalCompleted,
  required int originalRejected,
  required String completedText,
  required String rejectedText,
  required String reason,
  required String? errorClass,
}) {
  final c = int.tryParse(completedText.trim());
  final r = int.tryParse(rejectedText.trim());
  if (c == null || r == null) return 'Enter whole numbers for both quantities';
  if (c < 0 || r < 0) return 'Quantities cannot be negative';
  if (c == originalCompleted && r == originalRejected) return 'These are the same numbers as the original entry';
  if (errorClass == null || errorClass.isEmpty) return 'Choose what went wrong';
  if (reason.trim().length < 5) return 'Write a short reason (at least 5 characters)';
  return null;
}

String xpKindLabel(String kind) {
  switch (kind) {
    case 'award':
      return 'Earned from work';
    case 'release':
      return 'Verified';
    case 'reversal':
      return 'Correction';
    case 'adjustment':
      return 'Adjustment';
    case 'bonus':
      return 'Bonus';
    default:
      return kind;
  }
}

String xpBucketLabel(String bucket) {
  switch (bucket) {
    case 'earned':
      return 'Earned XP';
    case 'pending':
      return 'Pending XP';
    case 'bonus':
      return 'Bonus XP';
    default:
      return bucket;
  }
}

/// Same bands as the server (skills.py LEVELS).
String skillLevel(num rating) {
  if (rating < 20) return 'Beginner';
  if (rating < 40) return 'Developing';
  if (rating < 60) return 'Intermediate';
  if (rating < 80) return 'Advanced';
  return 'Expert';
}

String signed(int v) => v > 0 ? '+$v' : '$v';

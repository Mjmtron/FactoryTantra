import 'package:factory_tantra/core/v23/awi_rules.dart';
import 'package:flutter_test/flutter_test.dart';

// NOTE: written in an environment without the Flutter SDK - these have NOT been executed there.
// Run `flutter test` on your machine before relying on them.
void main() {
  group('validateWeights', () {
    test('accepts the default 40/25/15/10/10', () {
      expect(validateWeights({'quality': 40, 'complexity': 25, 'productivity': 15, 'consistency': 10, 'team': 10}), isNull);
    });
    test('rejects a total other than 100', () {
      final m = validateWeights({'quality': 50, 'complexity': 25, 'productivity': 15, 'consistency': 10, 'team': 10});
      expect(m, contains('add up to 100'));
    });
    test('rejects negative and missing weights', () {
      expect(validateWeights({'quality': -5, 'complexity': 45, 'productivity': 30, 'consistency': 20, 'team': 10}), isNotNull);
      expect(validateWeights({'quality': 100}), contains('Missing'));
    });
  });

  group('validateCorrection', () {
    String? v({String c = '3', String r = '0', String reason = 'Typed wrong number', String? cls = 'incorrect_quantity'}) =>
        validateCorrection(originalCompleted: 8, originalRejected: 0, completedText: c, rejectedText: r, reason: reason, errorClass: cls);

    test('valid request passes', () => expect(v(), isNull));
    test('non-numbers and negatives are refused', () {
      expect(v(c: 'x'), isNotNull);
      expect(v(c: '-1'), contains('negative'));
    });
    test('unchanged numbers are refused', () => expect(v(c: '8'), contains('same numbers')));
    test('needs a class and a real reason', () {
      expect(v(cls: null), contains('what went wrong'));
      expect(v(reason: 'no'), contains('reason'));
    });
  });

  test('external causes never count against the employee', () {
    expect(isExternalCause('machine_failure'), isTrue);
    expect(isExternalCause('material_defect'), isTrue);
    expect(isExternalCause('drawing_error'), isTrue);
    expect(isExternalCause('incorrect_quantity'), isFalse);
  });

  test('skill levels match the server bands', () {
    expect([0, 19, 20, 39, 40, 59, 60, 79, 80, 100].map(skillLevel).toList(),
        ['Beginner', 'Beginner', 'Developing', 'Developing', 'Intermediate', 'Intermediate', 'Advanced', 'Advanced', 'Expert', 'Expert']);
  });

  test('labels and signed numbers', () {
    expect(xpKindLabel('reversal'), 'Correction');
    expect(xpBucketLabel('pending'), 'Pending XP');
    expect(signed(5), '+5');
    expect(signed(-3), '-3');
    expect(signed(0), '0');
  });
}

import 'package:factory_tantra/core/util/progress_math.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('spec example: required 100, done 40, +20 => 60 done, 40 left, 60%', () {
    final p = ProgressMath.preview(required: 100, completed: 40, delta: 20);
    expect(p.completed, 60);
    expect(p.pending, 40);
    expect(p.percent, 60.0);
    expect(p.overproduction, isFalse);
  });

  test('subtract-mode rejects lower the target', () {
    final p = ProgressMath.preview(required: 10, completed: 6, delta: 0, newWrittenOff: 2);
    expect(p.target, 8);
    expect(p.pending, 2);
  });

  test('overproduction is flagged', () {
    expect(ProgressMath.preview(required: 10, completed: 8, delta: 5).overproduction, isTrue);
  });

  test('validation', () {
    expect(ProgressMath.validate(pending: 5, delta: 0, rejected: 0), isNotNull);
    expect(ProgressMath.validate(pending: 5, delta: 6, rejected: 0), contains('5'));
    expect(ProgressMath.validate(pending: 5, delta: 5, rejected: 0), isNull);
    expect(ProgressMath.validate(pending: 5, delta: 0, rejected: 2), isNull);
  });
}

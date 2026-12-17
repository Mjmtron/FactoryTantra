/// Production maths in ONE place. The server is authoritative and re-validates everything; this mirrors it so
/// the UI can preview results instantly (e.g. while typing in the bulk-update grid) and validate before sending.
class ProgressPreview {
  const ProgressPreview({
    required this.completed,
    required this.pending,
    required this.percent,
    required this.target,
    required this.overproduction,
  });
  final int completed;
  final int pending;
  final double percent; // 0..100
  final int target;
  final bool overproduction;
}

class ProgressMath {
  /// [required] step quantity, [writtenOff] pieces removed from target (rejected in "subtract" mode),
  /// [completed] already done, [delta] newly done now.
  static ProgressPreview preview({
    required int required,
    required int completed,
    required int delta,
    int writtenOff = 0,
    int newWrittenOff = 0,
  }) {
    final target = (required - writtenOff - newWrittenOff).clamp(0, required);
    final done = completed + delta;
    final pending = (target - done).clamp(0, target);
    final pct = target == 0 ? 100.0 : (done.clamp(0, target) / target * 100);
    return ProgressPreview(
      completed: done,
      pending: pending,
      percent: double.parse(pct.toStringAsFixed(1)),
      target: target,
      overproduction: done > target,
    );
  }

  /// Returns an error message for the UI, or null if the entry looks valid.
  static String? validate({required int pending, required int delta, required int rejected}) {
    if (delta < 0) return 'Completed cannot be negative';
    if (rejected < 0) return 'Rejected cannot be negative';
    if (delta == 0 && rejected == 0) return 'Enter a quantity';
    if (delta > pending) return 'More than the $pending still pending';
    return null;
  }
}

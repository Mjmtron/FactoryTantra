/// Small display helpers for the Developer Console (pure, unit-tested).

String fmtBytes(num? b) {
  if (b == null) return '-';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  var x = b.toDouble();
  var i = 0;
  while (x >= 1024 && i < units.length - 1) {
    x /= 1024;
    i++;
  }
  return '${x.toStringAsFixed(i == 0 ? 0 : 1)} ${units[i]}';
}

String fmtDuration(num? seconds) {
  if (seconds == null) return '-';
  final s = seconds.toInt();
  final d = s ~/ 86400;
  final h = (s % 86400) ~/ 3600;
  final m = (s % 3600) ~/ 60;
  if (d > 0) return '${d}d ${h}h';
  if (h > 0) return '${h}h ${m}m';
  return '${m}m';
}

/// 0..100 -> 0.0..1.0 for progress bars (clamped).
double fraction(num? percent) => ((percent ?? 0).toDouble() / 100).clamp(0.0, 1.0).toDouble();

/// Severity ordering used by the diagnostics list: critical first.
int severityRank(String severity) {
  switch (severity) {
    case 'critical':
      return 0;
    case 'warning':
      return 1;
    case 'info':
      return 2;
    default:
      return 3;
  }
}

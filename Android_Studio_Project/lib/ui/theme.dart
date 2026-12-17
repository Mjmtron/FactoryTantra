import 'package:flutter/material.dart';

/// Dark industrial look with game-dashboard accents (amber = XP/energy, teal = progress).
class Palette {
  static const bg = Color(0xFF0F1318);
  static const surface = Color(0xFF181E26);
  static const surfaceHigh = Color(0xFF212934);
  static const amber = Color(0xFFFFB300);
  static const teal = Color(0xFF26C6DA);
  static const green = Color(0xFF66BB6A);
  static const red = Color(0xFFEF5350);
  static const orange = Color(0xFFFF8A3D);
  static const muted = Color(0xFF8A97A6);
}

ThemeData buildTheme() {
  final scheme = ColorScheme.fromSeed(
    seedColor: Palette.amber,
    brightness: Brightness.dark,
    surface: Palette.surface,
  ).copyWith(primary: Palette.amber, secondary: Palette.teal, error: Palette.red);
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: Palette.bg,
    appBarTheme: const AppBarTheme(backgroundColor: Palette.bg, elevation: 0, centerTitle: false),
    cardTheme: CardThemeData(
      color: Palette.surface,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: const BorderSide(color: Color(0xFF2A333F)),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: Palette.surface,
      indicatorColor: Palette.amber.withOpacity(0.18),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Palette.surfaceHigh,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide.none),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size(0, 48),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        textStyle: const TextStyle(fontWeight: FontWeight.w800, letterSpacing: 0.6),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size(0, 44),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        side: const BorderSide(color: Color(0xFF3A4554)),
      ),
    ),
    chipTheme: ChipThemeData(
      backgroundColor: Palette.surfaceHigh,
      side: BorderSide.none,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
    ),
  );
}

Color statusColor(String s) {
  switch (s) {
    case 'completed':
      return Palette.green;
    case 'in_progress':
    case 'partially_completed':
      return Palette.teal;
    case 'assigned':
      return Palette.amber;
    case 'on_hold':
      return Palette.muted;
    case 'blocked':
    case 'rework_required':
      return Palette.red;
    default:
      return Palette.muted;
  }
}

String statusLabel(String s) =>
    s.split('_').map((w) => w.isEmpty ? w : '${w[0].toUpperCase()}${w.substring(1)}').join(' ');

Color priorityColor(int p) => p <= 1 ? Palette.red : (p == 2 ? Palette.amber : (p == 3 ? Palette.teal : Palette.muted));
String priorityLabel(int p) => const ['', 'URGENT', 'HIGH', 'NORMAL', 'LOW'][p.clamp(1, 4)];

/// Priority order for task lists: 1 (urgent) first, then nearest deadline, then id. Stable and independent of creation date.
/// Works on any item exposing `priority`, `deadline` and `id` (TaskItem).
List<T> sortByPriority<T>(List<T> items) {
  final out = List<T>.from(items);
  out.sort((x, y) {
    final a = x as dynamic, b = y as dynamic;
    final p = (a.priority as int).compareTo(b.priority as int);
    if (p != 0) return p;
    final DateTime? da = a.deadline as DateTime?, db = b.deadline as DateTime?;
    if (da == null && db != null) return 1;
    if (da != null && db == null) return -1;
    if (da != null && db != null) {
      final c = da.compareTo(db);
      if (c != 0) return c;
    }
    return (a.id as int).compareTo(b.id as int);
  });
  return out;
}

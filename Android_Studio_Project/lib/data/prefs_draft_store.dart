import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import '../core/forms/submit_controller.dart';

/// Form drafts that survive the app being closed (stored on the phone, never sent anywhere).
class PrefsDraftStore implements DraftStore {
  static const _prefix = 'draft:';

  @override
  Future<void> save(String key, Map<String, String> values) async {
    final p = await SharedPreferences.getInstance();
    await p.setString('$_prefix$key', jsonEncode(values));
  }

  @override
  Future<Map<String, String>?> load(String key) async {
    final p = await SharedPreferences.getInstance();
    final s = p.getString('$_prefix$key');
    if (s == null) return null;
    try {
      return Map<String, String>.from(jsonDecode(s) as Map);
    } catch (_) {
      return null;
    }
  }

  @override
  Future<void> clear(String key) async {
    final p = await SharedPreferences.getInstance();
    await p.remove('$_prefix$key');
  }
}

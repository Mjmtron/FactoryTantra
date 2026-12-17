import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../core/network/token_store.dart';

/// Tokens live in the Android Keystore-backed secure storage, never in plain preferences.
class SecureTokenStore implements TokenStore {
  SecureTokenStore([FlutterSecureStorage? s]) : _s = s ?? const FlutterSecureStorage();
  final FlutterSecureStorage _s;

  @override
  Future<String?> readAccess() => _s.read(key: 'access');
  @override
  Future<String?> readRefresh() => _s.read(key: 'refresh');
  @override
  Future<void> save(String access, String refresh) async {
    await _s.write(key: 'access', value: access);
    await _s.write(key: 'refresh', value: refresh);
  }

  @override
  Future<void> clear() async {
    await _s.delete(key: 'access');
    await _s.delete(key: 'refresh');
  }
}

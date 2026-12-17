import 'package:shared_preferences/shared_preferences.dart';

/// Non-secret app settings. The server address is entered by the user (or scanned from the owner),
/// so nothing about the factory network is compiled into the app.
class SettingsStore {
  SettingsStore(this._p);
  final SharedPreferences _p;

  static Future<SettingsStore> open() async => SettingsStore(await SharedPreferences.getInstance());

  String? get serverUrl => _p.getString('server_url');
  Future<void> setServerUrl(String v) => _p.setString('server_url', v);

  String get deviceName => _p.getString('device_name') ?? 'Android phone';
  Future<void> setDeviceName(String v) => _p.setString('device_name', v);

  int get lastNotificationId => _p.getInt('last_notification_id') ?? 0;
  Future<void> setLastNotificationId(int v) => _p.setInt('last_notification_id', v);

  String? get lastUsername => _p.getString('last_username');
  Future<void> setLastUsername(String v) => _p.setString('last_username', v);
}

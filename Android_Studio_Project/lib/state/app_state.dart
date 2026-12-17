import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';

import '../core/forms/submit_controller.dart';
import '../core/models/models.dart';
import '../core/network/api_client.dart';
import '../core/network/api_exception.dart';
import '../core/network/http_transport.dart';
import '../core/network/token_store.dart';
import '../core/sync/local_store.dart';
import '../core/sync/optimistic.dart';
import '../core/sync/sync_engine.dart';
import '../core/util/connection_state.dart';
import '../core/util/json_util.dart';
import '../data/device_network.dart';
import '../data/package_http_transport.dart';
import '../data/prefs_draft_store.dart';
import '../data/realtime_service.dart';
import '../data/settings_store.dart';

/// Central app state: session, connectivity, offline queue status, realtime ticks.
/// Screens call context.watch<AppState>().tick so they reload when the server pushes a change.
class AppState extends ChangeNotifier {
  AppState({required this.settings, required this.store, required this.tokens});

  final SettingsStore settings;
  final LocalStore store;
  final TokenStore tokens;

  late ApiClient api;
  late SyncEngine sync;
  final DraftStore drafts = PrefsDraftStore(); // unsent form entries survive errors, lost signal and app restarts
  RealtimeService? _realtime;
  StreamSubscription? _rtSub;
  StreamSubscription? _syncSub;
  Timer? _heartbeat;

  bool ready = false;
  AppUser? user;
  String? serverUrl;
  bool online = true; // the FACTORY SERVER answered its last probe (not "the phone has internet")
  bool deviceNet = true; // the phone has some network (Wi-Fi / mobile / VPN)
  int serverFailures = 0; // consecutive failed probes of the factory server
  DateTime? lastServerOk; // last time the factory server answered
  final DeviceNetwork _net = DeviceNetwork();
  int pending = 0;
  int conflicts = 0;
  int unread = 0;
  int tick = 0; // bumps whenever data on the server changed (or we reconnected)
  String? lastFlushMessage;

  bool can(String permission) => user?.can(permission) ?? false;

  ConnState get connState => resolveConnState(deviceHasNetwork: deviceNet, lastServerOk: online, failures: serverFailures);

  void _serverOk() {
    online = true;
    serverFailures = 0;
    lastServerOk = DateTime.now();
  }

  /// "Sync now": re-check the phone network and the factory server, then push the offline queue.
  /// Returns a short message for a toast.
  Future<String> syncNow() async {
    deviceNet = await _net.hasNetwork();
    final ok = deviceNet && await api.checkHealth();
    if (ok) {
      _serverOk();
      final r = await flushNow();
      await refreshUnread();
      tick++;
      notifyListeners();
      if (r.rejected > 0) return '${r.rejected} update(s) were rejected - open Sync status';
      return pending > 0 ? '$pending update(s) still waiting' : 'Everything is synced';
    }
    serverFailures++;
    online = false;
    notifyListeners();
    return connStateExplain(connState);
  }

  Future<void> init() async {
    serverUrl = settings.serverUrl;
    api = ApiClient(
      baseUrl: serverUrl ?? '',
      transport: PackageHttpTransport(),
      tokens: tokens,
      onSessionExpired: _sessionExpired,
    );
    sync = SyncEngine(api: api, store: store);
    _syncSub = sync.changes.listen((_) => _refreshQueueCounts());
    if (serverUrl != null && await tokens.readAccess() != null) {
      try {
        await _loadMe();
        _serverOk();
        _startSession();
      } on NetworkException {
        // Offline cold start: open with the last known profile so workers can keep recording production.
        final cached = await store.getCache('me');
        if (cached != null) {
          user = AppUser.fromJson(Map<String, dynamic>.from(jsonDecode(cached) as Map));
          online = false;
          _startSession();
        }
      } on ApiException {
        await tokens.clear();
      }
    }
    await _refreshQueueCounts();
    ready = true;
    notifyListeners();
  }

  static String normalizeUrl(String raw) {
    var u = raw.trim();
    if (u.isEmpty) return u;
    if (!u.startsWith('http://') && !u.startsWith('https://')) u = 'http://$u';
    while (u.endsWith('/')) {
      u = u.substring(0, u.length - 1);
    }
    return u;
  }

  Future<bool> setServerUrl(String raw) async {
    final url = normalizeUrl(raw);
    final probe = ApiClient(baseUrl: url, transport: PackageHttpTransport(), tokens: MemoryTokenStore());
    if (!await probe.checkHealth()) return false;
    await settings.setServerUrl(url);
    serverUrl = url;
    api.baseUrl = url;
    notifyListeners();
    return true;
  }

  Future<void> login(String username, String password) async {
    await api.login(username.trim(), password, device: settings.deviceName);
    await settings.setLastUsername(username.trim());
    await _loadMe();
    _serverOk();
    _startSession();
    notifyListeners();
  }

  Future<void> _loadMe() async {
    final j = await api.get('/auth/me') as Map<String, dynamic>;
    user = AppUser.fromJson(j);
    await store.putCache('me', jsonEncode(j));
  }

  /// V4.0 emergency check: GET /status needs no sign-in. Returns {backend, database, version}, or null when the server cannot be reached
  /// (check Tailscale, that the factory computer is on, and the server address).
  Future<Map<String, dynamic>?> publicStatus() async {
    try {
      final j = await api.request('GET', '/status', auth: false);
      return j is Map ? Map<String, dynamic>.from(j) : null;
    } catch (_) {
      return null;
    }
  }

  Future<void> reloadProfile() async {
    try {
      await _loadMe();
      notifyListeners();
    } on NetworkException {
      markOffline();
    }
  }

  void _startSession() {
    _realtime?.stop();
    _rtSub?.cancel();
    _realtime = RealtimeService(baseUrl: () => api.baseUrl, tokenProvider: tokens.readAccess)..start();
    _rtSub = _realtime!.events.listen(_onEvent);
    _heartbeat?.cancel();
    _heartbeat = Timer.periodic(const Duration(seconds: 12), (_) => _beat());
    refreshUnread();
  }

  Future<void> _onEvent(Map<String, dynamic> e) async {
    switch (e['event']) {
      case 'connected':
        _serverOk();
        await flushNow();
        await refreshUnread();
        tick++;
        break;
      case 'notification':
        unread++;
        tick++;
        break;
      case 'session.revoked':
        await _sessionExpired();
        return;
      default:
        tick++;
    }
    notifyListeners();
  }

  Future<void> _beat() async {
    if (user == null) return;
    deviceNet = await _net.hasNetwork();
    final ok = deviceNet && await api.checkHealth();
    final changed = ok != online;
    if (ok) {
      _serverOk();
    } else {
      online = false;
      serverFailures++;
    }
    if (ok && (pending > 0 || changed)) {
      await flushNow();
      if (changed) {
        await refreshUnread();
        tick++;
      }
    }
    if (changed || !ok) notifyListeners();
  }

  void markOffline() {
    serverFailures++;
    if (online) {
      online = false;
    }
    notifyListeners();
  }

  Future<FlushResult> flushNow() async {
    final r = await sync.flush();
    if (r.offline) online = false;
    if (r.applied + r.duplicates > 0) {
      lastFlushMessage = 'Synced ${r.applied + r.duplicates} offline update(s)';
      tick++;
    }
    if (r.rejected > 0) lastFlushMessage = '${r.rejected} offline update(s) were rejected - open Sync status';
    await _refreshQueueCounts();
    return r;
  }

  Future<void> _refreshQueueCounts() async {
    pending = await sync.pendingCount();
    conflicts = (await sync.conflicts()).length;
    notifyListeners();
  }

  Future<void> refreshUnread() async {
    try {
      final list = await api.get('/notifications', query: {'unread_only': true, 'limit': 200}) as List;
      unread = list.length;
      notifyListeners();
    } on NetworkException {
      // keep previous value
    } on ApiException {
      // ignore
    }
  }

  /// My assigned tasks. Online: fetched and cached. Offline: served from cache. Either way, queued local work is
  /// overlaid so the worker immediately sees what they entered.
  Future<List<TaskItem>> loadMyTasks() async {
    List<TaskItem> tasks;
    try {
      final raw = await api.get('/tasks/mine', query: {'include_done': false});
      tasks = mapList(raw, TaskItem.fromJson);
      await store.putCache('tasks', jsonEncode(tasks.map((t) => t.toJson()).toList()));
      if (!online) {
        _serverOk();
        notifyListeners();
      }
    } on NetworkException {
      markOffline();
      final cached = await store.getCache('tasks');
      if (cached == null) rethrow;
      tasks = mapList(jsonDecode(cached), TaskItem.fromJson);
    }
    return overlayPending(tasks, await store.pendingOps());
  }

  Future<void> logout() async {
    await api.logout();
    await _endSession();
    notifyListeners();
  }

  Future<void> _sessionExpired() async {
    if (user == null) return;
    await tokens.clear();
    await _endSession();
    notifyListeners();
  }

  Future<void> _endSession() async {
    _realtime?.stop();
    await _rtSub?.cancel();
    _heartbeat?.cancel();
    user = null;
    unread = 0;
  }

  @override
  void dispose() {
    _realtime?.stop();
    _rtSub?.cancel();
    _syncSub?.cancel();
    _heartbeat?.cancel();
    sync.dispose();
    super.dispose();
  }
}

/// Human-readable text for any error a screen may catch.
String errText(Object e) {
  if (e is ApiException) return e.message;
  if (e is NetworkException) return 'Cannot reach the factory server. Check Wi-Fi / VPN.';
  return e.toString();
}

/// Converts a JSON list into typed objects.
List<T> mapList<T>(dynamic json, T Function(Map<String, dynamic>) f) => asMapList(json).map(f).toList();

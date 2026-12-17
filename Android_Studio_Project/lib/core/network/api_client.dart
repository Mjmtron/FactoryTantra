import 'dart:async';
import 'dart:convert';

import '../app_info.dart';
import 'api_exception.dart';
import 'http_transport.dart';
import 'token_store.dart';

/// Single place that knows how to talk to the Factory Tantra server.
///  * attaches the bearer token
///  * on 401 refreshes the token ONCE (shared by parallel calls) and retries
///  * turns server errors into ApiException and connectivity errors into NetworkException
class ApiClient {
  ApiClient({required this.baseUrl, required this.transport, required this.tokens, this.onSessionExpired});

  String baseUrl; // set from the in-app Server Settings screen; never hard-coded
  final HttpTransport transport;
  final TokenStore tokens;
  final void Function()? onSessionExpired;
  Future<bool>? _refreshing;

  Uri _uri(String path, [Map<String, dynamic>? query]) {
    final base = baseUrl.endsWith('/') ? baseUrl.substring(0, baseUrl.length - 1) : baseUrl;
    final q = <String, String>{};
    query?.forEach((k, v) {
      if (v != null) q[k] = v.toString();
    });
    return Uri.parse('$base$path').replace(queryParameters: q.isEmpty ? null : q);
  }

  Future<bool> checkHealth() async {
    try {
      final r = await transport.send('GET', _uri('/health'), timeout: const Duration(seconds: 6));
      return r.status == 200;
    } on NetworkException {
      return false;
    }
  }

  /// Returns the decoded JSON body (Map/List) or null for 204.
  Future<dynamic> request(
    String method,
    String path, {
    Object? body,
    Map<String, dynamic>? query,
    bool auth = true,
  }) async {
    final r = await _send(method, path, body: body, query: query, auth: auth);
    return _decode(r);
  }

  Future<List<int>> requestBytes(String path, {Map<String, dynamic>? query}) async {
    final r = await _send('GET', path, query: query);
    if (r.status >= 400) _decode(r);
    return r.bodyBytes;
  }

  /// v3.1: POST that returns raw bytes (the cutout-label PDF). Errors are decoded like every other call.
  Future<List<int>> postBytes(String path, [Object? body]) async {
    final r = await _send('POST', path, body: body ?? <String, dynamic>{});
    if (r.status >= 400) _decode(r);
    return r.bodyBytes;
  }

  Future<TransportResponse> _send(
    String method,
    String path, {
    Object? body,
    Map<String, dynamic>? query,
    bool auth = true,
    bool retried = false,
  }) async {
    final headers = <String, String>{
      'Accept': 'application/json',
      'X-Client-Platform': appPlatform, // V4.0: lets the Developer Console list which app versions are in use
      'X-Client-Version': appVersion,
    };
    List<int>? bytes;
    if (body != null) {
      headers['Content-Type'] = 'application/json';
      bytes = utf8.encode(jsonEncode(body));
    }
    if (auth) {
      final t = await tokens.readAccess();
      if (t != null) headers['Authorization'] = 'Bearer $t';
    }
    final r = await transport.send(method, _uri(path, query), headers: headers, body: bytes);
    if (r.status == 401 && auth && !retried && path != '/auth/refresh') {
      if (await _refreshOnce()) {
        return _send(method, path, body: body, query: query, auth: auth, retried: true);
      }
      onSessionExpired?.call();
    }
    return r;
  }

  Future<bool> _refreshOnce() {
    return _refreshing ??= _doRefresh().whenComplete(() => _refreshing = null);
  }

  Future<bool> _doRefresh() async {
    final refresh = await tokens.readRefresh();
    if (refresh == null) return false;
    try {
      final r = await transport.send(
        'POST',
        _uri('/auth/refresh'),
        headers: {'Content-Type': 'application/json'},
        body: utf8.encode(jsonEncode({'refresh_token': refresh})),
      );
      if (r.status != 200) {
        await tokens.clear();
        return false;
      }
      final j = jsonDecode(r.body) as Map<String, dynamic>;
      await tokens.save(j['access_token'] as String, j['refresh_token'] as String);
      return true;
    } on NetworkException {
      return false; // keep tokens; we may simply be offline
    }
  }

  dynamic _decode(TransportResponse r) {
    if (r.status == 204 || r.body.isEmpty) return null;
    dynamic j;
    try {
      j = jsonDecode(r.body);
    } catch (_) {
      if (r.status >= 400) throw ApiException(r.status, 'Server error (${r.status})');
      rethrow;
    }
    if (r.status >= 400) {
      throw ApiException(r.status, _message(j, r.status), j);
    }
    return j;
  }

  /// FastAPI errors: {"detail": "text"} | {"detail": {"message":..,"errors":[..]}} | {"detail":[{msg,loc},..]}
  static String _message(dynamic j, int status) {
    if (j is Map && j.containsKey('detail')) {
      final d = j['detail'];
      if (d is String) return d;
      if (d is Map && d['message'] is String) {
        final errs = d['errors'];
        if (errs is List && errs.isNotEmpty) {
          final lines = errs.take(5).map((e) => e is Map ? '#${(e['index'] ?? 0) + 1}: ${e['error']}' : '$e');
          return '${d['message']}\n${lines.join('\n')}';
        }
        return d['message'] as String;
      }
      if (d is List && d.isNotEmpty) {
        return d.take(3).map((e) => e is Map ? (e['msg'] ?? e.toString()) : e.toString()).join('; ');
      }
    }
    return 'Request failed ($status)';
  }

  /// multipart/form-data upload (drawings, Excel/CSV import). Built by hand so the core needs no HTTP package.
  Future<dynamic> upload(
    String path, {
    required String fileField,
    required String filename,
    required List<int> bytes,
    Map<String, String> fields = const {},
  }) async {
    final boundary = '----tantra${DateTime.now().microsecondsSinceEpoch}';
    final out = <int>[];
    void add(String s) => out.addAll(utf8.encode(s));
    fields.forEach((k, v) {
      add('--$boundary\r\nContent-Disposition: form-data; name="$k"\r\n\r\n$v\r\n');
    });
    final safeName = filename.replaceAll('"', '_').replaceAll('\r', '').replaceAll('\n', '');
    add(
      '--$boundary\r\nContent-Disposition: form-data; name="$fileField"; filename="$safeName"\r\n'
      'Content-Type: application/octet-stream\r\n\r\n',
    );
    out.addAll(bytes);
    add('\r\n--$boundary--\r\n');
    Future<TransportResponse> go() async {
      final t = await tokens.readAccess();
      return transport.send(
        'POST',
        _uri(path),
        headers: {
          'Accept': 'application/json',
          'X-Client-Platform': appPlatform,
          'X-Client-Version': appVersion,
          'Content-Type': 'multipart/form-data; boundary=$boundary',
          if (t != null) 'Authorization': 'Bearer $t',
        },
        body: out,
        timeout: const Duration(seconds: 60),
      );
    }

    var r = await go();
    if (r.status == 401 && await _refreshOnce()) r = await go();
    return _decode(r);
  }

  // -------- conveniences --------
  Future<dynamic> get(String path, {Map<String, dynamic>? query}) => request('GET', path, query: query);
  Future<dynamic> post(String path, [Object? body]) => request('POST', path, body: body ?? <String, dynamic>{});
  Future<dynamic> patch(String path, Object body) => request('PATCH', path, body: body);
  Future<dynamic> put(String path, Object body) => request('PUT', path, body: body);
  Future<dynamic> delete(String path) => request('DELETE', path);

  // -------- auth --------
  Future<Map<String, dynamic>> login(String username, String password, {String device = ''}) async {
    final j = await request(
      'POST',
      '/auth/login',
      auth: false,
      body: {'username': username, 'password': password, 'device_name': device},
    ) as Map<String, dynamic>;
    await tokens.save(j['access_token'] as String, j['refresh_token'] as String);
    return j;
  }

  Future<void> logout() async {
    try {
      await request('POST', '/auth/logout');
    } on NetworkException {
      // offline logout still clears local credentials
    } on ApiException {
      // already invalid
    }
    await tokens.clear();
  }
}

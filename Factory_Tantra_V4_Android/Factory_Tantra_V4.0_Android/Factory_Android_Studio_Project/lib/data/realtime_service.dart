import 'dart:async';
import 'dart:convert';

import 'package:web_socket_channel/web_socket_channel.dart';

/// WebSocket connection to /ws with automatic reconnect (exponential back-off, max 30 s).
/// Emits decoded {event, payload} maps. After EVERY (re)connect it emits a synthetic {event: 'connected'} so the
/// app can pull missed notifications and refresh open screens.
class RealtimeService {
  RealtimeService({required this.baseUrl, required this.tokenProvider});
  final String Function() baseUrl;
  final Future<String?> Function() tokenProvider;

  final _out = StreamController<Map<String, dynamic>>.broadcast();
  Stream<Map<String, dynamic>> get events => _out.stream;

  WebSocketChannel? _ch;
  StreamSubscription? _sub;
  Timer? _retry;
  Timer? _ping;
  bool _wanted = false;
  int _attempt = 0;
  bool connected = false;

  void start() {
    _wanted = true;
    _connect();
  }

  Future<void> _connect() async {
    if (!_wanted) return;
    final token = await tokenProvider();
    if (token == null) return;
    var url = baseUrl().trim();
    url = url.replaceFirst(RegExp(r'^https://'), 'wss://').replaceFirst(RegExp(r'^http://'), 'ws://');
    if (url.endsWith('/')) url = url.substring(0, url.length - 1);
    try {
      _ch = WebSocketChannel.connect(Uri.parse('$url/ws?token=${Uri.encodeQueryComponent(token)}'));
      await _ch!.ready;
      connected = true;
      _attempt = 0;
      _out.add({'event': 'connected', 'payload': <String, dynamic>{}});
      _ping?.cancel();
      _ping = Timer.periodic(const Duration(seconds: 25), (_) => _ch?.sink.add('ping'));
      _sub = _ch!.stream.listen(
        (m) {
          if (m == 'pong') return;
          try {
            final j = jsonDecode(m as String);
            if (j is Map<String, dynamic>) _out.add(j);
          } catch (_) {}
        },
        onDone: _lost,
        onError: (_) => _lost(),
        cancelOnError: true,
      );
    } catch (_) {
      _lost();
    }
  }

  void _lost() {
    connected = false;
    _ping?.cancel();
    _sub?.cancel();
    _ch = null;
    if (!_wanted) return;
    _attempt++;
    final secs = (1 << (_attempt > 5 ? 5 : _attempt)).clamp(1, 30);
    _retry?.cancel();
    _retry = Timer(Duration(seconds: secs), _connect);
  }

  void stop() {
    _wanted = false;
    connected = false;
    _retry?.cancel();
    _ping?.cancel();
    _sub?.cancel();
    _ch?.sink.close();
    _ch = null;
  }
}

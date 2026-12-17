import 'dart:async';
import 'dart:io';

import 'package:http/http.dart' as http;

import '../core/network/http_transport.dart';

/// Production transport built on package:http. Every "cannot reach the server" failure becomes a
/// NetworkException, which is what triggers offline queueing in the sync engine.
class PackageHttpTransport implements HttpTransport {
  PackageHttpTransport([http.Client? client]) : _client = client ?? http.Client();
  final http.Client _client;

  @override
  Future<TransportResponse> send(
    String method,
    Uri url, {
    Map<String, String>? headers,
    List<int>? body,
    Duration timeout = const Duration(seconds: 15),
  }) async {
    try {
      final req = http.Request(method, url);
      if (headers != null) req.headers.addAll(headers);
      if (body != null) req.bodyBytes = body;
      final streamed = await _client.send(req).timeout(timeout);
      final bytes = await streamed.stream.toBytes().timeout(timeout);
      return TransportResponse(streamed.statusCode, bytes, streamed.headers);
    } on TimeoutException {
      throw NetworkException('The server did not answer in time');
    } on SocketException catch (e) {
      throw NetworkException(e.message);
    } on HandshakeException catch (e) {
      throw NetworkException('Secure connection failed: ${e.message}');
    } on http.ClientException catch (e) {
      throw NetworkException(e.message);
    }
  }
}

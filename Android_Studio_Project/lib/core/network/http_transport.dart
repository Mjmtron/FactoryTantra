import 'dart:convert';

/// Raw HTTP response, independent of any HTTP package so the core stays pure Dart (and testable anywhere).
class TransportResponse {
  TransportResponse(this.status, this.bodyBytes, [this.headers = const {}]);
  final int status;
  final List<int> bodyBytes;
  final Map<String, String> headers;
  String get body => utf8.decode(bodyBytes, allowMalformed: true);
}

/// Thrown when the server cannot be reached at all (no Wi-Fi, server off, DNS, timeout).
/// This is the signal that makes the app queue work offline instead of showing an error.
class NetworkException implements Exception {
  NetworkException(this.message);
  final String message;
  @override
  String toString() => 'NetworkException: $message';
}

abstract class HttpTransport {
  Future<TransportResponse> send(
    String method,
    Uri url, {
    Map<String, String>? headers,
    List<int>? body,
    Duration timeout = const Duration(seconds: 15),
  });
}

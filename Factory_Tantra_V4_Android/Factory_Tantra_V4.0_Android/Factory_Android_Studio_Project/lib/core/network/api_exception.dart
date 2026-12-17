/// A response the server understood and refused (validation, permission, conflict...).
/// Never thrown for connectivity problems - see NetworkException.
class ApiException implements Exception {
  ApiException(this.status, this.message, [this.details]);
  final int status;
  final String message;
  final dynamic details;

  bool get isUnauthorized => status == 401;
  bool get isForbidden => status == 403;
  bool get isConflict => status == 409;

  @override
  String toString() => 'ApiException($status): $message';
}

/// Pure-Dart form validation (no Flutter) so it can be unit tested and run against the live server.
/// Every field is either MANDATORY or OPTIONAL; the UI shows a "*" for mandatory ones and highlights the ones in error.
typedef Validator = String? Function(String value);

class FieldSpec {
  const FieldSpec(this.key, this.label, {this.mandatory = false, this.validators = const []});
  final String key;
  final String label;
  final bool mandatory;
  final List<Validator> validators;

  /// Label shown on screen: mandatory fields end with " *".
  String get displayLabel => mandatory ? '$label *' : label;

  String? check(String? raw) {
    final v = (raw ?? '').trim();
    if (v.isEmpty) return mandatory ? '$label is required' : null;
    for (final f in validators) {
      final e = f(v);
      if (e != null) return '$label: $e';
    }
    return null;
  }
}

class Rules {
  static Validator wholeNumber({int min = 0, int? max}) => (v) {
    final n = int.tryParse(v);
    if (n == null) return 'enter a whole number';
    if (n < min) return 'must be at least $min';
    if (max != null && n > max) return 'must be at most $max';
    return null;
  };

  static Validator decimal({double min = 0, double? max, bool minExclusive = false}) => (v) {
    final n = double.tryParse(v.replaceAll(',', '.'));
    if (n == null) return 'enter a number';
    if (minExclusive ? n <= min : n < min) return minExclusive ? 'must be greater than $min' : 'must be at least $min';
    if (max != null && n > max) return 'must be at most $max';
    return null;
  };

  static Validator maxLength(int n) => (v) => v.length > n ? 'at most $n characters' : null;
}

class FormErrors {
  FormErrors(this.errors);
  final Map<String, String> errors;
  bool get ok => errors.isEmpty;
  String? operator [](String key) => errors[key];
  String? get first => errors.isEmpty ? null : errors.values.first;
  FormErrors merge(FormErrors other) => FormErrors({...errors, ...other.errors});
}

class FormSpec {
  const FormSpec(this.fields);
  final List<FieldSpec> fields;

  FieldSpec? field(String key) {
    for (final f in fields) {
      if (f.key == key) return f;
    }
    return null;
  }

  /// Validates every field (not just the first bad one) so all problems are highlighted at once.
  FormErrors validate(Map<String, String?> values) {
    final out = <String, String>{};
    for (final f in fields) {
      final e = f.check(values[f.key]);
      if (e != null) out[f.key] = e;
    }
    return FormErrors(out);
  }
}

/// Maps a server validation reply onto form fields. FastAPI sends either {"detail": "text"} or
/// {"detail": [{"loc": ["body", "field"], "msg": "..."}]}. Field-level errors are returned per key; text-only errors under ''.
FormErrors serverFieldErrors(dynamic details, String message, Iterable<String> knownKeys) {
  final out = <String, String>{};
  final keys = knownKeys.toSet();
  dynamic d = details;
  if (d is Map && d['detail'] != null) d = d['detail'];
  if (d is List) {
    for (final e in d) {
      if (e is Map) {
        final loc = e['loc'];
        final key = loc is List && loc.isNotEmpty ? loc.last.toString() : '';
        final msg = (e['msg'] ?? '').toString();
        if (keys.contains(key)) {
          out[key] = msg;
        } else if (msg.isNotEmpty) {
          out[''] = out[''] == null ? msg : '${out['']}; $msg';
        }
      }
    }
  }
  if (out.isEmpty && message.isNotEmpty) out[''] = message;
  return FormErrors(out);
}

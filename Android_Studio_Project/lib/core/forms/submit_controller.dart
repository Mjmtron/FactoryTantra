import '../network/api_exception.dart';
import 'form_rules.dart';

/// Keeps what the user typed so a failed submit never loses it (validation error, server refusal, network drop, app killed).
abstract class DraftStore {
  Future<void> save(String key, Map<String, String> values);
  Future<Map<String, String>?> load(String key);
  Future<void> clear(String key);
}

class MemoryDraftStore implements DraftStore {
  final Map<String, Map<String, String>> _m = {};
  @override
  Future<void> save(String key, Map<String, String> values) async => _m[key] = Map.of(values);
  @override
  Future<Map<String, String>?> load(String key) async => _m[key] == null ? null : Map.of(_m[key]!);
  @override
  Future<void> clear(String key) async => _m.remove(key);
}

enum SubmitStatus {
  success, // saved on the server (draft cleared)
  invalid, // local validation failed: nothing sent, fields highlighted, values kept
  rejected, // the server refused: message/field errors shown, values kept
  networkError, // could not reach the server: values kept as a draft, retry possible
  duplicate, // the same form is already being sent (double tap)
}

class SubmitOutcome {
  const SubmitOutcome(this.status, {this.errors, this.message = '', this.result});
  final SubmitStatus status;
  final FormErrors? errors;
  final String message;
  final dynamic result;
  bool get ok => status == SubmitStatus.success;
  bool get canRetry => status == SubmitStatus.networkError || status == SubmitStatus.rejected || status == SubmitStatus.invalid;
}

/// One controller per form kind. `submit` validates, blocks double submission, calls [send] and classifies the outcome.
class SubmitController {
  SubmitController({required this.spec, required this.drafts, required this.draftKey});
  final FormSpec spec;
  final DraftStore drafts;
  final String draftKey;
  bool _inFlight = false;
  bool get busy => _inFlight;

  Future<Map<String, String>?> restoreDraft() => drafts.load(draftKey);

  /// Call on every edit (cheap) so a crash / navigation away keeps the values.
  Future<void> saveDraft(Map<String, String> values) => drafts.save(draftKey, values);

  Future<SubmitOutcome> submit(Map<String, String> values, Future<dynamic> Function() send) async {
    if (_inFlight) return const SubmitOutcome(SubmitStatus.duplicate, message: 'Already sending...');
    final local = spec.validate(values);
    if (!local.ok) {
      await drafts.save(draftKey, values);
      return SubmitOutcome(SubmitStatus.invalid, errors: local, message: local.first ?? '');
    }
    _inFlight = true;
    try {
      final r = await send();
      await drafts.clear(draftKey);
      return SubmitOutcome(SubmitStatus.success, result: r);
    } on ApiException catch (e) {
      await drafts.save(draftKey, values);
      final fe = serverFieldErrors(e.details, e.message, spec.fields.map((f) => f.key));
      return SubmitOutcome(SubmitStatus.rejected, errors: fe, message: e.message);
    } catch (e) {
      // NetworkException (or any transport failure): keep the draft, let the user retry.
      await drafts.save(draftKey, values);
      return SubmitOutcome(SubmitStatus.networkError, message: 'No connection to the factory server. Your entries are kept - try again.');
    } finally {
      _inFlight = false;
    }
  }
}

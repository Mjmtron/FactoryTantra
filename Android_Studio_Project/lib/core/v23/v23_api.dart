import '../network/api_client.dart';
import '../util/json_util.dart';

/// Typed access to the endpoints added in server V2.3 (XP ledger, corrections, skills, performance, dashboard).
/// Thin on purpose: the SERVER owns every rule (XP maths, permissions, audit); the app only sends and shows.
extension V23Api on ApiClient {
  // ---- XP ledger ----
  Future<Map<String, dynamic>> myXp({int limit = 100}) async => (await get('/xp/me', query: {'limit': limit})) as Map<String, dynamic>;
  Future<Map<String, dynamic>> userXp(int userId) async => (await get('/xp/users/$userId')) as Map<String, dynamic>;
  Future<Map<String, dynamic>> adjustXp(int userId, String bucket, int amount, String reason) async =>
      (await post('/xp/adjust', {'user_id': userId, 'bucket': bucket, 'amount': amount, 'reason': reason})) as Map<String, dynamic>;
  Future<Map<String, dynamic>> verifyXp(int logId) async => (await post('/xp/verify/$logId')) as Map<String, dynamic>;
  Future<Map<String, dynamic>> xpConfig() async => (await get('/xp/config')) as Map<String, dynamic>;
  Future<Map<String, dynamic>> saveXpConfig(Map<String, dynamic> body) async => (await put('/xp/config', body)) as Map<String, dynamic>;

  // ---- corrections + flags ----
  Future<List<Map<String, dynamic>>> myEntries({int limit = 30}) async => asMapList(await get('/production/my-entries', query: {'limit': limit}));
  Future<List<Map<String, dynamic>>> errorClasses() async => asMapList(await get('/corrections/error-classes'));
  Future<Map<String, dynamic>> requestCorrection(Map<String, dynamic> body) async => (await post('/corrections', body)) as Map<String, dynamic>;
  Future<List<Map<String, dynamic>>> corrections({String? status}) async => asMapList(await get('/corrections', query: {'status': status}));
  Future<Map<String, dynamic>> decideCorrection(int id, bool approve, String note) async =>
      (await post('/corrections/$id/decision', {'approve': approve, 'note': note})) as Map<String, dynamic>;
  Future<List<Map<String, dynamic>>> anomalies({String status = 'open'}) async => asMapList(await get('/anomalies', query: {'status': status}));
  Future<void> reviewAnomaly(int id, String status, String note) async => post('/anomalies/$id/review', {'status': status, 'note': note});

  // ---- skills / training ----
  Future<Map<String, dynamic>> mySkills() async => (await get('/skills/me')) as Map<String, dynamic>;
  Future<Map<String, dynamic>> userSkills(int userId) async => (await get('/skills/users/$userId')) as Map<String, dynamic>;
  Future<Map<String, dynamic>> assess(int userId, int processId, int score, String kind, String note) async =>
      (await post('/skills/assessments', {'user_id': userId, 'process_id': processId, 'score': score, 'kind': kind, 'note': note})) as Map<String, dynamic>;
  Future<List<Map<String, dynamic>>> training(int userId) async => asMapList(await get('/training/users/$userId'));
  Future<Map<String, dynamic>> addTraining(Map<String, dynamic> body) async => (await post('/training', body)) as Map<String, dynamic>;
  Future<Map<String, dynamic>> skillRecommendations() async => (await get('/skills/recommendations')) as Map<String, dynamic>;

  // ---- performance, achievements, boards, dashboard ----
  Future<Map<String, dynamic>> myPerformance({int days = 30}) async => (await get('/performance/me', query: {'days': days})) as Map<String, dynamic>;
  Future<Map<String, dynamic>> userPerformance(int userId, {int days = 30}) async =>
      (await get('/performance/users/$userId', query: {'days': days})) as Map<String, dynamic>;
  Future<List<Map<String, dynamic>>> myAchievements() async => asMapList(await get('/achievements/me'));
  Future<Map<String, dynamic>> leaderboards({int days = 30}) async => (await get('/leaderboards', query: {'days': days})) as Map<String, dynamic>;
  Future<Map<String, dynamic>> evaluateAchievements() async => (await post('/achievements/evaluate')) as Map<String, dynamic>;
  Future<Map<String, dynamic>> intelligence({int days = 30}) async => (await get('/dashboard/intelligence', query: {'days': days})) as Map<String, dynamic>;
}

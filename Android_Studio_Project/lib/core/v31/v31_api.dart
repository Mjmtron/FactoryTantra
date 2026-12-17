import '../network/api_client.dart';
import '../util/json_util.dart';

/// v3.1 order-level endpoints. Thin on purpose: every rule (eligibility, dependencies, XP, handover) is enforced by the server.
extension V31Api on ApiClient {
  // ---- order dashboard / workspace / history ----
  Future<List<Map<String, dynamic>>> orderBoard({String status = 'active', String q = ''}) async =>
      asMapList(await get('/orders/board', query: {'status': status, 'q': q}));
  Future<Map<String, dynamic>> myWorkspaceOrders() async => (await get('/workspace/orders')) as Map<String, dynamic>;
  /// [q] (v4.3) searches the parts of THIS order on the server: drawing no., part name, item no., description, PDF name.
  Future<Map<String, dynamic>> orderOverview(int orderId, {int? processId, String q = ''}) async =>
      (await get('/orders/$orderId/overview', query: {'process_id': processId, if (q.trim().isNotEmpty) 'q': q.trim()})) as Map<String, dynamic>;
  Future<List<Map<String, dynamic>>> orderTimeline(int orderId) async => asMapList(await get('/orders/$orderId/timeline'));

  // ---- whole-order / selected-parts update (action: start | complete | hold | resume) ----
  Future<Map<String, dynamic>> stageUpdate(int orderId, int processId, String action,
      {List<int>? partIds, String note = '', int? machineId, String? clientOpId, bool dryRun = false, bool atomic = false}) async =>
      (await post('/orders/$orderId/stages/$processId/update', {
        'action': action,
        if (partIds != null) 'part_ids': partIds,
        'note': note,
        if (machineId != null) 'machine_id': machineId,
        if (clientOpId != null) 'client_op_id': clientOpId,
        'dry_run': dryRun,
        'atomic': atomic,
      })) as Map<String, dynamic>;

  // ---- QR cutout labels ----
  Future<List<int>> labelsPdf(int orderId, {String duplicatePolicy = 'ask'}) =>
      postBytes('/orders/$orderId/labels/pdf', {'duplicate_policy': duplicatePolicy});

  // ---- inspections ----
  Future<Map<String, dynamic>> recordInspection(int componentId, String result,
          {String remarks = '', String reworkInstructions = '', int? quantityChecked}) async =>
      (await post('/components/$componentId/inspections', {
        'result': result,
        'remarks': remarks,
        'rework_instructions': reworkInstructions,
        if (quantityChecked != null) 'quantity_checked': quantityChecked,
      })) as Map<String, dynamic>;
  Future<Map<String, dynamic>> inspectionHistory(int componentId) async =>
      (await get('/components/$componentId/inspections')) as Map<String, dynamic>;

  // ---- order-based XP ----
  Future<List<Map<String, dynamic>>> orderXp(int orderId) async => asMapList(await get('/orders/$orderId/xp'));

  // ---- drawing vault: server folders and per-order availability ----
  Future<Map<String, dynamic>> orderDrawingAvailability(int orderId) async =>
      (await get('/drawings/orders/$orderId/availability')) as Map<String, dynamic>;
  Future<List<Map<String, dynamic>>> drawingFolders({int? orderId}) async =>
      asMapList(await get('/drawings/folders', query: {'order_id': orderId}));
  Future<Map<String, dynamic>> addDrawingFolder(String path, {String label = '', int? orderId}) async =>
      (await post('/drawings/folders', {'path': path, 'label': label, if (orderId != null) 'order_id': orderId})) as Map<String, dynamic>;
  Future<Map<String, dynamic>> editDrawingFolder(int id, Map<String, dynamic> body) async =>
      (await patch('/drawings/folders/$id', body)) as Map<String, dynamic>;
  Future<Map<String, dynamic>> verifyDrawingFolder(int id) async => (await post('/drawings/folders/$id/verify')) as Map<String, dynamic>;
}

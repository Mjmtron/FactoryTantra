import 'dart:convert';

import '../network/api_client.dart';
import '../util/json_util.dart';

/// Typed access to the endpoints added in server V2.1. Thin on purpose: the SERVER owns every business rule
/// (stock balances, task claiming, Excel comparison); the app only sends requests and shows the answer.
extension V21Api on ApiClient {
  // ---- tasks: self-assignment ----
  Future<List<Map<String, dynamic>>> availableTasks() async => asMapList(await get('/tasks/available'));
  Future<Map<String, dynamic>> claimTask(int taskId) async => (await post('/tasks/$taskId/claim')) as Map<String, dynamic>;
  // ---- v4.1 shared department work (the server decides who may join / share; joining can never be undone) ----
  Future<List<Map<String, dynamic>>> taskParticipants(int taskId) async => asMapList(await get('/tasks/$taskId/participants'));
  Future<List<Map<String, dynamic>>> taskLogs(int taskId) async => asMapList(await get('/tasks/$taskId/logs'));
  Future<List<Map<String, dynamic>>> taskColleagues(int taskId) async => asMapList(await get('/tasks/$taskId/colleagues'));
  Future<void> shareTask(int taskId, int userId) async => post('/tasks/$taskId/share', {'user_id': userId});
  Future<void> setAvailability(int userId, String availability) async =>
      put('/users/$userId/availability', {'availability': availability});

  // ---- employee preferences ----
  Future<Map<String, dynamic>> getPreferences(int userId) async => (await get('/users/$userId/preferences')) as Map<String, dynamic>;
  Future<Map<String, dynamic>> savePreferences(int userId, Map<String, dynamic> body) async =>
      (await put('/users/$userId/preferences', body)) as Map<String, dynamic>;

  // ---- sheet inventory ----
  Future<Map<String, dynamic>> sheetSpecs() async => (await get('/sheet-inventory/specs')) as Map<String, dynamic>;
  Future<List<Map<String, dynamic>>> sheetGroups({
    String? material,
    String? grade,
    String? thicknessMm,
    int? sizeId,
    String? location,
    String? availability,
  }) async {
    final r = await get('/sheet-inventory', query: {
      'material': material,
      'grade': grade,
      'thickness_mm': thicknessMm,
      'size_id': sizeId,
      'location': location,
      'availability': availability,
    });
    return asMapList((r as Map)['groups']);
  }

  Future<Map<String, dynamic>> addSheetStock(Map<String, dynamic> body) async => (await post('/sheet-inventory/stock', body)) as Map<String, dynamic>;
  Future<Map<String, dynamic>> issueSheets(Map<String, dynamic> body) async => (await post('/sheet-inventory/issue', body)) as Map<String, dynamic>;

  // ---- Excel synchronisation ----
  Future<Map<String, dynamic>> excelInspect(String filename, List<int> bytes) async =>
      (await upload('/excel/inspect', fileField: 'file', filename: filename, bytes: bytes)) as Map<String, dynamic>;

  Future<Map<String, dynamic>> excelPreview(
    String filename,
    List<int> bytes, {
    Map<String, String?>? mapping,
    String? orderNumber,
    int? orderId,
    int? companyId,
    String? defaultSuborder,
    int? templateId,
    String? bendingDefault, // v3.1: 'all' | 'none' | 'manual' when the sheet has no bending column
  }) async {
    final fields = <String, String>{
      if (bendingDefault != null) 'options': jsonEncode({'bending_default': bendingDefault}),
      if (mapping != null) 'mapping': jsonEncode(mapping),
      if (orderNumber != null && orderNumber.isNotEmpty) 'order_number': orderNumber,
      if (orderId != null) 'order_id': '$orderId',
      if (companyId != null) 'company_id': '$companyId',
      if (defaultSuborder != null && defaultSuborder.isNotEmpty) 'default_suborder': defaultSuborder,
      if (templateId != null) 'template_id': '$templateId',
    };
    return (await upload('/excel/preview', fileField: 'file', filename: filename, bytes: bytes, fields: fields)) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> excelApprove(int sessionId, List<Map<String, dynamic>> decisions, {String note = ''}) async =>
      (await post('/excel/sessions/$sessionId/approve', {'decisions': decisions, 'note': note})) as Map<String, dynamic>;
  Future<Map<String, dynamic>> excelReject(int sessionId, {String note = ''}) async =>
      (await post('/excel/sessions/$sessionId/reject', {'note': note})) as Map<String, dynamic>;
  Future<List<Map<String, dynamic>>> excelHistory({String? orderNumber}) async =>
      asMapList(await get('/excel/sessions', query: {'order_number': orderNumber}));

  // ---- bulk editor ----
  Future<Map<String, dynamic>> bulkPreview(List<int> ids, Map<String, dynamic> changes) async =>
      (await post('/bulk-edit/preview', {'component_ids': ids, 'changes': changes})) as Map<String, dynamic>;
  Future<Map<String, dynamic>> bulkApply(List<int> ids, Map<String, dynamic> changes, Map<String, String> decisions) async =>
      (await post('/bulk-edit/apply', {'component_ids': ids, 'changes': changes, 'decisions': decisions})) as Map<String, dynamic>;

  // ---- structure, QR, drawings, health ----
  Future<Map<String, dynamic>> orderTree(int orderId, {String q = '', String status = '', List<int> expand = const []}) async =>
      (await get('/orders/$orderId/tree', query: {'q': q, 'status': status, 'expand': expand.join(',')})) as Map<String, dynamic>;
  Future<Map<String, dynamic>> orderDashboard(int orderId) async => (await get('/orders/$orderId/dashboard')) as Map<String, dynamic>;
  Future<Map<String, dynamic>> scanCode(String code) async => (await get('/scan', query: {'code': code})) as Map<String, dynamic>;
  Future<List<int>> componentQrPng(int componentId) => requestBytes('/components/$componentId/qr.png');
  Future<Map<String, dynamic>> drawingInfo(int attachmentId) async => (await get('/drawings/$attachmentId/info')) as Map<String, dynamic>;
  Future<List<int>> drawingPage(int attachmentId, int page, {double scale = 1.5, int rotate = 0, bool thumb = false}) =>
      requestBytes('/drawings/$attachmentId/page/$page.png', query: {'scale': scale, 'rotate': rotate, 'thumb': thumb});
  Future<Map<String, dynamic>> systemHealth() async => (await get('/system/health')) as Map<String, dynamic>;
  Future<List<Map<String, dynamic>>> processTemplates() async => asMapList(await get('/process-templates'));
}

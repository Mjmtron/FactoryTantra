import '../network/api_client.dart';
import '../util/json_util.dart';
import 'v3_models.dart';

/// Typed access to the V3 server endpoints (role workspaces, drawing vault). Thin on purpose: the server owns the rules.
extension V3Api on ApiClient {
  // ---- role workspaces ----
  Future<List<Workspace>> workspaces() async => asMapList(await get('/workspaces/mine')).map(Workspace.fromJson).toList();
  Future<List<WorkspaceJob>> workspaceJobs(String key) async =>
      asMapList(await get('/workspaces/$key/jobs')).map(WorkspaceJob.fromJson).toList();
  Future<Map<String, dynamic>> handover(int componentId) async => (await get('/workspaces/handover/$componentId')) as Map<String, dynamic>;

  // ---- drawing vault (PDF pages are rendered by the server, the phone only shows PNGs) ----
  Future<List<Map<String, dynamic>>> myDrawingTasks() async => asMapList(await get('/drawings/my-tasks'));
  Future<Map<String, dynamic>> vaultInfo(int componentId) async => (await get('/drawings/components/$componentId/info')) as Map<String, dynamic>;
  Future<List<int>> vaultPage(int componentId, int page, {double scale = 1.5, int rotate = 0, bool thumb = false}) =>
      requestBytes('/drawings/components/$componentId/page/$page.png', query: {'scale': scale, 'rotate': rotate, 'thumb': thumb});
  Future<Map<String, dynamic>> vaultSearch(int componentId, String q) async =>
      (await get('/drawings/components/$componentId/search', query: {'q': q})) as Map<String, dynamic>;
}

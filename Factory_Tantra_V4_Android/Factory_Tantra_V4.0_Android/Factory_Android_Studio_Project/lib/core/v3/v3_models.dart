import '../util/json_util.dart';

/// Factory Tantra V3 client models (role workspaces + drawing vault). Pure Dart: no Flutter imports, so they are unit-tested
/// without a device. The SERVER decides every rule (who sees which job, how many pieces may be worked on, drawing state);
/// these classes only read what it sends.

/// What the server says about the drawing of a component.
enum DrawingState { ok, noDrawingLinked, missingOnServer, changedPendingApproval, unknown }

DrawingState parseDrawingState(String? s) {
  switch (s) {
    case 'ok':
      return DrawingState.ok;
    case 'no_drawing_linked':
      return DrawingState.noDrawingLinked;
    case 'missing_on_server':
      return DrawingState.missingOnServer;
    case 'changed_pending_approval':
      return DrawingState.changedPendingApproval;
    default:
      return DrawingState.unknown;
  }
}

/// Short label for badges / banners.
String drawingStateLabel(DrawingState s) {
  switch (s) {
    case DrawingState.ok:
      return 'Drawing';
    case DrawingState.noDrawingLinked:
      return 'No drawing linked';
    case DrawingState.missingOnServer:
      return 'Drawing missing on server';
    case DrawingState.changedPendingApproval:
      return 'Drawing changed - not approved';
    case DrawingState.unknown:
      return 'Drawing';
  }
}

class Workspace {
  Workspace({required this.key, required this.label, required this.processes});
  final String key;
  final String label;
  final List<String> processes;

  factory Workspace.fromJson(Map<String, dynamic> j) => Workspace(
        key: asStr(j['key']),
        label: asStr(j['label'], asStr(j['key'])),
        processes: (j['processes'] is List) ? (j['processes'] as List).map((e) => e.toString()).toList() : <String>[],
      );
}

class JobQty {
  JobQty({
    required this.required,
    required this.received,
    required this.completed,
    required this.rejected,
    required this.rework,
    required this.availableNow,
    required this.pending,
  });
  final int required;

  /// Pieces that reached this step from the previous required step (never more than upstream finished, unless an
  /// authorised override was recorded by the server).
  final int received;
  final int completed;
  final int rejected;
  final int rework;

  /// Pieces this worker may work on right now.
  final int availableNow;
  final int pending;

  factory JobQty.fromJson(Map<String, dynamic> j) => JobQty(
        required: asInt(j['required']),
        received: asInt(j['received']),
        completed: asInt(j['completed']),
        rejected: asInt(j['rejected']),
        rework: asInt(j['rework']),
        availableNow: asInt(j['available_now']),
        pending: asInt(j['pending']),
      );
}

class JobComponent {
  JobComponent({
    required this.id,
    required this.name,
    required this.partNumber,
    required this.drawingNumber,
    required this.revision,
    required this.material,
    required this.thicknessMm,
    required this.lengthMm,
    required this.widthMm,
    required this.sheetLengthMm,
    required this.sheetWidthMm,
    required this.instructions,
  });
  final int id;
  final String name;
  final String partNumber;
  final String drawingNumber;
  final String revision;
  final String? material;
  final double? thicknessMm;
  final double? lengthMm;
  final double? widthMm;
  final double? sheetLengthMm;
  final double? sheetWidthMm;
  final String instructions;

  static double? _d(dynamic v) => v == null ? null : asDouble(v);

  factory JobComponent.fromJson(Map<String, dynamic> j) => JobComponent(
        id: asInt(j['id']),
        name: asStr(j['name']),
        partNumber: asStr(j['part_number']),
        drawingNumber: asStr(j['drawing_number']),
        revision: asStr(j['revision']),
        material: j['material'] == null ? null : asStr(j['material']),
        thicknessMm: _d(j['thickness_mm']),
        lengthMm: _d(j['length_mm']),
        widthMm: _d(j['width_mm']),
        sheetLengthMm: _d(j['sheet_length_mm']),
        sheetWidthMm: _d(j['sheet_width_mm']),
        instructions: asStr(j['instructions']),
      );
}

class JobOrder {
  JobOrder({required this.id, required this.orderNumber, required this.company, required this.deliveryDate, required this.priority});
  final int id;
  final String orderNumber;
  final String company;
  final DateTime? deliveryDate;
  final int priority;

  factory JobOrder.fromJson(Map<String, dynamic> j) => JobOrder(
        id: asInt(j['id']),
        orderNumber: asStr(j['order_number']),
        company: asStr(j['company']),
        deliveryDate: asDate(j['delivery_date']),
        priority: asInt(j['priority'], 2),
      );
}

class JobDrawing {
  JobDrawing({required this.state, required this.message, required this.drawingNumber, required this.revision, required this.pages});
  final DrawingState state;

  /// Plain-language explanation from the server ("Drawing file is missing / not found on the server ...").
  final String message;
  final String drawingNumber;
  final String revision;
  final int pages;

  bool get canOpen => state == DrawingState.ok || state == DrawingState.changedPendingApproval;

  factory JobDrawing.fromJson(Map<String, dynamic> j) => JobDrawing(
        state: parseDrawingState(j['state']?.toString()),
        message: asStr(j['message']),
        drawingNumber: asStr(j['drawing_number']),
        revision: asStr(j['revision']),
        pages: asInt(j['pages']),
      );
}

/// One job (a component's step) in a role workspace.
class WorkspaceJob {
  WorkspaceJob({
    required this.stepId,
    required this.process,
    required this.status,
    required this.assignedUserId,
    required this.machineId,
    required this.component,
    required this.order,
    required this.qty,
    required this.canStart,
    required this.blockedReason,
    required this.drawing,
  });
  final int stepId;
  final String process;
  final String status;
  final int? assignedUserId;
  final int? machineId;
  final JobComponent component;
  final JobOrder order;
  final JobQty qty;
  final bool canStart;
  final String blockedReason;
  final JobDrawing drawing;

  bool isMine(int userId) => assignedUserId == userId;
  bool get isUnassigned => assignedUserId == null;

  factory WorkspaceJob.fromJson(Map<String, dynamic> j) => WorkspaceJob(
        stepId: asInt(j['step_id']),
        process: asStr(j['process']),
        status: asStr(j['status']),
        assignedUserId: j['assigned_user_id'] == null ? null : asInt(j['assigned_user_id']),
        machineId: j['machine_id'] == null ? null : asInt(j['machine_id']),
        component: JobComponent.fromJson(Map<String, dynamic>.from(j['component'] as Map)),
        order: JobOrder.fromJson(Map<String, dynamic>.from(j['order'] as Map)),
        qty: JobQty.fromJson(Map<String, dynamic>.from(j['qty'] as Map)),
        canStart: asBool(j['can_start']),
        blockedReason: asStr(j['blocked_reason']),
        drawing: JobDrawing.fromJson(Map<String, dynamic>.from(j['drawing'] as Map)),
      );
}

String _mm(double? v) => v == null ? '-' : (v == v.roundToDouble() ? v.toStringAsFixed(0) : v.toStringAsFixed(1));

/// The few facts each trade wants on the job card, in the order they matter. Only facts the server actually has are
/// shown (nothing is invented): bend angles / sequence, nesting sheets and defect photos are not recorded yet.
List<String> workspaceFacts(String workspaceKey, WorkspaceJob j) {
  final c = j.component;
  final mat = [if (c.material != null) c.material!, if (c.thicknessMm != null) '${_mm(c.thicknessMm)} mm'].join(' ');
  final size = (c.lengthMm != null && c.widthMm != null) ? '${_mm(c.lengthMm)} x ${_mm(c.widthMm)} mm' : null;
  final sheet = (c.sheetLengthMm != null && c.sheetWidthMm != null) ? '${_mm(c.sheetLengthMm)} x ${_mm(c.sheetWidthMm)} mm' : null;
  switch (workspaceKey) {
    case 'laser':
      return [
        if (mat.isNotEmpty) 'Material: $mat',
        if (sheet != null) 'Sheet: $sheet',
        if (size != null) 'Part: $size',
        if (j.machineId != null) 'Machine assigned',
      ];
    case 'bender':
      return [if (size != null) 'Part: $size', if (mat.isNotEmpty) 'Material: $mat'];
    case 'cad':
      return [
        if (c.drawingNumber.isNotEmpty) 'Drawing no: ${c.drawingNumber}${c.revision.isNotEmpty ? ' rev ${c.revision}' : ''}',
        if (mat.isNotEmpty) 'Material: $mat',
        if (sheet != null) 'Sheet: $sheet',
      ];
    case 'packager':
      return ['Order ${j.order.orderNumber} - ${j.order.company}', if (c.partNumber.isNotEmpty) 'Part no: ${c.partNumber}'];
    default:
      return [if (mat.isNotEmpty) 'Material: $mat', if (size != null) 'Part: $size'];
  }
}

import '../util/json_util.dart';

class AppUser {
  AppUser({
    required this.id,
    required this.username,
    required this.fullName,
    required this.role,
    required this.permissions,
    this.department,
    this.jobTitle,
    this.workstation = '',
    this.xp = 0,
    this.level = 1,
    this.isActive = true,
    this.participatesInProduction = false,
  });

  final int id;
  final String username;
  final String fullName;
  final String role;
  final Set<String> permissions;
  final String? department;
  final String? jobTitle;
  final String workstation;
  final int xp;
  final int level;
  final bool isActive;
  /// v4.3: this account takes part in production (always for admin/employee; for owner/developer only if the owner switched it on).
  final bool participatesInProduction;

  bool can(String permission) => permissions.contains(permission);

  factory AppUser.fromJson(Map<String, dynamic> j) => AppUser(
    id: asInt(j['id']),
    username: asStr(j['username']),
    fullName: asStr(j['full_name']),
    role: asStr(j['role']),
    permissions: (j['permissions'] is List) ? (j['permissions'] as List).map((e) => e.toString()).toSet() : <String>{},
    department: j['department']?.toString(),
    jobTitle: j['job_title']?.toString(),
    workstation: asStr(j['workstation']),
    xp: asInt(j['xp']),
    level: asInt(j['level'], 1),
    isActive: asBool(j['is_active'], true),
    participatesInProduction: asBool(j['participates_in_production'], false),
  );
}

/// One manufacturing step of one component, as shown on a task card.
class TaskItem {
  TaskItem({
    required this.id,
    required this.company,
    required this.orderNumber,
    required this.component,
    required this.drawingNumber,
    required this.stage,
    required this.requiredQty,
    required this.effectiveRequired,
    required this.completedQty,
    required this.pendingQty,
    required this.rejectedQty,
    required this.status,
    required this.priority,
    this.deadline,
    this.canStart = true,
    this.blockedReason = '',
    this.assignedUserId,
    this.componentId = 0,
    this.processId = 0,
    this.pendingSync = false,
    this.requiresMachine = false,
    this.machineRequired = false,
    this.machineId,
  });

  final int id;
  final String company;
  final String orderNumber;
  final String component;
  final String drawingNumber;
  final String stage;
  final int requiredQty;
  final int effectiveRequired;
  final int completedQty;
  final int pendingQty;
  final int rejectedQty;
  final String status;
  final int priority;
  final DateTime? deadline;
  final bool canStart;
  final String blockedReason;
  final int? assignedUserId;
  final int componentId;
  final int processId; // which manufacturing stage (used to look up eligible employees)
  final bool pendingSync; // true when local edits are queued and not yet confirmed by the server
  final bool requiresMachine; // the stage normally uses a machine
  final bool machineRequired; // the owner switched on "production entries must name the machine" for this stage
  final int? machineId;

  double get progress => effectiveRequired == 0 ? 1.0 : (completedQty / effectiveRequired).clamp(0.0, 1.0);
  bool get isDone => status == 'completed';
  bool get isOverdue => deadline != null && !isDone && deadline!.isBefore(DateTime.now());

  TaskItem copyWith({int? completedQty, int? pendingQty, String? status, bool? pendingSync}) => TaskItem(
    id: id,
    company: company,
    orderNumber: orderNumber,
    component: component,
    drawingNumber: drawingNumber,
    stage: stage,
    requiredQty: requiredQty,
    effectiveRequired: effectiveRequired,
    completedQty: completedQty ?? this.completedQty,
    pendingQty: pendingQty ?? this.pendingQty,
    rejectedQty: rejectedQty,
    status: status ?? this.status,
    priority: priority,
    deadline: deadline,
    canStart: canStart,
    blockedReason: blockedReason,
    assignedUserId: assignedUserId,
    componentId: componentId,
    processId: processId,
    pendingSync: pendingSync ?? this.pendingSync,
    requiresMachine: requiresMachine,
    machineRequired: machineRequired,
    machineId: machineId,
  );

  factory TaskItem.fromJson(Map<String, dynamic> j) => TaskItem(
    id: asInt(j['task_id'] ?? j['id']),
    company: asStr(j['company']),
    orderNumber: asStr(j['order_number']),
    component: asStr(j['component']),
    drawingNumber: asStr(j['drawing_number']),
    stage: asStr(j['stage'] ?? j['process']),
    requiredQty: asInt(j['required_qty']),
    effectiveRequired: asInt(j['effective_required'] ?? j['required_qty']),
    completedQty: asInt(j['completed_qty']),
    pendingQty: asInt(j['pending_qty']),
    rejectedQty: asInt(j['rejected_qty']),
    status: asStr(j['status'], 'not_started'),
    priority: asInt(j['priority'], 2),
    deadline: asDate(j['delivery_deadline']),
    canStart: asBool(j['can_start'], true),
    blockedReason: asStr(j['blocked_reason']),
    assignedUserId: j['assigned_user_id'] == null ? null : asInt(j['assigned_user_id']),
    componentId: asInt(j['component_id']),
    processId: asInt(j['process_id']),
    requiresMachine: asBool(j['requires_machine']),
    machineRequired: asBool(j['machine_required']),
    machineId: j['machine_id'] == null ? null : asInt(j['machine_id']),
  );

  Map<String, dynamic> toJson() => {
    'task_id': id,
    'company': company,
    'order_number': orderNumber,
    'component': component,
    'drawing_number': drawingNumber,
    'stage': stage,
    'required_qty': requiredQty,
    'effective_required': effectiveRequired,
    'completed_qty': completedQty,
    'pending_qty': pendingQty,
    'rejected_qty': rejectedQty,
    'status': status,
    'priority': priority,
    'delivery_deadline': deadline?.toIso8601String(),
    'can_start': canStart,
    'blocked_reason': blockedReason,
    'assigned_user_id': assignedUserId,
    'component_id': componentId,
    'process_id': processId,
    'requires_machine': requiresMachine,
    'machine_required': machineRequired,
    'machine_id': machineId,
  };
}

class OrderSummary {
  OrderSummary({
    required this.id,
    required this.orderNumber,
    required this.company,
    required this.status,
    required this.progressPct,
    required this.components,
    required this.priority,
    this.expectedDelivery,
  });
  final int id;
  final String orderNumber;
  final String company;
  final String status;
  final double progressPct;
  final int components;
  final int priority;
  final DateTime? expectedDelivery;

  bool get isLate =>
      expectedDelivery != null &&
      status != 'completed' &&
      status != 'cancelled' &&
      expectedDelivery!.isBefore(DateTime.now());

  factory OrderSummary.fromJson(Map<String, dynamic> j) => OrderSummary(
    id: asInt(j['id']),
    orderNumber: asStr(j['order_number']),
    company: asStr(j['company']),
    status: asStr(j['status']),
    progressPct: asDouble(j['progress_pct']),
    components: asInt(j['components']),
    priority: asInt(j['priority'], 2),
    expectedDelivery: asDate(j['expected_delivery']),
  );
}

class StepItem {
  StepItem({
    required this.id,
    required this.process,
    required this.status,
    required this.completed,
    required this.required,
    required this.enabled,
    this.assignedUserId,
    this.canStart = true,
    this.blockedReason = '',
  });
  final int id;
  final String process;
  final String status;
  final int completed;
  final int required;
  final bool enabled;
  final int? assignedUserId;
  final bool canStart;
  final String blockedReason;

  factory StepItem.fromJson(Map<String, dynamic> j) => StepItem(
    id: asInt(j['id']),
    process: asStr(j['process']),
    status: asStr(j['status']),
    completed: asInt(j['completed_qty']),
    required: asInt(j['effective_required'] ?? j['required_qty']),
    enabled: asBool(j['is_enabled'], true),
    assignedUserId: j['assigned_user_id'] == null ? null : asInt(j['assigned_user_id']),
    canStart: asBool(j['can_start'], true),
    blockedReason: asStr(j['blocked_reason']),
  );
}

class ComponentItem {
  ComponentItem({
    required this.id,
    required this.name,
    required this.drawingNumber,
    required this.requiredQty,
    required this.completedQty,
    required this.progressPct,
    this.material,
    this.thicknessMm,
    this.steps = const [],
    this.bendingRequired = false,
    this.partNumber = '',
    this.workflow = const [],
    this.statusLabel = '',
  });
  final int id;
  final String name;
  final String drawingNumber;
  final bool bendingRequired; // v3.1: bending is decided per part
  final String partNumber;
  final List<String> workflow; // names of this part's enabled steps, in order (only sent with steps)
  final String statusLabel; // e.g. "Laser Cutting: in progress"
  final int requiredQty;
  final int completedQty;
  final double progressPct;
  final String? material;
  final double? thicknessMm;
  final List<StepItem> steps;

  factory ComponentItem.fromJson(Map<String, dynamic> j) => ComponentItem(
    id: asInt(j['id']),
    name: asStr(j['name']),
    drawingNumber: asStr(j['drawing_number']),
    requiredQty: asInt(j['required_qty']),
    completedQty: asInt(j['completed_qty']),
    progressPct: asDouble(j['progress_pct']),
    material: j['material']?.toString(),
    thicknessMm: j['thickness_mm'] == null ? null : asDouble(j['thickness_mm']),
    steps: asMapList(j['steps']).map(StepItem.fromJson).toList(),
    bendingRequired: asBool(j['bending_required']),
    partNumber: asStr(j['part_number']),
    workflow: j['workflow'] is List ? (j['workflow'] as List).map((e) => e.toString()).toList() : const [],
    statusLabel: asStr(j['status_label']),
  );
}

class InventoryItemModel {
  InventoryItemModel({
    required this.id,
    required this.name,
    required this.category,
    required this.quantity,
    required this.reserved,
    required this.available,
    required this.weightKg,
    required this.unit,
    required this.location,
    required this.minStock,
    required this.lowStock,
    this.material,
    this.thicknessMm,
  });
  final int id;
  final String name;
  final String category;
  final double quantity;
  final double reserved;
  final double available;
  final double weightKg;
  final String unit;
  final String location;
  final double minStock;
  final bool lowStock;
  final String? material;
  final double? thicknessMm;

  factory InventoryItemModel.fromJson(Map<String, dynamic> j) => InventoryItemModel(
    id: asInt(j['id']),
    name: asStr(j['name']),
    category: asStr(j['category']),
    quantity: asDouble(j['quantity']),
    reserved: asDouble(j['reserved_quantity']),
    available: asDouble(j['available_quantity']),
    weightKg: asDouble(j['weight_kg']),
    unit: asStr(j['unit']),
    location: asStr(j['storage_location']),
    minStock: asDouble(j['min_stock']),
    lowStock: asBool(j['low_stock']),
    material: j['material']?.toString(),
    thicknessMm: j['thickness_mm'] == null ? null : asDouble(j['thickness_mm']),
  );
}

class NotificationItem {
  NotificationItem({
    required this.id,
    required this.kind,
    required this.title,
    required this.body,
    required this.isRead,
    this.createdAt,
    this.edited = false,
  });
  final int id;
  final String kind;
  final String title;
  final String body;
  final bool isRead;
  final DateTime? createdAt;
  final bool edited; // the sender edited this message after sending it

  factory NotificationItem.fromJson(Map<String, dynamic> j) => NotificationItem(
    id: asInt(j['id']),
    kind: asStr(j['kind']),
    title: asStr(j['title']),
    body: asStr(j['body']),
    isRead: asBool(j['is_read']),
    createdAt: asDate(j['created_at']),
    edited: asBool(j['edited']),
  );
}

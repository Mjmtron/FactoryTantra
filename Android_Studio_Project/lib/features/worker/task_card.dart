import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../core/models/models.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import '../orders/attachments_sheet.dart';
import 'progress_sheet.dart';
import 'team_sheet.dart';

/// One manufacturing task with the four big actions: START TASK / UPDATE PROGRESS / REPORT ISSUE / MARK COMPLETED.
class TaskCard extends StatelessWidget {
  const TaskCard({super.key, required this.task});
  final TaskItem task;

  Future<void> _start(BuildContext context) async {
    final app = context.read<AppState>();
    await runGuarded(context, () async {
      final r = await app.sync.submitStart(task.id);
      app.tick++;
      if (r.queued && context.mounted) toast(context, 'Saved on this phone - will sync when online');
    });
  }

  Future<void> _issue(BuildContext context) async {
    final desc = TextEditingController();
    var kind = 'quality';
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: const Text('Report an issue'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<String>(isExpanded: true, 
                initialValue: kind,
                items: const [
                  DropdownMenuItem(value: 'quality', child: Text('Quality problem')),
                  DropdownMenuItem(value: 'material', child: Text('Material problem')),
                  DropdownMenuItem(value: 'drawing', child: Text('Drawing unclear')),
                  DropdownMenuItem(value: 'safety', child: Text('Safety')),
                  DropdownMenuItem(value: 'other', child: Text('Other')),
                ],
                onChanged: (v) => set(() => kind = v ?? 'other'),
              ),
              const SizedBox(height: 10),
              Field('What is wrong?', desc, lines: 3),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Send')),
          ],
        ),
      ),
    );
    if (ok == true && context.mounted && desc.text.trim().length >= 3) {
      final app = context.read<AppState>();
      await runGuarded(context, () async {
        final r = await app.sync.submitIssue(task.id, kind, desc.text.trim());
        if (context.mounted) toast(context, r.queued ? 'Saved - will be sent when online' : 'Issue reported');
      });
    }
  }

  Future<void> _complete(BuildContext context) async {
    final app = context.read<AppState>();
    if (!app.online) {
      toast(context, 'Marking a task completed needs a connection to the server.', error: true);
      return;
    }
    await runGuarded(context, () async {
      await app.api.post('/tasks/${task.id}/complete');
      app.tick++;
    }, success: 'Task completed');
  }

  @override
  Widget build(BuildContext context) {
    final overdue = task.isOverdue;
    final border = task.status == 'blocked'
        ? Palette.red
        : overdue
        ? Palette.orange
        : priorityColor(task.priority).withOpacity(0.5);
    final canStart = (task.status == 'not_started' || task.status == 'assigned') && task.canStart;
    final waiting = !task.canStart && !task.isDone;
    return AnimatedContainer(
      duration: const Duration(milliseconds: 300),
      decoration: BoxDecoration(
        color: Palette.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: border, width: 1.4),
      ),
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 4,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              PriorityChip(task.priority),
              StatusChip(task.status),
              if (task.pendingSync) const Icon(Icons.cloud_upload_outlined, size: 16, color: Palette.amber),
              if (task.deadline != null)
                Text(
                  'Due ${DateFormat('d MMM').format(task.deadline!)}',
                  style: TextStyle(
                    color: overdue ? Palette.orange : Palette.muted,
                    fontWeight: FontWeight.w700,
                    fontSize: 12,
                  ),
                ),
            ],
          ),
          const SizedBox(height: 10),
          Text(task.component, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
          Text(
            '${task.company}  |  Order ${task.orderNumber}  |  Dwg ${task.drawingNumber}',
            style: const TextStyle(color: Palette.muted, fontSize: 12),
          ),
          const SizedBox(height: 4),
          Text(
            'STAGE: ${task.stage.toUpperCase()}',
            style: const TextStyle(color: Palette.amber, fontWeight: FontWeight.w900, letterSpacing: 1),
          ),
          const SizedBox(height: 10),
          GameBar(value: task.progress, color: task.status == 'completed' ? Palette.green : Palette.teal),
          const SizedBox(height: 6),
          Row(
            children: [
              _num('Required', task.effectiveRequired),
              _num('Done', task.completedQty),
              _num('Pending', task.pendingQty),
              if (task.rejectedQty > 0) _num('Rejected', task.rejectedQty, color: Palette.red),
            ],
          ),
          if (waiting)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(
                task.blockedReason.isEmpty ? 'Waiting for the previous stage' : task.blockedReason,
                style: const TextStyle(color: Palette.muted, fontSize: 12),
              ),
            ),
          const SizedBox(height: 12),
          if (!task.isDone)
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                if (canStart)
                  FilledButton.icon(
                    onPressed: () => _start(context),
                    icon: const Icon(Icons.play_arrow),
                    label: const Text('START TASK'),
                  ),
                if (task.canStart)
                  FilledButton.tonalIcon(
                    onPressed: () => showProgressSheet(context, task),
                    icon: const Icon(Icons.add_task),
                    label: const Text('UPDATE PROGRESS'),
                  ),
                if (task.componentId > 0)
                  OutlinedButton.icon(
                    onPressed: () => showAttachmentsSheet(
                      context,
                      ownerType: 'component',
                      ownerId: task.componentId,
                      title: 'Drawings - ${task.component}',
                    ),
                    icon: const Icon(Icons.architecture),
                    label: const Text('DRAWINGS'),
                  ),
                OutlinedButton.icon(
                  onPressed: () => showTeamSheet(context, task),
                  icon: const Icon(Icons.groups_outlined),
                  label: const Text('TEAM'),
                ),
                OutlinedButton.icon(
                  onPressed: () => _issue(context),
                  icon: const Icon(Icons.report_problem_outlined),
                  label: const Text('REPORT ISSUE'),
                ),
                if (task.pendingQty == 0)
                  FilledButton.icon(
                    style: FilledButton.styleFrom(backgroundColor: Palette.green, foregroundColor: Colors.black),
                    onPressed: () => _complete(context),
                    icon: const Icon(Icons.check_circle),
                    label: const Text('MARK COMPLETED'),
                  ),
              ],
            ),
        ],
      ),
    );
  }

  Widget _num(String label, int v, {Color color = Colors.white}) => Expanded(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          '$v',
          style: TextStyle(fontSize: 20, fontWeight: FontWeight.w900, color: color),
        ),
        Text(label, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Palette.muted, fontSize: 11)),
      ],
    ),
  );
}

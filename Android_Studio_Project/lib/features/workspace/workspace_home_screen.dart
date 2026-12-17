import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/models/models.dart';
import '../../core/v21/v21_api.dart';
import '../../core/v3/v3_api.dart';
import '../../core/v3/v3_models.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import '../orders/vault_drawing_viewer.dart';
import '../worker/task_card.dart';

/// WORK tab: the workspaces (CAD, Laser, Bender, Buffer, Packager, ...) this employee is authorised for, with a switcher,
/// and the jobs of the selected workspace. The server decides what appears here; a part whose route has no bending step can
/// never show up in the Bender workspace. Production updates reuse the existing task card, so the offline queue, XP and
/// idempotency behave exactly as before.
class WorkspaceHomeScreen extends StatefulWidget {
  const WorkspaceHomeScreen({super.key});
  @override
  State<WorkspaceHomeScreen> createState() => _WorkspaceHomeScreenState();
}

class _WorkspaceHomeScreenState extends State<WorkspaceHomeScreen> {
  List<Workspace> _spaces = [];
  String? _key;
  List<WorkspaceJob> _jobs = [];
  Map<int, TaskItem> _myTasks = {};
  bool _loading = true;
  String? _error;
  int _seenTick = -1;

  @override
  void initState() {
    super.initState();
    _loadAll();
  }

  Future<void> _loadAll() async {
    final app = context.read<AppState>();
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final spaces = await app.api.workspaces();
      var key = _key;
      if (spaces.isNotEmpty && !spaces.any((w) => w.key == key)) key = spaces.first.key;
      _spaces = spaces;
      _key = key;
      await _loadJobs();
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = errText(e);
          _loading = false;
        });
      }
    }
  }

  Future<void> _loadJobs() async {
    final app = context.read<AppState>();
    final key = _key;
    if (key == null) {
      if (mounted) setState(() => _loading = false);
      return;
    }
    try {
      final jobs = await app.api.workspaceJobs(key);
      // Assigned jobs reuse the existing task card (start / update / issue / complete, offline queue, idempotent updates).
      Map<int, TaskItem> mine = {};
      try {
        mine = {for (final t in await app.loadMyTasks()) t.id: t};
      } catch (_) {/* offline: cards fall back to a hint */}
      if (!mounted) return;
      setState(() {
        _jobs = jobs;
        _myTasks = mine;
        _loading = false;
        _error = null;
      });
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = errText(e);
          _loading = false;
        });
      }
    }
  }

  Future<void> _claim(WorkspaceJob j) async {
    final app = context.read<AppState>();
    final ok = await confirmDialog(context, 'Claim this job?', '${j.process} - ${j.component.name}\nOrder ${j.order.orderNumber}  |  ${j.qty.required} pieces', ok: 'Claim');
    if (!ok || !mounted) return;
    final done = await runGuarded(context, () async {
      await app.api.claimTask(j.stepId);
    }, success: 'Job assigned to you');
    if (done) app.tick++;
    await _loadJobs();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    if (_seenTick != app.tick) {
      final first = _seenTick == -1;
      _seenTick = app.tick;
      if (!first) WidgetsBinding.instance.addPostFrameCallback((_) => _loadJobs());
    }
    if (_loading && _spaces.isEmpty && _error == null) return const Center(child: CircularProgressIndicator());
    if (_error != null && _spaces.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Text(_error!, textAlign: TextAlign.center),
            const SizedBox(height: 12),
            FilledButton(onPressed: _loadAll, child: const Text('Try again')),
          ]),
        ),
      );
    }
    if (_spaces.isEmpty) {
      return const EmptyState('No workspace is set up for your job title yet. Ask the admin to give you a job title with processes.', icon: Icons.precision_manufacturing);
    }
    final ws = _spaces.firstWhere((w) => w.key == _key, orElse: () => _spaces.first);
    return Column(children: [
      if (_spaces.length > 1)
        SizedBox(
          height: 56,
          child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8), children: [
            for (final w in _spaces)
              Padding(
                padding: const EdgeInsets.only(right: 8),
                child: ChoiceChip(
                  label: Text(w.label, style: const TextStyle(fontSize: 15)),
                  selected: w.key == _key,
                  onSelected: (_) {
                    setState(() {
                      _key = w.key;
                      _loading = true;
                    });
                    _loadJobs();
                  },
                ),
              ),
          ]),
        )
      else
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
          child: Align(alignment: Alignment.centerLeft, child: Text(ws.label, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800))),
        ),
      if (_error != null) Padding(padding: const EdgeInsets.all(8), child: Text(_error!, style: const TextStyle(color: Palette.orange))),
      Expanded(
        child: RefreshIndicator(
          onRefresh: _loadJobs,
          child: _loading
              ? const Center(child: CircularProgressIndicator())
              : _jobs.isEmpty
                  ? ListView(children: const [SizedBox(height: 100), EmptyState('No jobs in this workspace right now.', icon: Icons.task_alt)])
                  : ListView.builder(
                      padding: const EdgeInsets.all(12),
                      itemCount: _jobs.length,
                      itemBuilder: (context, i) => _JobCard(
                        job: _jobs[i],
                        workspaceKey: ws.key,
                        myUserId: app.user!.id,
                        task: _myTasks[_jobs[i].stepId],
                        onClaim: () => _claim(_jobs[i]),
                      ),
                    ),
        ),
      ),
    ]);
  }
}

class _JobCard extends StatelessWidget {
  const _JobCard({required this.job, required this.workspaceKey, required this.myUserId, required this.task, required this.onClaim});
  final WorkspaceJob job;
  final String workspaceKey;
  final int myUserId;
  final TaskItem? task;
  final VoidCallback onClaim;

  Widget _num(String label, int v, {Color? color, bool big = false}) => Expanded(
        child: Column(children: [
          Text('$v', style: TextStyle(fontSize: big ? 28 : 22, fontWeight: FontWeight.w800, color: color)),
          Text(label, style: const TextStyle(fontSize: 11, color: Palette.muted)),
        ]),
      );

  Future<void> _drawing(BuildContext context) async {
    if (job.drawing.state == DrawingState.noDrawingLinked || job.drawing.state == DrawingState.missingOnServer) {
      await showDrawingProblem(context, job.drawing.message);
      return;
    }
    final handled = await openVaultDrawing(context, job.component.id);
    if (!handled && context.mounted) await showDrawingProblem(context, 'No drawing is linked to this component yet. Ask the admin.');
  }

  @override
  Widget build(BuildContext context) {
    final q = job.qty;
    final facts = workspaceFacts(workspaceKey, job);
    final due = job.order.deliveryDate;
    final dState = job.drawing.state;
    final dOk = dState == DrawingState.ok;
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(child: Text(job.component.name, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800))),
            PriorityChip(job.order.priority),
          ]),
          const SizedBox(height: 2),
          Text('${job.process}  |  Order ${job.order.orderNumber}${job.order.company.isNotEmpty ? ' - ${job.order.company}' : ''}',
              style: const TextStyle(color: Palette.muted)),
          if (due != null) Text('Delivery ${due.toIso8601String().substring(0, 10)}', style: const TextStyle(color: Palette.muted, fontSize: 12)),
          const SizedBox(height: 10),
          Row(children: [
            _num('AVAILABLE NOW', q.availableNow, color: q.availableNow > 0 ? Palette.green : Palette.muted, big: true),
            _num('RECEIVED', q.received),
            _num('DONE', q.completed),
            _num('REJECTED', q.rejected, color: q.rejected > 0 ? Palette.red : null),
            _num('REQUIRED', q.required),
          ]),
          if (!job.canStart && job.blockedReason.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Row(children: [
                const Icon(Icons.hourglass_top, size: 16, color: Palette.orange),
                const SizedBox(width: 6),
                Expanded(child: Text(job.blockedReason, style: const TextStyle(color: Palette.orange))),
              ]),
            ),
          if (facts.isNotEmpty)
            Padding(padding: const EdgeInsets.only(top: 8), child: Text(facts.join('   |   '), style: const TextStyle(fontSize: 13))),
          if (job.component.instructions.isNotEmpty)
            Padding(padding: const EdgeInsets.only(top: 6), child: Text(job.component.instructions, style: const TextStyle(fontSize: 13, color: Palette.muted))),
          const SizedBox(height: 10),
          SizedBox(
            width: double.infinity,
            height: 52,
            child: OutlinedButton.icon(
              onPressed: () => _drawing(context),
              icon: Icon(dOk ? Icons.picture_as_pdf : Icons.report_problem_outlined, color: dOk ? null : Palette.orange),
              label: Text(
                dOk ? 'Open drawing${job.drawing.revision.isNotEmpty ? ' (rev ${job.drawing.revision})' : ''}' : drawingStateLabel(dState),
                style: TextStyle(fontSize: 16, color: dOk ? null : Palette.orange),
              ),
            ),
          ),
          if (!dOk && job.drawing.message.isNotEmpty)
            Padding(padding: const EdgeInsets.only(top: 4), child: Text(job.drawing.message, style: const TextStyle(fontSize: 12, color: Palette.orange))),
          const SizedBox(height: 8),
          if (job.isMine(myUserId))
            (task != null
                ? TaskCard(task: task!)
                : const Text('Open Home to update this job (it is not in your offline list yet).', style: TextStyle(color: Palette.muted)))
          else if (job.isUnassigned)
            SizedBox(width: double.infinity, height: 52, child: FilledButton.icon(onPressed: onClaim, icon: const Icon(Icons.add_task), label: const Text('Claim this job', style: TextStyle(fontSize: 16))))
          else
            const Text('Assigned to a colleague', style: TextStyle(color: Palette.muted)),
        ]),
      ),
    );
  }
}

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../core/util/connection_state.dart';
import '../state/app_state.dart';
import 'theme.dart';

class SectionCard extends StatelessWidget {
  const SectionCard({
    super.key,
    required this.child,
    this.title,
    this.trailing,
    this.padding = const EdgeInsets.all(14),
  });
  final Widget child;
  final String? title;
  final Widget? trailing;
  final EdgeInsets padding;

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: padding,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (title != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      title!.toUpperCase(),
                      style: const TextStyle(
                        color: Palette.muted,
                        fontSize: 12,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 1.1,
                      ),
                    ),
                  ),
                  if (trailing != null) trailing!,
                ],
              ),
            ),
          child,
        ],
      ),
    ),
  );
}

class StatTile extends StatelessWidget {
  const StatTile({super.key, required this.label, required this.value, this.color = Palette.amber, this.icon});
  final String label;
  final String value;
  final Color color;
  final IconData? icon;

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(12),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              if (icon != null) Icon(icon, size: 16, color: color),
              if (icon != null) const SizedBox(width: 6),
              Expanded(
                child: Text(
                  label,
                  style: const TextStyle(color: Palette.muted, fontSize: 12),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(
              value,
              maxLines: 1,
              style: TextStyle(color: color, fontSize: 24, fontWeight: FontWeight.w900),
            ),
          ),
        ],
      ),
    ),
  );
}

/// Two-column grid of tiles whose height follows their content (a fixed childAspectRatio overflowed on
/// narrow phones / large system fonts: "BOTTOM OVERFLOWED BY 8.5 PIXELS").
class StatGrid extends StatelessWidget {
  const StatGrid({super.key, required this.children, this.spacing = 10});
  final List<Widget> children;
  final double spacing;

  @override
  Widget build(BuildContext context) {
    final rows = <Widget>[];
    for (var i = 0; i < children.length; i += 2) {
      if (i > 0) rows.add(SizedBox(height: spacing));
      rows.add(
        IntrinsicHeight(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Expanded(child: children[i]),
              SizedBox(width: spacing),
              Expanded(child: i + 1 < children.length ? children[i + 1] : const SizedBox.shrink()),
            ],
          ),
        ),
      );
    }
    return Column(children: rows);
  }
}

/// Animated progress bar (fills smoothly when the value changes).
class GameBar extends StatelessWidget {
  const GameBar({super.key, required this.value, this.color = Palette.teal, this.height = 10});
  final double value; // 0..1
  final Color color;
  final double height;

  @override
  Widget build(BuildContext context) => ClipRRect(
    borderRadius: BorderRadius.circular(height),
    child: TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: value.clamp(0.0, 1.0)),
      duration: const Duration(milliseconds: 600),
      curve: Curves.easeOutCubic,
      builder: (_, v, __) =>
          LinearProgressIndicator(value: v, minHeight: height, color: color, backgroundColor: Palette.surfaceHigh),
    ),
  );
}

class LevelBadge extends StatelessWidget {
  const LevelBadge({super.key, required this.level});
  final int level;
  @override
  Widget build(BuildContext context) => Container(
    width: 54,
    height: 54,
    decoration: BoxDecoration(
      shape: BoxShape.circle,
      gradient: const LinearGradient(
        colors: [Palette.amber, Palette.orange],
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
      ),
      boxShadow: [BoxShadow(color: Palette.amber.withOpacity(0.35), blurRadius: 14)],
    ),
    alignment: Alignment.center,
    child: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        const Text(
          'LVL',
          style: TextStyle(fontSize: 9, fontWeight: FontWeight.w800, color: Colors.black87),
        ),
        Text(
          '$level',
          style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w900, color: Colors.black),
        ),
      ],
    ),
  );
}

class StatusChip extends StatelessWidget {
  const StatusChip(this.status, {super.key});
  final String status;
  @override
  Widget build(BuildContext context) {
    final c = statusColor(status);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(color: c.withOpacity(0.16), borderRadius: BorderRadius.circular(8)),
      child: Text(
        statusLabel(status),
        style: TextStyle(color: c, fontSize: 11, fontWeight: FontWeight.w800),
      ),
    );
  }
}

class PriorityChip extends StatelessWidget {
  const PriorityChip(this.priority, {super.key});
  final int priority;
  @override
  Widget build(BuildContext context) {
    final c = priorityColor(priority);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        border: Border.all(color: c),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Text(
        priorityLabel(priority),
        style: TextStyle(color: c, fontSize: 10, fontWeight: FontWeight.w900),
      ),
    );
  }
}

class EmptyState extends StatelessWidget {
  const EmptyState(this.text, {super.key, this.icon = Icons.inbox_outlined});
  final String text;
  final IconData icon;
  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(32),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 48, color: Palette.muted),
          const SizedBox(height: 12),
          Text(
            text,
            textAlign: TextAlign.center,
            style: const TextStyle(color: Palette.muted),
          ),
        ],
      ),
    ),
  );
}

class ErrorView extends StatelessWidget {
  const ErrorView(this.error, {super.key, this.onRetry});
  final Object error;
  final VoidCallback? onRetry;
  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(28),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.cloud_off, size: 44, color: Palette.red),
          const SizedBox(height: 10),
          Text(errText(error), textAlign: TextAlign.center),
          if (onRetry != null) ...[
            const SizedBox(height: 14),
            OutlinedButton.icon(onPressed: onRetry, icon: const Icon(Icons.refresh), label: const Text('Retry')),
          ],
        ],
      ),
    ),
  );
}

/// Loads data, shows spinner / error / content, supports pull-to-refresh, and RELOADS AUTOMATICALLY when the
/// server pushes a change (AppState.tick).
class AsyncView<T> extends StatefulWidget {
  const AsyncView({super.key, required this.load, required this.builder, this.listen = true});
  final Future<T> Function() load;
  final Widget Function(BuildContext context, T data, Future<void> Function() refresh) builder;
  final bool listen;

  @override
  State<AsyncView<T>> createState() => _AsyncViewState<T>();
}

class _AsyncViewState<T> extends State<AsyncView<T>> {
  Future<T>? _future;
  int _tick = -1;

  Future<void> _refresh() async {
    final f = widget.load();
    if (mounted) {
      // block body on purpose: `setState(() => _future = f)` returns the Future and Flutter throws
      // "setState() callback argument returned a Future" (this was the Mark-all-read / pull-to-refresh error)
      setState(() {
        _future = f;
      });
    }
    try {
      await f;
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    final tick = widget.listen ? context.watch<AppState>().tick : 0;
    if (_future == null || tick != _tick) {
      _tick = tick;
      _future = widget.load();
    }
    return FutureBuilder<T>(
      future: _future,
      builder: (context, snap) {
        if (snap.hasError && !snap.hasData) {
          final e = snap.error!;
          return ErrorView(e, onRetry: _refresh);
        }
        if (!snap.hasData) return const Center(child: CircularProgressIndicator());
        return RefreshIndicator(onRefresh: _refresh, child: widget.builder(context, snap.data as T, _refresh));
      },
    );
  }
}

class OfflineBanner extends StatelessWidget {
  const OfflineBanner({super.key});
  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final st = s.connState;
    if (st == ConnState.connected && s.pending == 0 && s.conflicts == 0) return const SizedBox.shrink();
    final color = switch (st) {
      ConnState.deviceOffline || ConnState.serverUnavailable => Palette.red,
      ConnState.reconnecting => Palette.amber,
      ConnState.connected => s.conflicts > 0 ? Palette.orange : Palette.amber,
    };
    final title = st == ConnState.connected
        ? (s.conflicts > 0 ? 'NEEDS ATTENTION' : 'SYNCING')
        : connStateLabel(st);
    final detail = st == ConnState.connected
        ? (s.conflicts > 0 ? '${s.conflicts} offline update(s) were rejected or failed' : 'Sending ${s.pending} update(s)...')
        : connStateExplain(st);
    final facts = <String>[
      'Last connection: ${sinceText(s.lastServerOk, DateTime.now())}',
      '${s.pending} waiting',
      if (s.conflicts > 0) '${s.conflicts} failed',
    ].join('  |  ');
    return Material(
      color: color.withOpacity(0.18),
      child: InkWell(
        onTap: () => Navigator.of(context).pushNamed('/sync'),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 8, 8, 8),
          child: Row(
            children: [
              Icon(st == ConnState.connected ? Icons.sync : Icons.cloud_off, size: 18, color: color),
              const SizedBox(width: 8),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: TextStyle(color: color, fontSize: 12, fontWeight: FontWeight.w800)),
                    Text(detail, style: TextStyle(color: color, fontSize: 11)),
                    Text(facts, style: const TextStyle(color: Colors.white54, fontSize: 10)),
                  ],
                ),
              ),
              TextButton(
                onPressed: () async {
                  final msg = await context.read<AppState>().syncNow();
                  if (context.mounted) toast(context, msg);
                },
                child: Text(st == ConnState.connected ? 'Sync now' : 'Retry', style: TextStyle(color: color)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

void toast(BuildContext context, String message, {bool error = false}) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: error ? Palette.red : Palette.surfaceHigh,
        behavior: SnackBarBehavior.floating,
      ),
    );
}

/// Runs an action, shows the error as a toast if it fails. Returns true on success.
Future<bool> runGuarded(BuildContext context, Future<void> Function() action, {String? success}) async {
  final app = context.read<AppState>();
  try {
    await action();
    if (success != null && context.mounted) toast(context, success);
    return true;
  } catch (e) {
    if (e.toString().startsWith('NetworkException')) app.markOffline();
    if (context.mounted) toast(context, errText(e), error: true);
    return false;
  }
}

Future<bool> confirmDialog(BuildContext context, String title, String message, {String ok = 'Confirm'}) async {
  final r = await showDialog<bool>(
    context: context,
    builder: (c) => AlertDialog(
      title: Text(title),
      content: Text(message),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(c, true), child: Text(ok)),
      ],
    ),
  );
  return r ?? false;
}

/// Small helper: labelled text field used by the many create/edit dialogs.
class Field extends StatelessWidget {
  const Field(this.label, this.controller,
      {super.key, this.keyboard, this.obscure = false, this.lines = 1, this.error, this.onChanged});
  final String label;
  final String? error; // shown in red under the field (a missing / invalid value is highlighted, never lost)
  final ValueChanged<String>? onChanged;
  final TextEditingController controller;
  final TextInputType? keyboard;
  final bool obscure;
  final int lines;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: TextField(
      controller: controller,
      keyboardType: keyboard,
      obscureText: obscure,
      maxLines: obscure ? 1 : lines,
      onChanged: onChanged,
      decoration: InputDecoration(labelText: label, errorText: error),
    ),
  );
}

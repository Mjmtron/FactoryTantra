import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v21/v21_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

const _labels = {
  'available': 'Available',
  'working': 'Working',
  'on_break': 'On break',
  'unavailable': 'Unavailable',
};

/// The employee's own availability. It decides whether automatic assignment and claiming may give them work.
/// "On leave" is set by an administrator only.
class AvailabilityCard extends StatefulWidget {
  const AvailabilityCard({super.key});
  @override
  State<AvailabilityCard> createState() => _AvailabilityCardState();
}

class _AvailabilityCardState extends State<AvailabilityCard> {
  String? _current;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final app = context.read<AppState>();
    try {
      final p = await app.api.getPreferences(app.user!.id);
      if (mounted) setState(() => _current = asStr(p['availability'], 'available'));
    } catch (_) {
      // offline: the card simply stays hidden until the next refresh
    }
  }

  Future<void> _set(String v) async {
    final app = context.read<AppState>();
    setState(() => _busy = true);
    final ok = await runGuarded(context, () => app.api.setAvailability(app.user!.id, v));
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (ok) _current = v;
    });
  }

  @override
  Widget build(BuildContext context) {
    final cur = _current;
    if (cur == null) return const SizedBox.shrink();
    return SectionCard(
      title: 'My availability',
      child: cur == 'on_leave'
          ? const Text('You are marked On leave by an administrator.')
          : Wrap(
              spacing: 8,
              children: [
                for (final e in _labels.entries)
                  ChoiceChip(label: Text(e.value), selected: cur == e.key, onSelected: _busy ? null : (_) => _set(cur == 'working' && e.key == 'working' ? 'available' : e.key)),
                const SizedBox(width: double.infinity),
                const Text(
                  'Tap Working again to clear it. It also clears by itself when your last task is finished.',
                  style: TextStyle(color: Palette.muted, fontSize: 11),
                ),
              ],
            ),
    );
  }
}

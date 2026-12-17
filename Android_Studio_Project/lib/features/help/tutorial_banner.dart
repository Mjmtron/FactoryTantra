import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../core/v4/help_models.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Fetches a walkthrough from the shared Help library and steps through it in a dialog. Never blocks the app: Close is always there.
Future<void> playTutorial(BuildContext context, String id) async {
  final app = context.read<AppState>();
  HelpTutorial t;
  try {
    t = HelpTutorial.fromJson(Map<String, dynamic>.from(await app.api.get('/help/tutorials/$id') as Map));
  } catch (e) {
    if (context.mounted) toast(context, errText(e), error: true);
    return;
  }
  if (!context.mounted || t.steps.isEmpty) return;
  var i = 0;
  await showDialog<void>(
    context: context,
    builder: (c) => StatefulBuilder(
      builder: (c, setS) => AlertDialog(
        title: Text(t.title),
        content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Step ${i + 1} of ${t.steps.length}', style: const TextStyle(color: Palette.muted, fontSize: 12)),
          const SizedBox(height: 8),
          Text(t.steps[i].title, style: const TextStyle(fontWeight: FontWeight.w700)),
          const SizedBox(height: 4),
          Text(t.steps[i].body),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c), child: const Text('Close')),
          if (i > 0) TextButton(onPressed: () => setS(() => i--), child: const Text('Back')),
          FilledButton(onPressed: () => i < t.steps.length - 1 ? setS(() => i++) : Navigator.pop(c), child: Text(i < t.steps.length - 1 ? 'Next' : 'Done')),
        ],
      ),
    ),
  );
}

/// First-time walkthrough offer: a dismissible banner at the top of Home (never blocks use). Shown once per account and tutorial;
/// the walkthrough can be replayed any time from Help.
class TutorialBanner extends StatefulWidget {
  const TutorialBanner({super.key, required this.tutorialId, required this.userId});
  final String tutorialId;
  final int userId;
  @override
  State<TutorialBanner> createState() => _TutorialBannerState();
}

class _TutorialBannerState extends State<TutorialBanner> {
  bool _show = false;
  String get _key => 'tutorial_${widget.tutorialId}_${widget.userId}';

  @override
  void initState() {
    super.initState();
    SharedPreferences.getInstance().then((p) {
      if (mounted) setState(() => _show = !(p.getBool(_key) ?? false));
    });
  }

  Future<void> _dismiss() async {
    final p = await SharedPreferences.getInstance();
    await p.setBool(_key, true);
    if (mounted) setState(() => _show = false);
  }

  @override
  Widget build(BuildContext context) {
    if (!_show) return const SizedBox.shrink();
    return Container(
      margin: const EdgeInsets.fromLTRB(10, 6, 10, 0),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
      decoration: BoxDecoration(color: Palette.teal.withOpacity(0.10), borderRadius: BorderRadius.circular(12), border: Border.all(color: Palette.teal.withOpacity(0.5))),
      child: Row(children: [
        const Icon(Icons.play_circle_outline, color: Palette.teal),
        const SizedBox(width: 8),
        const Expanded(child: Text('First time here? A short walkthrough is available.', style: TextStyle(fontSize: 13))),
        TextButton(
          onPressed: () async {
            await playTutorial(context, widget.tutorialId);
            await _dismiss();
          },
          child: const Text('Show me'),
        ),
        IconButton(icon: const Icon(Icons.close, size: 18), tooltip: 'Dismiss', onPressed: _dismiss),
      ]),
    );
  }
}

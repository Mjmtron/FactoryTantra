import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v23/awi_rules.dart';
import '../../core/v23/v23_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Owner only: XP mode (V2.2 formula or adaptive), the five weights (must total 100), quality-check requirement,
/// and the rework factor. Every change is audited on the server.
class XpSettingsScreen extends StatefulWidget {
  const XpSettingsScreen({super.key});
  @override
  State<XpSettingsScreen> createState() => _XpSettingsScreenState();
}

class _XpSettingsScreenState extends State<XpSettingsScreen> {
  final Map<String, TextEditingController> _w = {for (final k in xpWeightKeys) k: TextEditingController()};
  final _rework = TextEditingController();
  String _mode = 'legacy';
  bool _verify = false;
  bool _loaded = false;
  String? _error;

  static const _labels = {
    'quality': 'Quality',
    'complexity': 'Task complexity',
    'productivity': 'Productivity',
    'consistency': 'Consistency',
    'team': 'Team contribution',
  };

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    for (final c in _w.values) {
      c.dispose();
    }
    _rework.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final r = await context.read<AppState>().api.xpConfig();
      final cfg = Map<String, dynamic>.from(r['config'] as Map);
      final weights = Map<String, dynamic>.from(cfg['weights'] as Map);
      if (!mounted) return;
      setState(() {
        for (final k in xpWeightKeys) {
          _w[k]!.text = asDouble(weights[k]).toStringAsFixed(asDouble(weights[k]) % 1 == 0 ? 0 : 1);
        }
        _rework.text = asDouble(cfg['rework_factor']).toString();
        _verify = asBool(cfg['require_verification']);
        _mode = asStr(r['mode'], 'legacy');
        _loaded = true;
      });
    } catch (e) {
      if (mounted) setState(() => _error = errText(e));
    }
  }

  Future<void> _save() async {
    final weights = <String, num>{};
    for (final k in xpWeightKeys) {
      final v = num.tryParse(_w[k]!.text.trim());
      if (v == null) {
        toast(context, 'Enter a number for ${_labels[k]}', error: true);
        return;
      }
      weights[k] = v;
    }
    final msg = validateWeights(weights);
    if (msg != null) {
      toast(context, msg, error: true);
      return;
    }
    final rework = double.tryParse(_rework.text.trim());
    if (rework == null || rework < 0 || rework > 1) {
      toast(context, 'Rework factor must be between 0 and 1', error: true);
      return;
    }
    final app = context.read<AppState>();
    await runGuarded(
      context,
      () => app.api.saveXpConfig({'mode': _mode, 'weights': weights, 'require_verification': _verify, 'rework_factor': rework}),
      success: 'XP settings saved',
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('XP settings')),
      body: _error != null
          ? Center(child: Padding(padding: const EdgeInsets.all(24), child: Text(_error!)))
          : !_loaded
              ? const Center(child: CircularProgressIndicator())
              : ListView(
                  padding: const EdgeInsets.all(12),
                  children: [
                    SectionCard(
                      title: 'Formula',
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        SegmentedButton<String>(
                          segments: const [ButtonSegment(value: 'legacy', label: Text('V2.2 formula')), ButtonSegment(value: 'adaptive', label: Text('Adaptive'))],
                          selected: {_mode},
                          onSelectionChanged: (v) => setState(() => _mode = v.first),
                        ),
                        const SizedBox(height: 6),
                        const Text('Switching changes how NEW production earns XP. Past XP is never rewritten.', style: TextStyle(color: Palette.muted, fontSize: 12)),
                      ]),
                    ),
                    const SizedBox(height: 8),
                    SectionCard(
                      title: 'Weights (must total 100)',
                      child: Column(children: [
                        for (final k in xpWeightKeys) Field(_labels[k]!, _w[k]!, keyboard: const TextInputType.numberWithOptions(decimal: true)),
                      ]),
                    ),
                    const SizedBox(height: 8),
                    SectionCard(
                      title: 'Quality check and rework',
                      child: Column(children: [
                        SwitchListTile(
                          contentPadding: EdgeInsets.zero,
                          title: const Text('New XP waits for quality verification'),
                          subtitle: const Text('Adaptive mode only. Verified XP moves from Pending to Earned.'),
                          value: _verify,
                          onChanged: (v) => setState(() => _verify = v),
                        ),
                        Field('Rework factor (0-1): share of normal XP for reworked pieces', _rework, keyboard: const TextInputType.numberWithOptions(decimal: true)),
                      ]),
                    ),
                    const SizedBox(height: 12),
                    SizedBox(height: 52, child: FilledButton(onPressed: _save, child: const Text('Save settings'))),
                  ],
                ),
    );
  }
}

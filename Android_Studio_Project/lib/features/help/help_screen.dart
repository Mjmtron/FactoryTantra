import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v4/help_models.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import 'tutorial_banner.dart';

/// V4.0 Help Centre (phone). Reads the SAME shared guide library as the desktop app (GET /help/guides): each guide is written once.
/// The server returns only the guides written for this account's role. `guideId` opens a specific guide (contextual help).
class HelpScreen extends StatefulWidget {
  const HelpScreen({super.key, this.guideId});
  final String? guideId;
  @override
  State<HelpScreen> createState() => _HelpScreenState();
}

class _HelpScreenState extends State<HelpScreen> {
  final _q = TextEditingController();
  String? _open;
  int _v = 0;

  @override
  void initState() {
    super.initState();
    _open = (widget.guideId == null || widget.guideId!.isEmpty) ? null : widget.guideId;
  }

  @override
  void dispose() {
    _q.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: _open == null || widget.guideId == _open,
      onPopInvoked: (didPop) {
        if (!didPop && _open != null) setState(() => _open = null);
      },
      child: Scaffold(
        appBar: AppBar(title: Text(_open == null ? 'Help' : 'Guide')),
        body: _open == null ? _list(context) : _GuideView(key: ValueKey(_open), id: _open!, onOpen: (id) => setState(() => _open = id)),
      ),
    );
  }

  Widget _list(BuildContext context) {
    final app = context.read<AppState>();
    return Column(children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(14, 10, 14, 0),
        child: TextField(
          controller: _q,
          textInputAction: TextInputAction.search,
          decoration: const InputDecoration(labelText: 'Search: feature, problem, error message', prefixIcon: Icon(Icons.search)),
          onSubmitted: (_) => setState(() => _v++),
        ),
      ),
      Expanded(
        child: AsyncView<Map<String, dynamic>>(
          key: ValueKey('$_v'),
          listen: false,
          load: () async {
            final g = await app.api.get('/help/guides', query: {'q': _q.text.trim().isEmpty ? null : _q.text.trim()});
            final t = _q.text.trim().isEmpty ? await app.api.get('/help/tutorials') : <dynamic>[];
            return {'guides': g, 'tutorials': t};
          },
          builder: (context, data, refresh) {
            final guides = asMapList(data['guides']).map(HelpGuide.fromJson).toList();
            final tours = asMapList(data['tutorials']);
            if (guides.isEmpty) return ListView(children: const [SizedBox(height: 80), EmptyState('No guide matches your search.', icon: Icons.search_off)]);
            return ListView(padding: const EdgeInsets.all(14), children: [
              for (final g in guides)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Card(
                    child: ListTile(
                      title: Text(g.title),
                      subtitle: Text(g.description, maxLines: 2, overflow: TextOverflow.ellipsis),
                      trailing: const Icon(Icons.chevron_right),
                      onTap: () => setState(() => _open = g.id),
                    ),
                  ),
                ),
              if (tours.isNotEmpty) ...[
                const Padding(padding: EdgeInsets.only(top: 8, bottom: 6), child: Text('WALKTHROUGHS', style: TextStyle(color: Palette.muted, fontSize: 12, letterSpacing: 1))),
                for (final t in tours)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: OutlinedButton.icon(
                      icon: const Icon(Icons.play_circle_outline),
                      label: Align(alignment: Alignment.centerLeft, child: Text('Replay: ${asStr(t['title'])}')),
                      onPressed: () => playTutorial(context, asStr(t['id'])),
                    ),
                  ),
              ],
            ]);
          },
        ),
      ),
    ]);
  }
}

class _GuideView extends StatelessWidget {
  const _GuideView({super.key, required this.id, required this.onOpen});
  final String id;
  final void Function(String id) onOpen;

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<HelpGuide>(
      listen: false,
      load: () async => HelpGuide.fromJson(Map<String, dynamic>.from(await app.api.get('/help/guides/$id') as Map)),
      builder: (context, g, refresh) => ListView(padding: const EdgeInsets.all(14), children: [
        Text(g.title, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800)),
        const SizedBox(height: 4),
        Text(g.description, style: const TextStyle(color: Palette.muted)),
        const SizedBox(height: 6),
        Wrap(spacing: 6, children: [
          for (final r in g.roles) Chip(label: Text(r, style: const TextStyle(fontSize: 11)), visualDensity: VisualDensity.compact),
          Chip(label: Text('updated v${g.version}', style: const TextStyle(fontSize: 11)), visualDensity: VisualDensity.compact),
        ]),
        const SizedBox(height: 8),
        for (var i = 0; i < g.steps.length; i++)
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: SectionCard(
              title: '${i + 1}. ${g.steps[i].title}',
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                for (final b in parseHelpBody(g.steps[i].body)) _block(b),
              ]),
            ),
          ),
        if (g.tutorial != null && g.tutorial!.isNotEmpty)
          OutlinedButton.icon(icon: const Icon(Icons.play_circle_outline), label: const Text('Start the walkthrough'), onPressed: () => playTutorial(context, g.tutorial!)),
        if (g.related.isNotEmpty) ...[
          const SizedBox(height: 12),
          const Text('Related guides', style: TextStyle(color: Palette.muted, fontSize: 12)),
          Wrap(spacing: 6, children: [for (final r in g.related) ActionChip(label: Text(r.replaceAll('-', ' ')), onPressed: () => onOpen(r))]),
        ],
      ]),
    );
  }

  Widget _block(HelpBlock b) {
    switch (b.kind) {
      case 'bullet':
        return Padding(padding: const EdgeInsets.only(left: 6, bottom: 3), child: Text('•  ${b.text}'));
      case 'number':
        return Padding(padding: const EdgeInsets.only(left: 6, bottom: 3), child: Text(b.text));
      case 'note':
        return Container(
          margin: const EdgeInsets.only(bottom: 6),
          padding: const EdgeInsets.all(8),
          decoration: BoxDecoration(color: Palette.amber.withOpacity(0.08), borderRadius: BorderRadius.circular(8), border: const Border(left: BorderSide(color: Palette.amber, width: 3))),
          child: Text(b.text, style: const TextStyle(fontSize: 13)),
        );
      default:
        return Padding(padding: const EdgeInsets.only(bottom: 6), child: Text(b.text));
    }
  }
}

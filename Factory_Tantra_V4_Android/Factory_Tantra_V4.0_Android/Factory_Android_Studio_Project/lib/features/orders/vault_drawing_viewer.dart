import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/network/api_exception.dart';
import '../../core/util/json_util.dart';
import '../../core/v3/v3_api.dart';
import '../../core/v3/v3_models.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Tells the worker clearly why a drawing cannot be shown (not linked / missing on the server / not allowed).
Future<void> showDrawingProblem(BuildContext context, String message) {
  final missing = message.toLowerCase().contains('missing') || message.toLowerCase().contains('not found');
  return showDialog<void>(
    context: context,
    builder: (c) => AlertDialog(
      icon: Icon(missing ? Icons.error_outline : Icons.info_outline, color: missing ? Palette.red : Palette.amber, size: 40),
      title: Text(missing ? 'Drawing not found on server' : 'Drawing not available'),
      content: Text(message),
      actions: [TextButton(onPressed: () => Navigator.pop(c), child: const Text('OK'))],
    ),
  );
}

/// Opens the approved PDF drawing of a component from the Drawing Vault.
/// Returns false when the vault has no drawing LINKED for it (the caller may then try the older attachment viewer).
/// Every other failure is explained to the worker in plain words and returns true (handled).
Future<bool> openVaultDrawing(BuildContext context, int componentId) async {
  final app = context.read<AppState>();
  try {
    final info = await app.api.vaultInfo(componentId);
    if (!context.mounted) return true;
    await Navigator.of(context).push(MaterialPageRoute(builder: (_) => VaultDrawingViewerScreen(componentId: componentId, info: info)));
    return true;
  } on ApiException catch (e) {
    if (e.status == 404 && e.message.startsWith('No drawing is linked')) return false;
    if (context.mounted) await showDrawingProblem(context, e.message);
    return true;
  } catch (e) {
    if (context.mounted) toast(context, errText(e), error: true);
    return true;
  }
}

/// PDF viewer for the vault: pinch-zoom, pan, rotate, page navigation, thumbnails and text search. Pages are rendered by the
/// factory server (no PDF library on the phone). If the file disappears while open, the next page load says so.
class VaultDrawingViewerScreen extends StatefulWidget {
  const VaultDrawingViewerScreen({super.key, required this.componentId, required this.info});
  final int componentId;
  final Map<String, dynamic> info;
  @override
  State<VaultDrawingViewerScreen> createState() => _VaultDrawingViewerScreenState();
}

class _VaultDrawingViewerScreenState extends State<VaultDrawingViewerScreen> {
  int _page = 1, _rotate = 0;
  late int _pages;
  double _scale = 2.0;
  Uint8List? _image;
  String? _problem;
  bool _loading = true, _searching = false;
  List<Map<String, dynamic>> _hits = [];
  String _searchNote = '';
  final _q = TextEditingController();
  final Map<String, Uint8List> _cache = {};
  final Map<int, Uint8List> _thumbs = {};

  DrawingState get _state => parseDrawingState(widget.info['state']?.toString());

  @override
  void initState() {
    super.initState();
    _pages = asInt(widget.info['pages'], 1);
    _render().then((_) => _loadThumbs());
  }

  @override
  void dispose() {
    _q.dispose();
    super.dispose();
  }

  Future<void> _render() async {
    final api = context.read<AppState>().api;
    final key = '$_page:$_rotate:$_scale';
    final cached = _cache[key];
    if (cached != null) {
      setState(() {
        _image = cached;
        _loading = false;
      });
      return;
    }
    setState(() => _loading = true);
    try {
      final b = Uint8List.fromList(await api.vaultPage(widget.componentId, _page, scale: _scale, rotate: _rotate));
      if (_cache.length > 12) _cache.remove(_cache.keys.first);
      _cache[key] = b;
      if (!mounted) return;
      setState(() {
        _image = b;
        _loading = false;
        _problem = null;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _problem = errText(e);
        _loading = false;
      });
    }
  }

  Future<void> _loadThumbs() async {
    final api = context.read<AppState>().api;
    for (var p = 1; p <= _pages && p <= 40; p++) {
      try {
        final b = Uint8List.fromList(await api.vaultPage(widget.componentId, p, thumb: true));
        if (!mounted) return;
        setState(() => _thumbs[p] = b);
      } catch (_) {
        return;
      }
    }
  }

  void _go(int p) {
    if (p < 1 || p > _pages) return;
    _page = p;
    _render();
  }

  Future<void> _search() async {
    final text = _q.text.trim();
    if (text.isEmpty) return;
    final api = context.read<AppState>().api;
    try {
      final r = await api.vaultSearch(widget.componentId, text);
      if (!mounted) return;
      setState(() {
        _hits = asMapList(r['pages']);
        _searchNote = _hits.isEmpty ? (asStr(r['note']).isNotEmpty ? asStr(r['note']) : 'No page contains "$text"') : '';
      });
      if (_hits.isNotEmpty) _go(asInt(_hits.first['page']));
    } catch (e) {
      if (mounted) toast(context, errText(e), error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final title = '${asStr(widget.info['drawing_number'], asStr(widget.info['filename']))}'
        '${asStr(widget.info['revision']).isNotEmpty ? '  rev ${asStr(widget.info['revision'])}' : ''}';
    return Scaffold(
      appBar: AppBar(
        title: _searching
            ? TextField(
                controller: _q,
                autofocus: true,
                textInputAction: TextInputAction.search,
                decoration: const InputDecoration(hintText: 'Search text in drawing', border: InputBorder.none),
                onSubmitted: (_) => _search(),
              )
            : Text(title, style: const TextStyle(fontSize: 15)),
        actions: [
          IconButton(
            tooltip: 'Search',
            icon: Icon(_searching ? Icons.close : Icons.search),
            onPressed: () => setState(() {
              _searching = !_searching;
              if (!_searching) {
                _hits = [];
                _searchNote = '';
                _q.clear();
              }
            }),
          ),
          IconButton(
            tooltip: 'Rotate',
            icon: const Icon(Icons.rotate_right),
            onPressed: () {
              _rotate = (_rotate + 90) % 360;
              _render();
            },
          ),
          IconButton(
            tooltip: 'Sharper',
            icon: const Icon(Icons.zoom_in_map),
            onPressed: () {
              _scale = _scale >= 3.5 ? 1.5 : _scale + 1.0;
              _render();
            },
          ),
        ],
      ),
      body: Column(children: [
        if (_state == DrawingState.changedPendingApproval)
          Container(
            width: double.infinity,
            color: Palette.orange,
            padding: const EdgeInsets.all(8),
            child: Text(asStr(widget.info['message']), style: const TextStyle(color: Colors.black, fontWeight: FontWeight.w700)),
          ),
        if (_hits.isNotEmpty)
          SizedBox(
            height: 44,
            child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: 8), children: [
              for (final h in _hits)
                Padding(
                  padding: const EdgeInsets.only(right: 6),
                  child: ActionChip(label: Text('Page ${h['page']} (${h['matches']})'), onPressed: () => _go(asInt(h['page']))),
                ),
            ]),
          ),
        if (_searchNote.isNotEmpty) Padding(padding: const EdgeInsets.all(8), child: Text(_searchNote, style: const TextStyle(color: Palette.orange))),
        Expanded(
          child: _problem != null
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                      const Icon(Icons.error_outline, color: Palette.red, size: 48),
                      const SizedBox(height: 12),
                      Text(_problem!, textAlign: TextAlign.center, style: const TextStyle(fontSize: 16)),
                      const SizedBox(height: 16),
                      FilledButton(onPressed: _render, child: const Text('Try again')),
                    ]),
                  ),
                )
              : Stack(children: [
                  if (_image != null)
                    Positioned.fill(child: InteractiveViewer(minScale: 0.5, maxScale: 6, child: Center(child: Image.memory(_image!, gaplessPlayback: true)))),
                  if (_loading) const Positioned.fill(child: Center(child: CircularProgressIndicator())),
                ]),
        ),
        if (_pages > 1)
          SizedBox(
            height: 78,
            child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.all(6), children: [
              for (var p = 1; p <= _pages && p <= 40; p++)
                GestureDetector(
                  onTap: () => _go(p),
                  child: Container(
                    width: 84,
                    margin: const EdgeInsets.only(right: 6),
                    decoration: BoxDecoration(border: Border.all(color: p == _page ? Palette.amber : Palette.muted, width: p == _page ? 2 : 1)),
                    child: _thumbs[p] == null ? Center(child: Text('$p')) : Image.memory(_thumbs[p]!, fit: BoxFit.contain),
                  ),
                ),
            ]),
          ),
        SafeArea(
          child: Row(mainAxisAlignment: MainAxisAlignment.center, children: [
            IconButton(onPressed: _page > 1 ? () => _go(_page - 1) : null, icon: const Icon(Icons.chevron_left)),
            Text('Page $_page / $_pages'),
            IconButton(onPressed: _page < _pages ? () => _go(_page + 1) : null, icon: const Icon(Icons.chevron_right)),
          ]),
        ),
      ]),
    );
  }
}

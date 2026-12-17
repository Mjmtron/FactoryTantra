import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/util/json_util.dart';
import '../../core/v21/v21_api.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import 'vault_drawing_viewer.dart';

/// Opens the drawings of a component: the newest PDF first, with a revision picker. DWG/DXF cannot be previewed.
Future<void> openComponentDrawings(BuildContext context, int componentId) async {
  final app = context.read<AppState>();
  // V3: the approved drawing from the Drawing Vault comes first. If none is linked, fall back to uploaded attachments.
  if (await openVaultDrawing(context, componentId)) return;
  if (!context.mounted) return;
  try {
    final d = await app.api.get('/components/$componentId/scan') as Map<String, dynamic>;
    final files = asMapList((d['drawing'] as Map)['files']);
    if (!context.mounted) return;
    if (files.isEmpty) {
      await showDrawingProblem(context, 'No drawing is linked to this component yet. Ask the admin.');
      return;
    }
    await Navigator.of(context).push(MaterialPageRoute(builder: (_) => DrawingViewerScreen(files: files)));
  } catch (e) {
    if (context.mounted) toast(context, errText(e), error: true);
  }
}

/// In-app PDF viewer: pinch-zoom, pan, rotate, page navigation, page thumbnails and revision switching.
/// Pages are rendered by the factory server (so no PDF library is needed on the phone).
class DrawingViewerScreen extends StatefulWidget {
  const DrawingViewerScreen({super.key, required this.files});
  final List<Map<String, dynamic>> files; // newest first
  @override
  State<DrawingViewerScreen> createState() => _DrawingViewerScreenState();
}

class _DrawingViewerScreenState extends State<DrawingViewerScreen> {
  int _file = 0, _page = 1, _pages = 1, _rotate = 0;
  double _scale = 2.0;
  Uint8List? _image;
  String? _error;
  bool _loading = true;
  final Map<String, Uint8List> _cache = {};
  final Map<int, Uint8List> _thumbs = {};

  int get _attId => asInt(widget.files[_file]['id']);

  @override
  void initState() {
    super.initState();
    _openFile();
  }

  Future<void> _openFile() async {
    final app = context.read<AppState>();
    setState(() {
      _loading = true;
      _error = null;
      _page = 1;
      _rotate = 0;
      _thumbs.clear();
    });
    try {
      final info = await app.api.drawingInfo(_attId);
      _pages = asInt(info['pages'], 1);
      await _render();
      _loadThumbs();
    } catch (e) {
      if (mounted) setState(() {
        _error = errText(e);
        _loading = false;
      });
    }
  }

  Future<void> _render() async {
    final app = context.read<AppState>();
    final key = '$_attId:$_page:$_rotate:$_scale';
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
      final b = Uint8List.fromList(await app.api.drawingPage(_attId, _page, scale: _scale, rotate: _rotate));
      if (_cache.length > 12) _cache.remove(_cache.keys.first);
      _cache[key] = b;
      if (mounted) setState(() {
        _image = b;
        _loading = false;
        _error = null;
      });
    } catch (e) {
      if (mounted) setState(() {
        _error = errText(e);
        _loading = false;
      });
    }
  }

  Future<void> _loadThumbs() async {
    final app = context.read<AppState>();
    for (var p = 1; p <= _pages && p <= 40; p++) {
      try {
        final b = Uint8List.fromList(await app.api.drawingPage(_attId, p, thumb: true));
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

  @override
  Widget build(BuildContext context) {
    final name = asStr(widget.files[_file]['filename']);
    return Scaffold(
      appBar: AppBar(title: Text(name, style: const TextStyle(fontSize: 15)), actions: [
        if (widget.files.length > 1)
          PopupMenuButton<int>(
            tooltip: 'Revisions',
            icon: const Icon(Icons.history),
            onSelected: (i) {
              _file = i;
              _openFile();
            },
            itemBuilder: (_) => [
              for (var i = 0; i < widget.files.length; i++)
                PopupMenuItem(value: i, child: Text('${i == 0 ? 'Latest: ' : ''}${asStr(widget.files[i]['filename'])}')),
            ],
          ),
        IconButton(tooltip: 'Rotate', icon: const Icon(Icons.rotate_right), onPressed: () {
          _rotate = (_rotate + 90) % 360;
          _render();
        }),
        IconButton(tooltip: 'Sharper', icon: const Icon(Icons.zoom_in_map), onPressed: () {
          _scale = _scale >= 3.5 ? 1.5 : _scale + 1.0;
          _render();
        }),
      ]),
      body: Column(children: [
        Expanded(
          child: _error != null
              ? Center(child: Padding(padding: const EdgeInsets.all(20), child: Text(_error!, textAlign: TextAlign.center, style: const TextStyle(color: Palette.orange))))
              : Stack(children: [
                  if (_image != null)
                    Positioned.fill(
                      child: InteractiveViewer(minScale: 0.5, maxScale: 6, child: Center(child: Image.memory(_image!, gaplessPlayback: true))),
                    ),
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

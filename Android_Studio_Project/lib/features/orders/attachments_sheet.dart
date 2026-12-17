import 'drawing_viewer_screen.dart';
import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:path_provider/path_provider.dart';
import 'package:provider/provider.dart';
import 'package:share_plus/share_plus.dart';

import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

/// Drawings and instructions attached to an order / component. Workers can open them; people with
/// `orders.write` can also upload. Files open in the phone's own viewer (PDF/image apps) via the share sheet.
Future<void> showAttachmentsSheet(
  BuildContext context, {
  required String ownerType,
  required int ownerId,
  String title = 'Drawings & files',
}) {
  return showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    backgroundColor: Palette.surface,
    shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(22))),
    builder: (_) => DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.55,
      maxChildSize: 0.9,
      builder: (c, sc) => _AttachmentsBody(ownerType: ownerType, ownerId: ownerId, title: title, controller: sc),
    ),
  );
}

class _AttachmentsBody extends StatelessWidget {
  const _AttachmentsBody({
    required this.ownerType,
    required this.ownerId,
    required this.title,
    required this.controller,
  });
  final String ownerType;
  final int ownerId;
  final String title;
  final ScrollController controller;

  Future<void> _open(BuildContext context, Map<String, dynamic> a) async {
    final app = context.read<AppState>();
    if (asStr(a['filename']).toLowerCase().endsWith('.pdf')) {
      // PDFs open in the in-app viewer (zoom, rotate, pages); other files are shared to another app as before
      Navigator.of(context).push(MaterialPageRoute(builder: (_) => DrawingViewerScreen(files: [a])));
      return;
    }
    await runGuarded(context, () async {
      final bytes = await app.api.requestBytes('/attachments/${a['id']}/download');
      final dir = await getTemporaryDirectory();
      final file = File('${dir.path}/${asStr(a['filename']).replaceAll(RegExp(r'[^A-Za-z0-9._-]'), '_')}');
      await file.writeAsBytes(bytes);
      await Share.shareXFiles([XFile(file.path)]);
    });
  }

  Future<void> _upload(BuildContext context, Future<void> Function() refresh) async {
    final app = context.read<AppState>();
    final pick = await FilePicker.platform.pickFiles(withData: true);
    if (pick == null || pick.files.isEmpty || pick.files.first.bytes == null || !context.mounted) return;
    final f = pick.files.first;
    await runGuarded(context, () async {
      await app.api.upload(
        '/attachments',
        fileField: 'file',
        filename: f.name,
        bytes: f.bytes!,
        fields: {'owner_type': ownerType, 'owner_id': '$ownerId'},
      );
      await refresh();
    }, success: 'Uploaded');
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return AsyncView<List<Map<String, dynamic>>>(
      listen: false,
      load: () async =>
          asMapList(await app.api.get('/attachments', query: {'owner_type': ownerType, 'owner_id': ownerId})),
      builder: (context, files, refresh) => ListView(
        controller: controller,
        padding: const EdgeInsets.all(18),
        children: [
          Row(
            children: [
              Expanded(
                child: Text(title, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900)),
              ),
              if (app.can('orders.write'))
                TextButton.icon(
                  onPressed: () => _upload(context, refresh),
                  icon: const Icon(Icons.upload_file),
                  label: const Text('Upload'),
                ),
            ],
          ),
          if (files.isEmpty)
            const SizedBox(height: 160, child: EmptyState('No drawings attached.', icon: Icons.attach_file)),
          for (final a in files)
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(
                asStr(a['filename']).toLowerCase().endsWith('.pdf')
                    ? Icons.picture_as_pdf
                    : Icons.insert_drive_file_outlined,
                color: Palette.amber,
              ),
              title: Text(asStr(a['filename'])),
              subtitle: Text('${(asInt(a['size_bytes']) / 1024).toStringAsFixed(0)} KB'),
              onTap: () => _open(context, a),
            ),
        ],
      ),
    );
  }
}

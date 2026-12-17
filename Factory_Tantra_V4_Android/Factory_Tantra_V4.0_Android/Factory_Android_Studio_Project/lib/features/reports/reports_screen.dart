import 'dart:io';

import 'package:flutter/material.dart';
import 'package:path_provider/path_provider.dart';
import 'package:provider/provider.dart';
import 'package:share_plus/share_plus.dart';

import '../../core/util/json_util.dart';
import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

class ReportsScreen extends StatefulWidget {
  const ReportsScreen({super.key});
  @override
  State<ReportsScreen> createState() => _ReportsScreenState();
}

class _ReportsScreenState extends State<ReportsScreen> {
  static const _titles = {
    'daily': 'Daily production',
    'weekly': 'Weekly production',
    'monthly': 'Monthly production',
    'order-completion': 'Order completion',
    'employee-performance': 'Employee performance',
    'inventory-consumption': 'Inventory consumption',
    'material-wastage': 'Material wastage',
    'machine-downtime': 'Machine downtime',
    'delayed-orders': 'Delayed orders',
  };
  String _kind = 'daily';
  DateTimeRange? _range;
  int? _companyId;

  Map<String, dynamic> _query({String? format}) => {
    if (format != null) 'format': format,
    if (_range != null) 'date_from': _range!.start.toIso8601String().substring(0, 10),
    if (_range != null) 'date_to': _range!.end.toIso8601String().substring(0, 10),
    if (_companyId != null) 'company_id': _companyId,
  };

  Future<void> _export(String format) async {
    final app = context.read<AppState>();
    await runGuarded(context, () async {
      final bytes = await app.api.requestBytes('/reports/$_kind', query: _query(format: format));
      final dir = await getTemporaryDirectory();
      final file = File('${dir.path}/$_kind.$format');
      await file.writeAsBytes(bytes);
      await Share.shareXFiles([XFile(file.path)], subject: _titles[_kind]);
    });
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(
        title: const Text('Reports'),
        actions: [
          IconButton(
            tooltip: 'Export Excel',
            icon: const Icon(Icons.table_chart_outlined),
            onPressed: () => _export('xlsx'),
          ),
          IconButton(
            tooltip: 'Export PDF',
            icon: const Icon(Icons.picture_as_pdf_outlined),
            onPressed: () => _export('pdf'),
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              children: [
                DropdownButtonFormField<String>(isExpanded: true, 
                  initialValue: _kind,
                  decoration: const InputDecoration(labelText: 'Report'),
                  items: [for (final e in _titles.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
                  onChanged: (v) => setState(() => _kind = v ?? 'daily'),
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        icon: const Icon(Icons.date_range),
                        label: Text(
                          _range == null
                              ? 'Default dates'
                              : '${_range!.start.toIso8601String().substring(0, 10)} to ${_range!.end.toIso8601String().substring(0, 10)}',
                        ),
                        onPressed: () async {
                          final r = await showDateRangePicker(
                            context: context,
                            firstDate: DateTime(2020),
                            lastDate: DateTime.now().add(const Duration(days: 1)),
                          );
                          if (r != null) setState(() => _range = r);
                        },
                      ),
                    ),
                    if (_range != null)
                      IconButton(onPressed: () => setState(() => _range = null), icon: const Icon(Icons.clear)),
                  ],
                ),
              ],
            ),
          ),
          Expanded(
            child: AsyncView<Map<String, dynamic>>(
              key: ValueKey('$_kind$_range$_companyId'),
              listen: false,
              load: () async => (await app.api.get('/reports/$_kind', query: _query())) as Map<String, dynamic>,
              builder: (context, rep, _) {
                final cols = (rep['columns'] as List).map((e) => e.toString()).toList();
                final rows = (rep['rows'] as List).map((r) => (r as List).map((e) => e.toString()).toList()).toList();
                return ListView(
                  padding: const EdgeInsets.all(12),
                  children: [
                    Text(asStr(rep['title']), style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16)),
                    const SizedBox(height: 10),
                    if (rows.isEmpty)
                      const SizedBox(
                        height: 200,
                        child: EmptyState('No data for this selection.', icon: Icons.assessment_outlined),
                      )
                    else
                      SingleChildScrollView(
                        scrollDirection: Axis.horizontal,
                        child: DataTable(
                          headingTextStyle: const TextStyle(color: Palette.amber, fontWeight: FontWeight.w800),
                          columns: [for (final c in cols) DataColumn(label: Text(c))],
                          rows: [
                            for (final r in rows) DataRow(cells: [for (final c in r) DataCell(Text(c))]),
                          ],
                        ),
                      ),
                  ],
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}

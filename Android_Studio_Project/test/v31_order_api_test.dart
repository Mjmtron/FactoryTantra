import 'dart:convert';

import 'package:factory_tantra/core/network/api_client.dart';
import 'package:factory_tantra/core/network/http_transport.dart';
import 'package:factory_tantra/core/network/token_store.dart';
import 'package:factory_tantra/core/v31/v31_api.dart';
import 'package:flutter_test/flutter_test.dart';

/// Records every request and answers with a canned JSON body (or raw bytes).
class _Fake implements HttpTransport {
  final calls = <String>[];
  Map<String, dynamic>? lastBody;
  dynamic reply = <String, dynamic>{};
  @override
  Future<TransportResponse> send(String method, Uri url,
      {Map<String, String>? headers, List<int>? body, Duration timeout = const Duration(seconds: 15)}) async {
    calls.add('$method ${url.path}${url.hasQuery ? '?${url.query}' : ''}');
    lastBody = body == null || body.isEmpty ? null : jsonDecode(utf8.decode(body)) as Map<String, dynamic>;
    return TransportResponse(200, reply is List<int> ? reply as List<int> : utf8.encode(jsonEncode(reply)), {'content-type': 'application/json'});
  }
}

void main() {
  late _Fake t;
  late ApiClient api;
  setUp(() {
    t = _Fake();
    api = ApiClient(baseUrl: 'http://factory.local:8000', transport: t, tokens: MemoryTokenStore());
  });

  test('whole-order update posts the action, no part list, and a dry-run flag', () async {
    t.reply = {'updated': 5, 'skipped': 0, 'failed': 0, 'items': []};
    await api.stageUpdate(12, 3, 'complete', dryRun: true);
    expect(t.calls.single, 'POST /orders/12/stages/3/update');
    expect(t.lastBody!['action'], 'complete');
    expect(t.lastBody!['dry_run'], true);
    expect(t.lastBody!.containsKey('part_ids'), false); // absent = the ENTIRE order
  });

  test('selected-parts update sends part_ids and the idempotency key', () async {
    t.reply = {'updated': 2};
    await api.stageUpdate(12, 4, 'start', partIds: [7, 9], note: 'bend line 2', clientOpId: 'op-1');
    expect(t.lastBody!['part_ids'], [7, 9]);
    expect(t.lastBody!['client_op_id'], 'op-1');
    expect(t.lastBody!['note'], 'bend line 2');
  });

  test('order board, timeline, inspection and availability use the v3.1 endpoints', () async {
    t.reply = [];
    await api.orderBoard(q: 'ABC');
    await api.orderTimeline(5);
    t.reply = {'status': 'pending_inspection', 'history': []};
    await api.inspectionHistory(8);
    t.reply = {'ok': 1};
    await api.recordInspection(8, 'rework_required', remarks: 'burr', reworkInstructions: 'deburr');
    await api.orderDrawingAvailability(5);
    expect(t.calls, [
      'GET /orders/board?status=active&q=ABC',
      'GET /orders/5/timeline',
      'GET /components/8/inspections',
      'POST /components/8/inspections',
      'GET /drawings/orders/5/availability',
    ]);
    expect(t.lastBody, isNull);
  });

  test('the label PDF comes back as raw bytes', () async {
    t.reply = <int>[0x25, 0x50, 0x44, 0x46];
    final bytes = await api.labelsPdf(5, duplicatePolicy: 'separate');
    expect(String.fromCharCodes(bytes), '%PDF');
    expect(t.lastBody!['duplicate_policy'], 'separate');
  });
}

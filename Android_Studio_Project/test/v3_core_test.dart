import 'dart:convert';
import 'dart:io';

import 'package:factory_tantra/core/v3/v3_models.dart';
import 'package:flutter_test/flutter_test.dart';

/// V3 client models are tested against JSON captured from the REAL V3 server (test/fixtures/v3_server_samples.json,
/// produced by the server's own test-suite), so a server/app mismatch shows up here.
Map<String, dynamic> sample() => jsonDecode(File('test/fixtures/v3_server_samples.json').readAsStringSync()) as Map<String, dynamic>;

Map<String, dynamic> jobJson() => Map<String, dynamic>.from(((sample()['jobs'] as List).first) as Map);

void main() {
  group('workspaces', () {
    test('parse the switcher list from the server', () {
      final list = (sample()['workspaces'] as List).map((e) => Workspace.fromJson(Map<String, dynamic>.from(e as Map))).toList();
      expect(list.length, 1);
      expect(list.first.key, 'bender');
      expect(list.first.label, 'Bender');
      expect(list.first.processes, ['Bending']);
    });

    test('label falls back to key; processes tolerate missing list', () {
      final w = Workspace.fromJson({'key': 'laser'});
      expect(w.label, 'laser');
      expect(w.processes, isEmpty);
    });
  });

  group('job', () {
    test('real server job parses completely', () {
      final j = WorkspaceJob.fromJson(jobJson());
      expect(j.process, 'Bending');
      expect(j.component.name, startsWith('Bracket'));
      expect(j.order.orderNumber, '1001');
      expect(j.qty.required, 10);
      expect(j.qty.availableNow, 0);
      expect(j.canStart, isFalse);
      expect(j.blockedReason, isNotEmpty);
      expect(j.isUnassigned, isTrue);
      expect(j.isMine(5), isFalse);
    });

    test('drawing state: server says no drawing is linked', () {
      final j = WorkspaceJob.fromJson(jobJson());
      expect(j.drawing.state, DrawingState.noDrawingLinked);
      expect(j.drawing.message, contains('No drawing is linked'));
      expect(j.drawing.canOpen, isFalse);
    });

    test('assigned job belongs to the user', () {
      final m = jobJson()..['assigned_user_id'] = 7;
      final j = WorkspaceJob.fromJson(m);
      expect(j.isMine(7), isTrue);
      expect(j.isMine(8), isFalse);
      expect(j.isUnassigned, isFalse);
    });

    test('numbers may arrive as strings or doubles', () {
      final m = jobJson();
      (m['qty'] as Map)['required'] = '12';
      (m['qty'] as Map)['available_now'] = 3.0;
      final j = WorkspaceJob.fromJson(m);
      expect(j.qty.required, 12);
      expect(j.qty.availableNow, 3);
    });
  });

  group('drawing state', () {
    test('maps every server value', () {
      expect(parseDrawingState('ok'), DrawingState.ok);
      expect(parseDrawingState('no_drawing_linked'), DrawingState.noDrawingLinked);
      expect(parseDrawingState('missing_on_server'), DrawingState.missingOnServer);
      expect(parseDrawingState('changed_pending_approval'), DrawingState.changedPendingApproval);
      expect(parseDrawingState('something new'), DrawingState.unknown);
      expect(parseDrawingState(null), DrawingState.unknown);
    });

    test('missing drawing is labelled clearly and cannot be opened', () {
      expect(drawingStateLabel(DrawingState.missingOnServer), 'Drawing missing on server');
      final d = JobDrawing.fromJson({'state': 'missing_on_server', 'message': 'Drawing file is missing / not found on the server'});
      expect(d.canOpen, isFalse);
    });

    test('changed-but-unapproved drawing can still be opened (with a warning banner)', () {
      expect(JobDrawing.fromJson({'state': 'changed_pending_approval'}).canOpen, isTrue);
      expect(JobDrawing.fromJson({'state': 'ok'}).canOpen, isTrue);
    });
  });

  group('workspaceFacts', () {
    WorkspaceJob job({String? material = 'SS304', double? thick = 3, double? len = 200, double? wid = 100, double? sl = 2500, double? sw = 1250}) {
      final m = jobJson();
      m['component'] = {
        'id': 1,
        'name': 'Bracket',
        'part_number': 'BR-105',
        'drawing_number': 'DWG-001',
        'revision': 'B',
        'material': material,
        'thickness_mm': thick,
        'length_mm': len,
        'width_mm': wid,
        'sheet_length_mm': sl,
        'sheet_width_mm': sw,
        'instructions': '',
      };
      return WorkspaceJob.fromJson(m);
    }

    test('laser sees material, sheet and part size', () {
      final f = workspaceFacts('laser', job());
      expect(f, contains('Material: SS304 3 mm'));
      expect(f, contains('Sheet: 2500 x 1250 mm'));
      expect(f, contains('Part: 200 x 100 mm'));
    });

    test('bender sees part size and material but no sheet/nesting data', () {
      final f = workspaceFacts('bender', job()).join(' ');
      expect(f, contains('Part: 200 x 100 mm'));
      expect(f, isNot(contains('Sheet')));
    });

    test('cad sees drawing number with revision', () {
      expect(workspaceFacts('cad', job()), contains('Drawing no: DWG-001 rev B'));
    });

    test('packager sees order and customer line', () {
      final f = workspaceFacts('packager', job());
      expect(f.first, startsWith('Order 1001'));
      expect(f, contains('Part no: BR-105'));
    });

    test('missing data is simply not shown (nothing invented)', () {
      final f = workspaceFacts('laser', job(material: null, thick: null, len: null, wid: null, sl: null, sw: null));
      expect(f, isEmpty);
    });

    test('decimal thickness keeps its decimal', () {
      expect(workspaceFacts('laser', job(thick: 1.5)), contains('Material: SS304 1.5 mm'));
    });
  });
}

import 'dart:convert';
import 'dart:io';

import 'package:factory_tantra/core/models/models.dart';
import 'package:factory_tantra/core/v4/format.dart';
import 'package:factory_tantra/core/v4/help_models.dart';
import 'package:factory_tantra/core/v4/roles.dart';
import 'package:flutter_test/flutter_test.dart';

/// V4.0 client logic, tested against JSON captured from the REAL V4.0 server (test/fixtures/v4_server_samples.json),
/// so a server/app mismatch shows up here. NOTE: written without a Flutter SDK in the build environment: run `flutter test` first.
Map<String, dynamic> sample() => jsonDecode(File('test/fixtures/v4_server_samples.json').readAsStringSync()) as Map<String, dynamic>;
Map<String, dynamic> m(dynamic v) => Map<String, dynamic>.from(v as Map);

void main() {
  group('role handling comes from permissions', () {
    final dev = AppUser.fromJson(m(sample()['me_developer']));
    final admin = AppUser.fromJson(m(sample()['me_admin']));

    test('the real developer account holds only technical permissions', () {
      expect(dev.permissions.every((p) => p.startsWith('dev.')), isTrue);
      expect(dev.permissions, containsAll(devPermissions));
      expect(dev.role, 'developer');
    });
    test('developer-only gets the console as Home; admin does not', () {
      expect(isDeveloperOnly(dev.can), isTrue);
      expect(isDeveloperOnly(admin.can), isFalse);
      expect(hasAnyDev(admin.can), isFalse);
    });
    test('an account with business permissions plus dev permissions is not developer-only', () {
      bool can(String p) => p.startsWith('dev.') || p == 'orders.read';
      expect(isDeveloperOnly(can), isFalse);
      expect(hasAnyDev(can), isTrue);
    });
    test('no permissions at all is not developer-only', () {
      expect(isDeveloperOnly((_) => false), isFalse);
    });
  });

  group('contextual help', () {
    test('every bottom-navigation tab maps to a shared guide id', () {
      expect(contextHelpFor('Home', owner: true, developerOnly: false), 'owner-dashboard');
      expect(contextHelpFor('Home', owner: false, developerOnly: false), 'employee-my-work');
      expect(contextHelpFor('Home', owner: false, developerOnly: true), 'developer-console');
      expect(contextHelpFor('Update', owner: false, developerOnly: false), 'employee-my-work');
      expect(contextHelpFor('Tasks', owner: false, developerOnly: false), 'admin-workflow');
      expect(contextHelpFor('Orders', owner: false, developerOnly: false), 'admin-orders');
      expect(contextHelpFor('Stock', owner: false, developerOnly: false), 'admin-inventory');
      expect(contextHelpFor('Team', owner: false, developerOnly: false), 'admin-employees');
      expect(contextHelpFor('Alerts', owner: false, developerOnly: false), 'owner-notifications');
      expect(contextHelpFor('Nope', owner: false, developerOnly: false), '');
    });
  });

  group('dangerous operations need the typed word and a reason', () {
    test('exact word and a real reason', () {
      expect(canConfirmDangerous(typed: 'RESTART', word: confirmRestartWord, reason: 'disk cleanup done'), isTrue);
      expect(canConfirmDangerous(typed: 'restart', word: confirmRestartWord, reason: 'disk cleanup done'), isFalse);
      expect(canConfirmDangerous(typed: 'RESTART', word: confirmRestartWord, reason: 'no'), isFalse);
      expect(canConfirmDangerous(typed: 'BACKUP', word: confirmBackupWord, reason: '   ab  '), isFalse);
      expect(canConfirmDangerous(typed: 'BACKUP', word: confirmBackupWord, reason: 'before upgrade'), isTrue);
    });
  });

  group('help content from the shared library', () {
    test('guide parses exactly as the server sends it', () {
      final g = HelpGuide.fromJson(m(sample()['guide_admin_orders']));
      expect(g.id, 'admin-orders');
      expect(g.roles, contains('admin'));
      expect(g.version, '4.0.0');
      expect(g.steps, isNotEmpty);
      expect(g.steps.every((s) => s.title.isNotEmpty && s.body.isNotEmpty), isTrue);
      expect(g.related, isNotEmpty);
    });
    test('list items and tutorial parse', () {
      final list = (sample()['guides_list_admin'] as List).map((e) => HelpGuide.fromJson(m(e))).toList();
      expect(list.length, 3);
      expect(list.every((g) => g.id.isNotEmpty && g.title.isNotEmpty), isTrue);
      final t = HelpTutorial.fromJson(m(sample()['tutorial']));
      expect(t.id, 'first-order');
      expect(t.steps.length, greaterThanOrEqualTo(2));
    });
    test('missing fields do not crash', () {
      final g = HelpGuide.fromJson({'id': 'x'});
      expect(g.title, '');
      expect(g.steps, isEmpty);
      expect(g.roles, isEmpty);
    });
    test('body text becomes plain blocks and markup is never interpreted', () {
      final b = parseHelpBody('Intro with **bold** and `code`\n\n- one\n- two\n1. first\n> careful <b>x</b>');
      expect(b.map((e) => e.kind).toList(), ['p', 'bullet', 'bullet', 'number', 'note']);
      expect(b.first.text, 'Intro with bold and code');
      expect(b.last.text, 'careful <b>x</b>');
    });
  });

  group('developer console data from the real server', () {
    test('health, diagnostics, versions and network have the fields the screens read', () {
      final h = m(sample()['dev_health']);
      expect(m(h['postgresql'])['status'], 'ok');
      expect(h['cpu_percent'], isA<num>());
      expect(m(h['ram'])['percent'], isA<num>());
      expect(m(h['disk'])['free_bytes'], isA<num>());
      expect(h['server_uptime_s'], isA<num>());
      final d = m(sample()['dev_diagnostics']);
      expect(['ok', 'info', 'warning', 'critical'], contains(d['overall']));
      for (final f in (d['findings'] as List)) {
        expect(m(f).keys, containsAll(['severity', 'title', 'detail', 'recommendation']));
      }
      final v = m(sample()['dev_versions']);
      expect(v['backend'], '4.0.0');
      expect(m(v['database_migration'])['up_to_date'], isTrue);
      final n = m(sample()['dev_network']);
      expect(m(n['tailscale'])['state'], isIn(['connected', 'disconnected', 'unknown']));
      expect(n['authorization_note'], contains('never grants access'));
      expect(m(sample()['dev_errors'])['items'], isA<List>());
    });
    test('public status has only the three safe fields', () {
      expect(m(sample()['public_status']).keys.toSet(), {'backend', 'database', 'version'});
    });
  });

  group('formatting', () {
    test('bytes and durations', () {
      expect(fmtBytes(null), '-');
      expect(fmtBytes(512), '512 B');
      expect(fmtBytes(1536), '1.5 KB');
      expect(fmtBytes(5 * 1024 * 1024 * 1024), '5.0 GB');
      expect(fmtDuration(null), '-');
      expect(fmtDuration(59), '0m');
      expect(fmtDuration(3700), '1h 1m');
      expect(fmtDuration(90061), '1d 1h');
    });
    test('progress fraction is clamped and severity sorts critical first', () {
      expect(fraction(-5), 0.0);
      expect(fraction(50), 0.5);
      expect(fraction(250), 1.0);
      expect(fraction(null), 0.0);
      final order = ['info', 'critical', 'warning']..sort((a, b) => severityRank(a).compareTo(severityRank(b)));
      expect(order, ['critical', 'warning', 'info']);
    });
  });
}

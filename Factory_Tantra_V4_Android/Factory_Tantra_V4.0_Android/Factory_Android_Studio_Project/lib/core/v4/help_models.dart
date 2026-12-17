import '../util/json_util.dart';

/// One step of a Help Centre guide. The same JSON library is read by the desktop app (GET /help/guides).
class HelpStep {
  HelpStep(this.title, this.body);
  final String title;
  final String body;
  factory HelpStep.fromJson(Map<String, dynamic> j) => HelpStep(asStr(j['title']), asStr(j['body']));
}

class HelpGuide {
  HelpGuide({
    required this.id,
    required this.title,
    required this.description,
    required this.roles,
    required this.module,
    required this.version,
    this.steps = const [],
    this.related = const [],
    this.tutorial,
  });
  final String id;
  final String title;
  final String description;
  final List<String> roles;
  final String module;
  final String version;
  final List<HelpStep> steps;
  final List<String> related;
  final String? tutorial;

  factory HelpGuide.fromJson(Map<String, dynamic> j) => HelpGuide(
        id: asStr(j['id']),
        title: asStr(j['title']),
        description: asStr(j['description']),
        roles: (j['roles'] is List) ? (j['roles'] as List).map((e) => e.toString()).toList() : <String>[],
        module: asStr(j['module']),
        version: asStr(j['version']),
        steps: asMapList(j['steps']).map(HelpStep.fromJson).toList(),
        related: (j['related'] is List) ? (j['related'] as List).map((e) => e.toString()).toList() : <String>[],
        tutorial: j['tutorial']?.toString(),
      );
}

class HelpTutorial {
  HelpTutorial(this.id, this.title, this.steps);
  final String id;
  final String title;
  final List<HelpStep> steps;
  factory HelpTutorial.fromJson(Map<String, dynamic> j) =>
      HelpTutorial(asStr(j['id']), asStr(j['title']), asMapList(j['steps']).map(HelpStep.fromJson).toList());
}

/// Splits help text into display blocks: lines starting with "- " become bullets, "1. " numbered items, "> " notes.
/// **bold** and `code` markers are removed (the phone shows plain text); nothing is ever interpreted as markup.
class HelpBlock {
  HelpBlock(this.kind, this.text);
  final String kind; // p | bullet | number | note
  final String text;
}

String stripInline(String s) => s.replaceAll('**', '').replaceAll('`', '');

List<HelpBlock> parseHelpBody(String body) {
  final out = <HelpBlock>[];
  for (final raw in body.split('\n')) {
    final line = raw.trimRight();
    if (line.trim().isEmpty) continue;
    if (RegExp(r'^\s*[-*] ').hasMatch(line)) {
      out.add(HelpBlock('bullet', stripInline(line.replaceFirst(RegExp(r'^\s*[-*] '), ''))));
    } else if (RegExp(r'^\s*\d+\. ').hasMatch(line)) {
      out.add(HelpBlock('number', stripInline(line.trim())));
    } else if (line.startsWith('> ')) {
      out.add(HelpBlock('note', stripInline(line.substring(2))));
    } else {
      out.add(HelpBlock('p', stripInline(line)));
    }
  }
  return out;
}

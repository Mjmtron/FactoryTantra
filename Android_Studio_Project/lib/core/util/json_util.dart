/// Tolerant JSON readers: the server may send numbers as int, double or (for decimals) strings.
num asNum(dynamic v, [num fallback = 0]) {
  if (v is num) return v;
  if (v is String) return num.tryParse(v) ?? fallback;
  return fallback;
}

int asInt(dynamic v, [int fallback = 0]) => asNum(v, fallback).round();
double asDouble(dynamic v, [double fallback = 0]) => asNum(v, fallback).toDouble();
String asStr(dynamic v, [String fallback = '']) => v == null ? fallback : v.toString();
bool asBool(dynamic v, [bool fallback = false]) => v is bool ? v : fallback;

DateTime? asDate(dynamic v) {
  if (v == null) return null;
  return DateTime.tryParse(v.toString());
}

List<Map<String, dynamic>> asMapList(dynamic v) =>
    v is List ? v.whereType<Map>().map((e) => Map<String, dynamic>.from(e)).toList() : <Map<String, dynamic>>[];
